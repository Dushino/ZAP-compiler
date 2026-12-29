# The author of this software stands in solidarity with 🇺🇦 Ukraine.
# We believe in a world where international borders are respected and human rights are upheld.
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.
"""Executes a program that the checker has accepted.

Written from the language reference only.  Simple instead of fast; everything that the reference does not define ends with
`Undefined`: variables without a value, accesses outside of an object, results that depend on an address or on the order of
evaluation."""
import operator
import sys
from typing import Any, Callable, Sequence

from . import tree as t
from .checker import Checker, EnumInfo, RoutineInfo, Slot, VariableInfo
from .constants import depends_on_width, exact, widest_operand
from .kinds import BYTE, WORD, ArrayKind, Kind, NumberKind, PointerKind, StructKind
from .memory import FIXED, Address, AddressByte, Block, Cell, Memory, Spot, Value, split
from .report import NotYet, Place, Undefined

MAX_CALLS = 100             # the processor has a stack of 256 bytes
ARITHMETIC: dict[str, Callable[[int, int], int]] = {
    "+": operator.add, "-": operator.sub, "*": operator.mul, "/": operator.floordiv, "%": operator.mod,
    "&": operator.and_, "|": operator.or_, "^": operator.xor}


class Return(Exception):
    """The end of a routine.  value: cells of the result."""

    def __init__(self, cells: list[Cell | None]) -> None:
        """Empty in a procedure."""
        self.cells = cells


class Break(Exception):
    """break: leaves the innermost loop or switch."""


class Continue(Exception):
    """continue: the next pass of the innermost loop."""


class Activation:
    """One call of a routine that is running."""

    def __init__(self, info: RoutineInfo, blocks: list[Block]) -> None:
        """blocks: memory of its parameters and local variables"""
        self.info, self.blocks = info, blocks


class Machine:
    """The program while it runs."""

    def __init__(self, checker: Checker, zeroed: bool = False, steps: int = 2_000_000) -> None:
        """run() executes it.  zeroed: the memory starts with zeros, as in a simulator; the reference does not promise it, so
        only global variables and the memory with numbers are 0 before the first write, not local ones."""
        self.checker, self.memory, self.zeroed = checker, Memory(), zeroed
        self.blocks: dict[VariableInfo, Block] = {}             # local variables have a fixed place, too
        self.texts: dict[bytes, Block] = {}
        self.calls: list[Activation] = []
        self.steps, self.max_steps = 0, steps          # statements and passes of loops
        self.fixed: dict[int, Cell] = {}                        # the memory with numbers as addresses, at the end

    # ------------------------------------------------------------------------------------------------ the program

    # Run the whole program.
    def run(self) -> None:
        """DECL-8, STATIC-2: global variables in the order of their declarations, then static ones, then main()."""
        sys.setrecursionlimit(max(sys.getrecursionlimit(), 20000))
        FIXED.cells.clear()
        FIXED.fill = 0 if self.zeroed else None
        variables = [info for info in self.checker.names.values() if isinstance(info, VariableInfo)]
        routines = [info for info in self.checker.names.values() if isinstance(info, RoutineInfo)]
        local = [info for r in routines for info in r.names.values()]
        reached = self.reached()
        statics = [info for r in routines for info in r.names.values() if not self.is_automatic(info) and (info.is_const or r.key in reached)]
        for info in variables + local:
            if not info.is_value:
                block = self.blocks[info] = FIXED if info.address is not None else Block(self.title(info), info.kind.size)
                block.exists = not self.is_automatic(info)
                if self.zeroed and block.exists:
                    block.fill = 0
        # constant data are in the program, also for the initializers in front of them
        for wanted in (True, False):
            for info in variables + statics:
                if info.is_const == wanted and not info.is_value:
                    self.initialize(info, self.blocks[info])
        for constructor in self.checker.constructors:          # MOD-5, MOD-6
            self.call(constructor, [], Place("", 0, 0))
        main = self.checker.names["MAIN"]
        assert isinstance(main, RoutineInfo)
        self.call(main, [], Place("", 0, 0))
        self.fixed = dict(FIXED.cells)                          # (the next machine begins with an empty one)

    # Routines that are in the program.
    def reached(self) -> set[str]:
        """STATIC-2: main(), the constructors, those with #KEEP and what they or the initial values of global variables call or use the address of.
        (A call in a branch with a constant condition counts here, not for the compiler.)"""
        names, found = self.checker.names, set[str]()
        waiting = ["", "MAIN", *(info.key for info in self.checker.constructors)]
        waiting += [info.key for info in names.values() if isinstance(info, RoutineInfo) and "KEEP" in info.node.modifiers]
        while waiting:
            name = waiting.pop()
            if name not in found:
                found.add(name)
                waiting += self.checker.calls_of.get(name, set()) | self.checker.addresses_of.get(name, set())
        return found

    # True for parameters and local variables that live only while their routine runs.
    @staticmethod
    def is_automatic(info: VariableInfo) -> bool:
        """DECL-10; a const parameter is one, too."""
        return bool(info.routine) and info.address is None and not info.is_static and (info.is_param or not info.is_const)

    # Name of a variable in messages.
    @staticmethod
    def title(info: VariableInfo) -> str:
        """`N` or `MAIN.N`; a private name of a module that is used elsewhere, too: `N__MODULE`."""
        return f"{info.routine}.{info.node.name}" if info.routine else info.label or info.node.name

    # Assign the initial value of a variable.
    def initialize(self, info: VariableInfo, block: Block) -> None:
        """Without one it has no value."""
        initial = info.node.initial
        if initial is None:
            return
        spot = Spot(block, info.address or 0, info.kind)
        if info.slots is not None:
            self.store_slots(spot, info.slots)
        else:
            self.assign(spot, initial)

    # Cells of global and static variables at the end.
    def results(self) -> dict[str, list[Cell | None]]:
        """`N` or `ROUTINE.N`; constants without memory are not among them."""
        return {self.title(info): [(self.fixed if block is FIXED else block.cells).get((info.address or 0) + k) for k in range(info.kind.size)]
                for info, block in self.blocks.items() if block.exists}

    # ------------------------------------------------------------------------------------------------ order of evaluation

    # Evaluate several parts whose order is not defined.
    def together(self, exprs: Sequence[t.Expr | None], parts: list[Callable[[], Any]]) -> list[Any]:
        """exprs: what the parts evaluate.  When one of them contains a call and another one uses what it changes, both orders are
        tried; the program is undefined when the results differ (EXPR-22 to EXPR-24 are the only promises)."""
        if len(parts) < 2 or not any(e is not None and self.has_call(e) for e in exprs):
            return [part() for part in parts]
        memory = self.memory
        memory.recording += 1
        start, read = len(memory.undo), len(memory.reads)
        results: list[Any] = []
        changed: set[tuple[Block, int]] = set()
        used: set[tuple[Block, int]] = set()
        conflict = False
        try:
            for part in parts:
                first, before = len(memory.undo), len(memory.reads)
                results.append(part())
                writes, reads = {(b, k) for b, k, _ in memory.undo[first:]}, set(memory.reads[before:])
                writes, reads = self.lasting(writes), self.lasting(reads)
                conflict = conflict or not writes.isdisjoint(used | changed) or not reads.isdisjoint(changed)
                changed |= writes
                used |= reads
            if conflict:
                after = self.take_back(start)
                again = [part() for part in reversed(parts)][::-1]
                if self.known(again) != self.known(results) or self.final(start) != after:
                    raise Undefined("the result depends on the order of evaluation", next(e for e in exprs if e is not None).place)
            return results
        finally:
            memory.recording -= 1
            if not memory.recording:
                memory.undo.clear()
                memory.reads.clear()
            else:
                del memory.reads[read:]                 # (of this group: they are not read again by the outer one)
                memory.reads += used

    # Values that can be compared.
    @staticmethod
    def known(results: list[Any]) -> list[Any]:
        """A new object that a call has returned is another one in the second run: its cells count."""
        return [[r.block.cells.get(r.offset + k) for k in range(r.kind.size)] if isinstance(r, Spot) and r.block.name.startswith("result of ") else r for r in results]

    # Those cells that still exist.
    @staticmethod
    def lasting(cells: set[tuple[Block, int]]) -> set[tuple[Block, int]]:
        """The variables of a routine that has ended do not matter any more, and every call has another object for its result."""
        return {(block, k) for block, k in cells if block.exists and not block.name.startswith("result of ")}

    # Cells that have changed since a position of the record.
    def final(self, start: int) -> dict[tuple[Block, int], Cell | None]:
        """Their values now."""
        return {(block, k): block.cells.get(k) for block, k in self.lasting({(b, k) for b, k, _ in self.memory.undo[start:]})}

    # Undo all writes since a position of the record.
    def take_back(self, start: int) -> dict[tuple[Block, int], Cell | None]:
        """Returns what they had changed."""
        after = self.final(start)
        for block, k, old in reversed(self.memory.undo[start:]):
            if old is None:
                block.cells.pop(k, None)
            else:
                block.cells[k] = old
        del self.memory.undo[start:]
        return after

    # True when an expression calls a routine.
    def has_call(self, e: t.Expr) -> bool:
        """The built-in functions change nothing."""
        match e:
            case t.Call():
                return e in self.checker.infos or any(a is not None and self.has_call(a) for a in e.args)
            case t.Unary():
                return self.has_call(e.operand)
            case t.Binary():
                return self.has_call(e.left) or self.has_call(e.right)
            case t.Index():
                return self.has_call(e.base) or self.has_call(e.index)
            case t.Field() | t.Deref():
                return self.has_call(e.base)
            case t.List():
                return any(map(self.has_call, e.values))
        return False

    # ------------------------------------------------------------------------------------------------ statements

    # Execute statements.
    def execute(self, statements: list[t.Statement]) -> None:
        """One after the other (EXPR-24)."""
        for statement in statements:
            self.steps += 1
            if self.steps > self.max_steps:
                raise Undefined("the program does not end", statement.place)
            try:
                self.execute_one(statement)
            except Undefined as problem:
                problem.place = problem.place or statement.place
                if len(self.calls) == 1:
                    problem.outer = problem.outer or statement.place
                raise

    # Execute one statement.
    def execute_one(self, statement: t.Statement) -> None:
        """Assignments, calls and return; the others follow in part 2."""
        match statement:
            case t.Assign():
                self.execute_assignment(statement)
            case t.CallStatement(call=call) if call.name == "POKE":
                address, value = call.args
                assert address is not None and value is not None
                where, what = self.together([address, value], [lambda: self.value(address, 2), lambda: self.converted(BYTE, value)])
                self.memory.store(self.behind(where, BYTE), what)
            case t.CallStatement(call=call) if call not in self.checker.infos:     # CALL-3: LOW(), PEEK() … as a statement
                self.value(call)
            case t.CallStatement(call=call):
                self.evaluate_call(call)
            case t.Return():
                result = self.calls[-1].info.result
                raise Return(self.value_cells(result, statement.value) if result is not None and statement.value is not None else [])
            case t.Message():
                pass
            case t.If():
                for condition, body in statement.parts:     # IF-2: the first true condition, the rest is not evaluated
                    if condition is None or self.truth(condition):
                        self.execute(body)
                        break
            case t.While():
                while self.truth(statement.condition):      # WHILE-1
                    self.tick(statement.place)
                    if self.pass_of(statement.body):
                        break
            case t.Repeat():
                while True:                                 # WHILE-2: continue goes to the condition
                    self.tick(statement.place)
                    if self.pass_of(statement.body) or self.truth(statement.condition):
                        break
            case t.For():
                self.execute_loop(statement)
            case t.Switch():
                self.execute_switch(statement)
            case t.Jump(kind="BREAK"):
                raise Break()
            case t.Jump():
                raise Continue()
            case t.Asm():
                raise NotYet("assembler")
            case _:
                raise NotYet(f"the statement {type(statement).__name__.lower()}")

    # Count a pass of a loop.
    def tick(self, place: Place) -> None:
        """Also an empty body counts."""
        self.steps += 1
        if self.steps > self.max_steps:
            raise Undefined("the program does not end", place)

    # One pass of the body of a loop.
    def pass_of(self, body: list[t.Statement]) -> bool:
        """True when it ends with break (WHILE-3, WHILE-4)."""
        try:
            self.execute(body)
        except Break:
            return True
        except Continue:
            pass
        return False

    # for variable = start to bound step step
    def execute_loop(self, statement: t.For) -> None:
        """FOR-1 to FOR-11: the start is assigned first, then the bound and the step are evaluated once, in any order, in the
        width of the variable or wider; the variable is compared with the bound in the width of the wider one."""
        kind = self.checker.kinds[statement.variable]
        spot = self.locate(statement.variable)
        self.memory.put(spot.block, spot.offset, self.value_cells(kind, statement.start))
        step_expr = statement.step
        bound, step = self.together([statement.bound, step_expr], [lambda: self.value(statement.bound, kind.size),
                                                                     lambda: self.value(step_expr, kind.size) if step_expr is not None else 1])
        test = ">" if self.checker.is_descending(statement) else "<"
        while self.compare(test, self.memory.load(spot), bound, statement.place):
            self.tick(statement.place)
            if self.pass_of(statement.body):
                return
            current = self.memory.load(spot)
            if isinstance(kind, PointerKind):
                moved = self.moved(current, step, kind, 1)
            else:
                moved = self.calculate("+", current, step, kind.size, statement.place)
            self.memory.store(spot, moved)

    # switch value … end
    def execute_switch(self, statement: t.Switch) -> None:
        """SWITCH-4 to SWITCH-9: the value is evaluated once; the bodies run from the selected one on until break."""
        value = self.value(statement.value)
        labels = self.checker.labels
        chosen = next((k for k, (label, _body) in enumerate(statement.clauses)
                       if label is not None and self.compare("==", value, labels[label], statement.value.place)), None)
        if chosen is None:
            chosen = next((k for k, (label, _body) in enumerate(statement.clauses) if label is None), None)
        if chosen is None:
            return
        try:
            for _label, body in statement.clauses[chosen:]:
                self.execute(body)
        except Break:
            pass

    # target = value, target op= value
    def execute_assignment(self, statement: t.Assign) -> None:
        """The target is evaluated once (ASSIGN-2)."""
        target, value, kind = statement.target, statement.value, self.checker.kinds[statement.target]
        self.memory.values = []
        if not statement.op:
            spot, cells = self.together([target, value], [lambda: self.locate(target), lambda: self.value_cells(kind, value)])
            self.check_overlap(spot, statement.place)
            self.memory.put(spot.block, spot.offset, cells)
            return

        def place_and_value() -> tuple[Spot, Value]:
            """The old value belongs to the target."""
            spot = self.locate(target)
            return spot, self.memory.load(spot)

        if isinstance(kind, PointerKind):
            (spot, old), distance = self.together([target, value], [place_and_value, lambda: self.value(value, 2)])
            result = self.moved(old, distance, kind, -1 if statement.op == "-" else 1)
        elif isinstance(given := self.checker.decayed(value), PointerKind):         # `w += p`: the address moved by w elements, as `w + p`
            (spot, old), address = self.together([target, value], [place_and_value, lambda: self.value(value)])
            result = self.moved(address, old, given, 1)
        else:
            given = self.checker.kinds[value]
            size = max(kind.size, given.size if isinstance(given, NumberKind) else 2)
            (spot, old), right = self.together([target, value], [place_and_value, lambda: self.value(value, size)])
            result = self.calculate(statement.op, old, right, size, statement.place)
        self.check_overlap(spot, statement.place)
        self.memory.store(spot, result)

    # PTR-2: what an assignment reads and its target overlap completely or not at all.
    def check_overlap(self, target: Spot, place: Place) -> None:
        """As in C.  The compiler knows variables, constant pointers and the fields of one union, also behind a pointer.  A target of one byte
        is written at once."""
        for spot in self.memory.values:
            if target.root != spot.root and target.kind.size > 1 and target.overlaps_partly(spot):
                raise Undefined("a value is read that overlaps its target partly", place)

    # Evaluate a value and store it.
    def assign(self, spot: Spot, value: t.Expr) -> None:
        """For initial values."""
        self.memory.put(spot.block, spot.offset, self.value_cells(spot.kind, value))

    # Cells of a value that is converted to the type of its place.
    def value_cells(self, kind: Kind, value: t.Expr) -> list[Cell | None]:
        """Numbers, pointers, structs, whole arrays and lists."""
        if isinstance(value, t.List):
            result = Spot(Block("result of a list", kind.size), 0, kind)
            read = len(self.memory.values)
            self.store_slots(result, self.checker.list_slots(kind, value, 0))
            del self.memory.values[read:]                                   # (all of it is computed before anything is stored)
            return [result.block.cells.get(k) for k in range(kind.size)]
        if isinstance(kind, (StructKind, ArrayKind)):
            return self.memory.cells(self.locate(value))
        return list(split(self.converted(kind, value), kind.size))

    # Store the values of a list.
    def store_slots(self, spot: Spot, slots: list[Slot]) -> None:
        """All of them are evaluated first; their order is not defined."""
        exprs = [value for _at, _kind, value in slots if not isinstance(value, int)]
        computed = iter(self.together(exprs, [lambda k=kind, v=value: self.value_cells(k, v) for _at, kind, value in slots if not isinstance(value, int)]))
        for offset, kind, value in slots:
            self.memory.put(spot.block, spot.offset + offset, split(value, kind.size) if isinstance(value, int) else next(computed))

    # A number or pointer for a place of this type.
    def converted(self, kind: Kind, value: t.Expr) -> Value:
        """EXPR-3: computed in the width of the place or of the widest operand, then cut to the place."""
        result = self.value(value, kind.size)
        if isinstance(result, int):
            return result % (1 << 8 * kind.size)
        return result

    # ------------------------------------------------------------------------------------------------ places

    # Place of a variable, element, field or of the data behind a pointer.
    def locate(self, e: t.Expr) -> Spot:
        """Also the result of a function that returns a struct."""
        kinds = self.checker.kinds
        match e:
            case t.Name():
                info = self.checker.infos[e]
                assert isinstance(info, VariableInfo)
                return Spot(self.blocks[info], info.address or 0, info.kind)
            case t.Field():
                spot, struct = self.locate(e.base), kinds[e.base]
                assert isinstance(struct, StructKind)
                return spot.part(*struct.fields[e.name])
            case t.Deref():
                return self.behind(self.value(e.base), kinds[e], self.is_known_address(e.base))
            case t.Index():
                base = kinds[e.base]
                if isinstance(base, ArrayKind):
                    spot, index = self.together([e.base, e.index], [lambda: self.locate(e.base), lambda: self.value(e.index, 2)])
                    return spot.part(self.number(index) * base.row.size, base.row)
                assert isinstance(base, PointerKind)
                pointer, index = self.together([e.base, e.index], [lambda: self.value(e.base), lambda: self.value(e.index, 2)])
                return self.behind(self.moved(pointer, index, base, 1), base.target, self.is_known_address(e.base))
            case t.Call():
                kind = kinds[e]
                block = Block(f"result of {e.name}", kind.size)
                self.memory.put(block, 0, self.evaluate_call(e))
                return Spot(block, 0, kind)
        raise AssertionError(f"no place: {e}")

    # What a pointer points to.
    @staticmethod
    def behind(pointer: Value, kind: Kind, known: bool = True) -> Spot:
        """A number is a fixed address.  known: see Spot.root."""
        if isinstance(pointer, AddressByte):
            raise Undefined("the result depends on an address")
        block, offset = (pointer.block, pointer.offset) if isinstance(pointer, Address) else (FIXED, pointer)
        return Spot(block, offset, kind, None if known else (block, offset))

    # True for a constant, `@place` and the name of an array, also moved.
    def is_known_address(self, e: t.Expr) -> bool:
        """No pointer in the memory leads there."""
        if e in self.checker.constant or isinstance(self.checker.kinds[e], ArrayKind) or isinstance(e, t.Unary):
            return True
        return isinstance(e, t.Binary) and any(isinstance(self.checker.decayed(x), PointerKind) and self.is_known_address(x) for x in (e.left, e.right))

    # Pointer plus or minus some elements.
    def moved(self, pointer: Value, distance: Value, kind: PointerKind, sign: int) -> Value:
        """PTR-3, EXPR-25: 16 bits"""
        count = self.number(distance)
        count = (count - 0x10000 if count & 0x8000 and isinstance(pointer, Address) else count) * kind.target.size * sign
        if isinstance(pointer, Address):
            return self.inside(Address(pointer.block, pointer.offset + count))
        return self.number(pointer) + count & 0xFFFF

    # An address in its object or directly behind it.
    @staticmethod
    def inside(address: Address) -> Address:
        """Where a pointer outside of its object points is not defined, as in C."""
        if not 0 <= address.offset <= address.block.size:
            raise Undefined(f"a pointer leaves {address.block.name}: byte {address.offset} of {address.block.size}")
        return address

    # A value that must not be an address.
    @staticmethod
    def number(value: Value) -> int:
        """Where an object is, is not defined."""
        if not isinstance(value, int):
            raise Undefined("the result depends on an address")
        return value

    # ------------------------------------------------------------------------------------------------ values

    # Value of an expression.
    def value(self, e: t.Expr, target: int = 0) -> Value:
        """target: size of the place that receives it, 0 without one (condition, operand of a comparison), 2 for an index.  The width of
        the computation is the larger one of the target and the widest operand (EXPR-3 to EXPR-6)."""
        kind = self.checker.decayed(e)
        return self.evaluate(e, max(target, kind.size))

    # The same in a given width.
    def evaluate(self, e: t.Expr, size: int) -> Value:
        """Every operation is computed in this width, modulo 2^W (TYPE-8)."""
        checker = self.checker
        if e in checker.constant and not depends_on_width(checker, e):
            return exact(checker, e, min(max(size, widest_operand(checker, e)), 4)) % (1 << 8 * size)
        kind = checker.kinds[e]
        if isinstance(kind, ArrayKind):
            return self.locate(e).address
        match e:
            case t.Text():
                return self.text_address(e.codes)
            case t.Name() | t.Field() | t.Index() | t.Deref():
                return self.memory.load(self.locate(e))
            case t.Call():
                return self.evaluate_builtin(e) if e not in checker.infos else self.joined(self.evaluate_call(e))
            case t.Unary(op="@"):
                return self.address_of(e.operand)
            case t.Unary(op="!"):
                return int(not self.truth(e.operand))
            case t.Unary():
                operand = self.number(self.evaluate(e.operand, size))
                return (-operand if e.op == "-" else ~operand) % (1 << 8 * size)
            case t.Binary():
                return self.evaluate_binary(e, size)
        raise AssertionError(f"no value: {e}")

    # Result of a function as a value.
    @staticmethod
    def joined(cells: list[Cell | None]) -> Value:
        """A function always returns something."""
        from .memory import join
        if None in cells:
            raise Undefined("the result of the function has no value")
        return join([cell for cell in cells if cell is not None])

    # Truth of a condition or of an operand of && || !.
    def truth(self, e: t.Expr) -> bool:
        """IF-3: an address is never 0."""
        value = self.value(e)
        if isinstance(value, AddressByte):
            raise Undefined("the result depends on an address", e.place)
        return isinstance(value, Address) or value != 0

    # left op right
    def evaluate_binary(self, e: t.Binary, size: int) -> Value:
        """EXPR"""
        kinds = self.checker.kinds
        if e.op in ("&&", "||"):                        # EXPR-22: the right side only when it is needed
            return int(self.truth(e.left) and self.truth(e.right) if e.op == "&&" else self.truth(e.left) or self.truth(e.right))
        left, right = self.checker.decayed(e.left), self.checker.decayed(e.right)
        if isinstance(left, StructKind):
            a, b = self.together([e.left, e.right], [lambda: self.memory.cells(self.locate(e.left)), lambda: self.memory.cells(self.locate(e.right))])
            if None in a or None in b:
                raise Undefined("a struct is compared before it has a value", e.place)
            if any(isinstance(x, AddressByte) != isinstance(y, AddressByte) for x, y in zip(a, b)):
                raise Undefined("the result depends on an address", e.place)
            return int((a == b) == (e.op == "=="))
        if e.op in ("==", "!=", "<", ">", "<=", ">="):  # EXPR-9: in the width of the wider side
            width = max(left.size, right.size)
            a, b = self.together([e.left, e.right], [lambda: self.evaluate(e.left, width), lambda: self.evaluate(e.right, width)])
            return self.compare(e.op, a, b, e.place)
        if isinstance(kinds[e], PointerKind):
            pointer, offset, kind = (e.left, e.right, left) if isinstance(left, PointerKind) else (e.right, e.left, right)
            assert isinstance(kind, PointerKind)
            a, b = self.together([pointer, offset], [lambda: self.value(pointer), lambda: self.value(offset, 2)])
            return self.moved(a, b, kind, -1 if e.op == "-" else 1)
        a, b = self.together([e.left, e.right], [lambda: self.evaluate(e.left, size), lambda: self.evaluate(e.right, size)])
        if isinstance(left, PointerKind):
            return self.distance(a, b, left, e.place)
        return self.calculate(e.op, a, b, size, e.place)

    # An operation with two numbers of the same width.
    def calculate(self, op: str, left: Value, right: Value, size: int, place: Place) -> Value:
        """An address in a word can be moved, everything else with it depends on where the object is."""
        if op == "+" and isinstance(right, Address):
            left, right = right, left
        if op in ("+", "-") and isinstance(left, Address) and isinstance(right, int) and size == 2:
            distance = right - 0x10000 if right & 0x8000 else right
            return self.inside(Address(left.block, left.offset + (distance if op == "+" else -distance)))
        if op == "-" and isinstance(left, Address) and isinstance(right, Address) and left.block is right.block:
            return (left.offset - right.offset) % (1 << 8 * size)      # two addresses in one object: their distance in bytes
        if not isinstance(left, int) or not isinstance(right, int):
            raise Undefined("the result depends on an address", place)
        if op in ("<<", ">>"):                          # EXPR-17: all bits of the count
            if right >= 8 * size:
                return 0
            return (left << right if op == "<<" else left >> right) % (1 << 8 * size)
        if op in ("/", "%") and not right:
            raise Undefined("division by zero", place)
        return ARITHMETIC[op](left, right) % (1 << 8 * size)

    # Distance of two pointers in elements.
    def distance(self, left: Value, right: Value, kind: PointerKind, place: Place) -> int:
        """PTR-4: a word; a negative distance is negative as in C, -3 is $FFFD."""
        if isinstance(left, Address) and isinstance(right, Address) and left.block is right.block:
            difference = left.offset - right.offset
        elif isinstance(left, int) and isinstance(right, int):
            difference = left - right
        else:
            raise Undefined("the distance of two objects is not defined", place)
        if difference % kind.target.size:
            raise Undefined("the distance is no whole number of elements", place)
        return difference // kind.target.size & 0xFFFF

    # Compare two numbers or addresses.
    def compare(self, op: str, left: Value, right: Value, place: Place) -> int:
        """Different objects have different addresses, but their order is not defined."""
        if isinstance(left, Address) and isinstance(right, Address) and left.block is right.block:
            left, right = left.offset, right.offset
        if isinstance(left, Address) and isinstance(right, int) and right > 0xFFFF:
            left, right = 0, 1                          # an address has 16 bits
        if isinstance(right, Address) and isinstance(left, int) and left > 0xFFFF:
            left, right = 1, 0
        if isinstance(left, int) and isinstance(right, int):
            return int({"==": left == right, "!=": left != right, "<": left < right, ">": left > right, "<=": left <= right, ">=": left >= right}[op])
        if isinstance(left, AddressByte) and left == right and op in ("==", "!=", "<=", ">="):
            return int(op != "!=")                     # the same byte of the same address
        inside = all(isinstance(x, Address) and 0 <= x.offset < x.block.size or x == 0 and isinstance(x, int) for x in (left, right))
        if inside and op in ("==", "!="):
            return int(op == "!=")
        raise Undefined("the result depends on an address", place)

    # Address of a string.
    def text_address(self, codes: bytes) -> Address:
        """Equal strings can have one or several places; nothing depends on it."""
        if codes not in self.texts:
            block = self.texts[codes] = Block("a string", len(codes) + 1)
            block.cells.update(enumerate([*codes, 0]))
        return Address(self.texts[codes], 0)

    # @x
    def address_of(self, e: t.Expr) -> Value:
        """The address of a routine is an object without data."""
        if isinstance(e, t.Name):
            info = self.checker.infos[e]
            if isinstance(info, RoutineInfo):
                return Address(self.routine_block(info), 0)
        return self.locate(e).address

    # An object that stands for the code of a routine.
    def routine_block(self, info: RoutineInfo) -> Block:
        """One for every routine."""
        name = f"the code of {info.node.name}".encode()
        return self.texts.setdefault(b"\0" + name, Block(name.decode(), 1))

    # ------------------------------------------------------------------------------------------------ calls

    # low(), high(), loww(), highw(), peek()
    def evaluate_builtin(self, e: t.Call) -> Value:
        """FN"""
        argument = e.args[0]
        assert argument is not None
        value = self.value(argument, 2 if e.name == "PEEK" else 0)          # (an address has 16 bits, EXPR-5)
        if e.name == "PEEK":
            return self.memory.load(self.behind(value, BYTE))
        if isinstance(value, Address) and e.name in ("LOW", "HIGH"):
            return AddressByte(value, int(e.name == "HIGH"))
        if isinstance(value, Address) and e.name in ("LOWW", "HIGHW"):    # an address has 16 bits: in a long it is the low word
            return value if e.name == "LOWW" else 0
        number = self.number(value)
        return {"LOW": number & 0xFF, "HIGH": number >> 8 & 0xFF, "LOWW": number & 0xFFFF, "HIGHW": number >> 16 & 0xFFFF}[e.name]

    # Call a routine with the arguments of an expression.
    def evaluate_call(self, e: t.Call) -> list[Cell | None]:
        """Cells of the result.  CALL-9: a default value is evaluated for this call."""
        info = self.checker.infos[e]
        assert isinstance(info, RoutineInfo)
        args = [e.args[k] if k < len(e.args) else None for k in range(len(info.params))]
        exprs = [arg if arg is not None else param.node.initial for arg, param in zip(args, info.params)]
        parts = [lambda p=param, x=expr: self.value_cells(p.kind, x) for param, expr in zip(info.params, exprs) if expr is not None]
        return self.call(info, self.together(exprs, parts), e.place)

    # Run a routine.
    def call(self, info: RoutineInfo, arguments: list[list[Cell | None]], place: Place) -> list[Cell | None]:
        """EXPR-23: the arguments are evaluated already.  CALL-22: the variables of an outer call of the same routine are lost."""
        if info.node.asm is not None:
            raise NotYet("assembler")
        if len(self.calls) >= MAX_CALLS:
            raise Undefined("too many nested calls for the stack of the processor", place)
        nested = any(outer.info is info for outer in self.calls)
        activation = Activation(info, [self.blocks[local] for local in info.names.values() if self.is_automatic(local)])
        for block in activation.blocks:
            block.exists = True
            self.memory.put(block, 0, [None] * block.size)
        for param, cells in zip(info.params, arguments):
            self.memory.put(self.blocks[param], 0, cells)
        self.calls.append(activation)
        values, self.memory.values = self.memory.values, []                 # (those of the assignment that calls)
        result: list[Cell | None] = []
        try:
            for local in info.names.values():
                if not local.is_param and (self.is_automatic(local) or local.address is not None):
                    self.initialize(local, self.blocks[local])
            self.execute(info.node.body)
            if info.result is not None:
                raise Undefined("the function ended without a return", place)
        except Return as end:
            result = end.cells
        finally:
            self.calls.pop()
            self.memory.values = values
            for block in activation.blocks:                                 # DECL-10: gone, also for an outer call
                self.memory.put(block, 0, [None] * block.size)
                block.exists = nested
        return result
