# The author of this software stands in solidarity with 🇺🇦 Ukraine.
# We believe in a world where international borders are respected and human rights are upheld.
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.
"""Which programs can a planted fault concern at all?

A fault that nobody notices would have to be tried with every program that runs its line, although its expression mostly has
the same value as the unchanged one.  Here all programs are compiled once with the unchanged compiler, and every changed
expression is evaluated beside the unchanged one: a program in which both always had the same value is compiled in the same way
with the fault.  Only the other programs are left for faults.try_fault().

This needs expressions without side effects (all functions that they call are in PURE): the largest such part of a statement around
the change is compared.  A fault that is in none, and one that deletes a statement, concerns every program that comes to it, one in the
default value of a parameter or in a constant those that use it.  That the probes themselves change nothing is checked with every program: its
code must be the one of the reference.
"""
import ast
import collections
import copy
import re
import signal
import sys
import types
from pathlib import Path
from typing import Any, Callable, Iterator

import suites
from suites import Test

import run_cases

Item = tuple[str, str]                  # (test, variant)
# Files that nearly every program runs through
FILES = {"regopt.py", "asm_flow.py", "asm_model.py", "codegen_expr.py", "codegen_loops.py", "write_analysis.py", "interrupts.py", "storage.py", "algebra.py"}
SECONDS = 3.0                           # programs for one process: about this much time
# Functions and methods without side effects.  One that keeps its results may stand here only when it is in another file (they would be those
# of a fault).
PURE = {"zz_probe", "zz_known", "abs", "all", "any", "bool", "cast", "dict", "enumerate", "frozenset", "int", "isinstance", "len", "list", "max", "min", "next",
        "range", "reversed", "set", "sorted", "str", "tuple", "zip",
        "copy", "endswith", "get", "group", "items", "keys", "lower", "lstrip", "match", "rstrip", "split", "startswith", "strip", "union",
        "upper", "values", "bisect_left",
        "effects", "is_imm", "mem_rw", "needed_before", "split_instruction", "stores_only", "use_def",
        "bit_count", "bit_length", "divmod", "getattr", "id", "isdigit", "issubset", "join", "map", "ord", "partition", "removeprefix",
        "replace", "rpartition", "sum", "type", "vars",
        # of the code generator
        "BinaryExpr", "Identifier", "IntLiteral", "SemType", "UnaryExpr",
        "address_taken_names", "asm_name", "asm_names", "asm_symbol_name", "called_names", "check", "const_is_true", "const_literal", "const_value",
        "constant_factor_right", "context_name", "expr_key", "folded", "get_field", "has_pointers", "has_volatile_pointer", "is_handler", "is_private",
        "lookup", "may_write", "nodes", "number", "numbers", "root_name", "stmt_bodies", "subst_const", "symbols_in", "tc_check", "use_x", "variable_names",
        "variables_in",
        "_analyse_location", "_analyse_pointer", "_can_read_late", "_can_shift_bytes", "_cannot_wrap", "_computed_width", "_constant_page",
        "_contains_address", "_cost_of_moves", "_counters", "_direct_operand", "_expr_has_calls", "_expr_may_overflow",
        "_field_info", "_folded", "_high_operand", "_index_cache_key", "_index_operand", "_index_reg_holds", "_is_byte_index", "_is_counter",
        "_is_loww", "_is_plain_index_expr", "_is_same", "_is_same_name", "_is_scalar_const", "_is_volatile_object",
        "_known_location", "_label_plus", "_late_operand", "_linker_constant", "_low_byte_exact",
        "_math_bytes", "_may_overlap", "_may_run", "_offsets", "_operand_width", "_order_free", "_part_of", "_pointed_bytes",
        "_reaches", "_result_sets_flags", "_same_index", "_scaled", "_shift_count_width", "signed", "_small_element_access", "_split", "_stable",
        "_stable_base", "_static_operand", "_step_of", "_storage", "_try_eval_const", "_used_beside_call", "_uses_registers", "_value_bytes",
        "_wide_operand_bytes", "_width", "_without_index", "_zp_pointer",
        "_address_bytes", "_fits_byte", "_follower", "_immediate", "_merged_byte", "_merged_bytes", "_needs_carries",
        "_part_may_overlap", "_parts", "_pointee_size", "_power_of_two_as_shift", "_range", "_range_inside", "_stepped_index", "_sum_of", "_waiting_index",
        "offset_of",
        # of algebra.py
        "_added", "_binary", "_built", "_chain", "_combined", "_compared_quotient", "_constant_width", "_element_size", "_is_pointer", "_is_sum", "_keeps_all", "_literal",
        "_low_bytes_shifted", "_negated", "_power", "_with_constant", "_with_parts", "collected", "compared", "const_width",
        # of the optimiser
        "_key", "_keys_read_by", "_mem_live", "_mem_union", "_shift", "_sum", "_transfer", "fresh", "known_src_value", "nz_ok", "resolve", "state"}

concerned: set[int] = set()             # the faults that can matter in the program that is being compiled
tried: list[int] = []                   # the fault whose value is being computed
trials: list[int] = [0, 0]              # number of values computed for faults: until now, at the last tick of the clock


# In the changed module: the value of an expression, compared with the values that the faults would give.
def zz_probe(get_value: Callable[[], Any], truth: bool, places: list[int], others: tuple[Callable[[], Any], ...]) -> Any:
    """truth: only the truth value is used (the condition of an IF).  Anything that cannot be compared counts as another value.
    While the value for one fault is computed, a function that calls itself gets the value for this fault again, and nothing is compared:
    otherwise the work would grow with a power of the depth of an expression.
    (The name must not begin with two underscores, which Python changes inside of a class.)"""
    if tried:
        return others[places.index(tried[0])]() if tried[0] in places else get_value()
    value = get_value()
    for place, other in zip(places, others):
        if place not in concerned:
            tried.append(place)
            trials[0] += 1
            try:
                new = other()
                same = (bool(new) == bool(value) if truth
                        else type(new) is type(value) and not isinstance(value, types.GeneratorType) and bool(new == value))
            except Exception:                                   # the fault would end the compiler here  # noqa: BLE001
                same = False
            finally:
                tried.clear()
            if not same:
                concerned.add(place)
    return value


# Every second: ends the computation of a value that has lasted since the last tick.
def tick(_signal: int, _frame: Any) -> None:
    """A fault can make a loop endless."""
    if tried and trials[0] == trials[1]:
        raise TimeoutError
    trials[1] = trials[0]


# In the changed module: a value that is there already, for zz_probe().
def zz_known(value: Any) -> Callable[[], Any]:
    return lambda: value


# In the changed module: the program has come to these faults.
def zz_reach(places: list[int]) -> None:
    concerned.update(set(places) & set(tried) if tried else places)


# In the changed module: the default value of a parameter with faults, see defaults().
class Default:
    def __init__(self, places: list[int], value: Any) -> None:
        self.places, self.value = places, value


# In the changed module: the value of such a parameter.
def zz_given(value: Any) -> Any:
    """The faults concern only the calls without this argument."""
    if not isinstance(value, Default):
        return value
    zz_reach(value.places)
    return value.value


# The whole expressions of all statements: (statement, field, index in a list or None, expression).
def expressions(tree: ast.Module) -> Iterator[tuple[ast.stmt, str, int | None, ast.expr]]:
    """Always in the same order for the same source."""
    for statement in ast.walk(tree):
        if isinstance(statement, ast.stmt) and not isinstance(statement, (ast.FunctionDef, ast.ClassDef)):
            for field, value in ast.iter_fields(statement):
                for i, entry in enumerate(value if isinstance(value, list) else [value]):
                    if isinstance(entry, ast.expr):
                        yield statement, field, i if isinstance(value, list) else None, entry


Step = tuple[str, int | None]          # a field of a node, its index when the field is a list


# The node behind a step.
def part(node: ast.AST, step: Step) -> Any:
    value = getattr(node, step[0])
    return value if step[1] is None else value[step[1]]


# Replace it.
def put(node: ast.AST, step: Step, new: ast.expr) -> None:
    if step[1] is None:
        setattr(node, step[0], new)
    else:
        getattr(node, step[0])[step[1]] = new


# The steps from a node to a node below it, or None.
def way_to(node: ast.AST, wanted: ast.AST) -> tuple[Step, ...] | None:
    if node is wanted:
        return ()
    for field, value in ast.iter_fields(node):
        for i, entry in enumerate(value if isinstance(value, list) else [value]):
            if isinstance(entry, ast.AST):
                way = way_to(entry, wanted)
                if way is not None:
                    return ((field, i if isinstance(value, list) else None), *way)
    return None


# How far to go on the way to a changed node until the rest is an expression without side effects.
def pure_part(expression: ast.expr, way: tuple[Step, ...]) -> tuple[Step, ...]:
    """The whole way when there is none.  A part of an f-string and a slice cannot be replaced by a call."""
    node: ast.AST = expression
    for n in range(len(way) + 1):
        parent = node if n else None
        if n:
            node = part(node, way[n - 1])
        if (isinstance(node, ast.expr) and not isinstance(node, (ast.FormattedValue, ast.Slice, ast.Starred)) and not isinstance(parent, ast.JoinedStr)
                and isinstance(getattr(node, "ctx", ast.Load()), ast.Load) and is_pure(node)):
            return way[:n]
    return way


# Nothing but its value counts.
def is_pure(expression: ast.expr) -> bool:
    """A target of an assignment is not an expression with a value."""
    for node in ast.walk(expression):
        if isinstance(node, ast.Call) and (node.func.id if isinstance(node.func, ast.Name) else getattr(node.func, "attr", "")) not in PURE:
            return False
        if isinstance(node, (ast.NamedExpr, ast.Yield, ast.YieldFrom, ast.Await, ast.Starred)):
            return False
    return True


# The default values of the parameters of all functions: (function, its number, name of the parameter, value).
def defaults(tree: ast.Module) -> Iterator[tuple[ast.FunctionDef, int, str, ast.expr]]:
    for n, function in enumerate(node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)):
        arguments = function.args
        given = [*arguments.posonlyargs, *arguments.args]
        pairs = [*zip(given[len(given) - len(arguments.defaults):], arguments.defaults), *zip(arguments.kwonlyargs, arguments.kw_defaults)]
        yield from ((function, n, argument.arg, value) for argument, value in pairs if value is not None)


# The names of a module and of its classes that are assigned outside of functions: (name, value).
def constants(tree: ast.Module) -> Iterator[tuple[str, ast.expr]]:
    for block in [tree, *(node for node in ast.walk(tree) if isinstance(node, ast.ClassDef))]:
        for statement in block.body:
            target = statement.targets[0] if isinstance(statement, ast.Assign) else statement.target if isinstance(statement, ast.AnnAssign) else None
            if isinstance(statement, (ast.Assign, ast.AnnAssign)) and isinstance(target, ast.Name) and statement.value is not None:
                yield target.id, statement.value


# Lets every place in a function that reads one of these names say so.
class Reads(ast.NodeTransformer):
    def __init__(self, places: dict[str, list[int]]) -> None:
        self.places, self.inside = places, False

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.AST:
        outside, self.inside = self.inside, True
        node.body = [self.visit(statement) for statement in node.body]
        self.inside = outside
        return node

    def generic_visit(self, node: ast.AST) -> ast.AST:
        super().generic_visit(node)
        name = node.id if isinstance(node, ast.Name) else node.attr if isinstance(node, ast.Attribute) else None
        if not self.inside or name not in self.places or not isinstance(getattr(node, "ctx"), ast.Load):
            return node
        positions = ast.List([ast.Constant(position) for position in self.places[name]], ast.Load())
        return ast.copy_location(ast.BoolOp(ast.Or(), [ast.Call(ast.Name("zz_reach", ast.Load()), [positions], []), node]), node)     # type: ignore[list-item]


# The source with a probe at the place of every wanted fault.
def instrument(source: str, wanted: list[int], possible_faults: Callable[..., list], elsewhere: str = "") -> tuple[ast.Module, set[int]]:
    """wanted: positions in the list of faults.possible_faults(tree, source=…): (fault, function that plants it, changed node).
    elsewhere: the other files of the compiler.  Also returns the faults without a probe (in a target …), which concern every program."""
    tree = ast.parse(source)
    # Faults in default values and in constants: the programs that use them
    other = ast.parse(source)
    by_node: dict[int, list[int]] = collections.defaultdict(list)
    for position, (_, _, node) in enumerate(possible_faults(other, source=source)):
        if position in set(wanted):
            by_node[id(node)].append(position)
    in_default: dict[tuple[int, str], list[int]] = {}
    for _, n, name, value in defaults(other):
        in_default[n, name] = [position for node in ast.walk(value) for position in by_node.get(id(node), [])]
    everywhere = [node for node in ast.walk(other) if isinstance(node, (ast.Name, ast.Attribute)) and isinstance(node.ctx, ast.Load)]
    in_function = {id(node) for function in ast.walk(other) if isinstance(function, ast.FunctionDef) for part_of in function.body for node in ast.walk(part_of)}
    read_outside = {node.id if isinstance(node, ast.Name) else node.attr for node in everywhere if id(node) not in in_function}
    in_constant: dict[str, list[int]] = collections.defaultdict(list)
    for name, value in constants(other):
        if name not in read_outside and not re.search(rf"\b{name}\b", elsewhere):
            in_constant[name] += [position for node in ast.walk(value) for position in by_node.get(id(node), [])]
    done = {position for positions in [*in_default.values(), *in_constant.values()] for position in positions}
    wanted = [position for position in wanted if position not in done]
    changed: dict[tuple[int, tuple[Step, ...]], list[tuple[int, ast.expr]]] = collections.defaultdict(list)     # part of an expression → faults
    reached: dict[int, list[int]] = collections.defaultdict(list)                           # statement → faults
    unknown: set[int] = set()
    waiting = wanted
    while waiting:                      # a fresh tree for the next fault of the expressions with several faults
        other = ast.parse(source)
        faults, places = possible_faults(other, source=source), list(expressions(other))
        owner = {id(node): n for n, place in enumerate(places) for node in ast.walk(place[3])}
        tests = {id(statement): n for n, (statement, field, _, _) in enumerate(places) if field == "test"}
        statements = {id(node): n for n, node in enumerate(node for node in ast.walk(other) if isinstance(node, ast.stmt))}
        now: dict[int, tuple[int, tuple[Step, ...]]] = {}
        left = []
        for position in waiting:
            fault, apply, node = faults[position]
            n = owner.get(id(node), tests.get(id(node)))
            if fault.change == "delete the statement":
                reached[statements[id(node)]].append(position)
            elif n is None:
                unknown.add(position)
            elif n in now:
                left.append(position)
            else:
                expression = places[n][3]
                now[n] = position, pure_part(expression, way_to(expression, node) or ())
                apply()
        for n, (position, way) in now.items():
            statement, field, i, _ = places[n]
            new = part(statement, (field, i))
            for step in way:
                new = part(new, step)
            changed[n, way].append((position, new))
        waiting = left
    statement_of = {id(node): n for n, node in enumerate(node for node in ast.walk(tree) if isinstance(node, ast.stmt))}
    places = list(expressions(tree))
    in_functions = {id(node) for function in ast.walk(tree) if isinstance(function, ast.FunctionDef) for node in ast.walk(function)}
    no_arguments = ast.arguments([], [], None, [], [], None, [])
    entered: dict[int, list[int]] = collections.defaultdict(list)                           # expression → faults without such a part
    for (n, way), found in sorted(changed.items(), key=lambda entry: -len(entry[0][1])):    # (a part of a part first)
        statement, field, i, _ = places[n]
        parent, step = statement, (field, i)
        for following in way:
            parent, step = part(parent, step), following
        expression = part(parent, step)
        positions = ast.List([ast.Constant(position) for position, _ in found], ast.Load())
        if not isinstance(expression, ast.expr) or not isinstance(getattr(expression, "ctx", ast.Load()), ast.Load):
            unknown |= {position for position, _ in found}
            continue
        if is_pure(expression) and all(is_pure(new) for _, new in found):
            others = [ast.Lambda(no_arguments, copy.deepcopy(new)) for _, new in found]
            value: ast.expr = ast.Lambda(no_arguments, expression)
            if id(statement) not in in_functions:       # (a lambda does not see the names of a class: the value is computed before)
                value = ast.Call(ast.Name("zz_known", ast.Load()), [expression], [])
            call = ast.Call(ast.Name("zz_probe", ast.Load()),
                            [value, ast.Constant(field == "test" and not way), positions, ast.Tuple(list(others), ast.Load())], [])
            put(parent, step, ast.copy_location(call, expression))
        else:
            entered[n] += [position for position, _ in found]
    for n, found in entered.items():
        statement, field, i, _ = places[n]
        whole = part(statement, (field, i))
        if not isinstance(getattr(whole, "ctx", ast.Load()), ast.Load):
            unknown.update(found)
            continue
        positions = ast.List([ast.Constant(position) for position in found], ast.Load())
        reach = ast.BoolOp(ast.Or(), [ast.Call(ast.Name("zz_reach", ast.Load()), [positions], []), whole])
        put(statement, (field, i), ast.copy_location(reach, whole))
    for parent in list(ast.walk(tree)):
        for name in ("body", "orelse", "finalbody"):
            block = getattr(parent, name, None)
            if not isinstance(block, list):     # (the body of a lambda or of `a if b else c` is an expression)
                continue
            for i, statement in reversed(list(enumerate(block))):
                positions = reached.get(statement_of.get(id(statement), -1))
                if positions:
                    call = ast.Call(ast.Name("zz_reach", ast.Load()), [ast.List([ast.Constant(p) for p in positions], ast.Load())], [])
                    block.insert(i, ast.copy_location(ast.Expr(call), statement))
    for function, n, name, value in list(defaults(tree)):
        if in_default[n, name]:
            positions = ast.List([ast.Constant(position) for position in in_default[n, name]], ast.Load())
            marked = ast.copy_location(ast.Call(ast.Name("zz_default", ast.Load()), [positions, value], []), value)
            for values in (function.args.defaults, function.args.kw_defaults):
                values[:] = [marked if entry is value else entry for entry in values]       # type: ignore[index]
            given = ast.Call(ast.Name("zz_given", ast.Load()), [ast.Name(name, ast.Load())], [])
            function.body.insert(0, ast.copy_location(ast.Assign([ast.Name(name, ast.Store())], given), function.body[0]))
    tree = Reads({name: positions for name, positions in in_constant.items() if positions}).visit(tree)
    return ast.fix_missing_locations(tree), unknown


# Code with its constant data in the order in which it is used.
def without_order(code: str | None) -> tuple[str, list[str]]:
    """The compiler gives a label to constant data when it asks for it first; a probe can ask for other data before, or for more."""
    numbers: dict[str, str] = {}
    code = re.sub(r"__ARRAY_DATA_\d+", lambda found: numbers.setdefault(found[0], f"__DATA_{len(numbers) + 1}"), code or "")
    text, *data = re.split(r"^(?=__DATA_\d+:)", code, flags=re.MULTILINE)
    return text, sorted(block.strip() for block in data if len(re.findall(rf"\b{block.partition(':')[0]}\b", code)) > 1)


# Compile some programs with the probes.
def probe_job(items: list[Item], tests: dict[str, Test], reference: dict, compiler, folder: Path) -> list[tuple[Item, list[int], bool]]:
    """(program, faults that concern it, the code is the one of the reference)"""
    folder.mkdir(parents=True, exist_ok=True)
    signal.signal(signal.SIGALRM, tick)
    signal.setitimer(signal.ITIMER_REAL, 1, 1)
    answer = []
    for name, variant in items:
        concerned.clear()
        _, code_file = suites.compile_test(tests[name], variant, compiler, folder)
        code = suites.bare_code(code_file) if code_file else None
        answer.append(((name, variant), sorted(concerned), without_order(code) == without_order(reference["tests"][name][variant]["code"])))
    return answer


# The programs that every fault of a file can concern: position of the fault → programs.
def concerned_programs(file: str, wanted: list[int], items: list[Item], tests: dict[str, Test], reference: dict, directory: Path, folder: Path, jobs: int,
                       possible_faults: Callable[..., list]) -> dict[int, set[Item]]:
    """items: programs that run the lines of the faults.  In processes of their own, because the changed compiler stays loaded."""
    source = (directory / file).read_text(encoding="utf-8-sig")
    elsewhere = "\n".join(path.read_text(encoding="utf-8-sig") for path in directory.glob("*.py") if path.name != file)
    tree, unknown = instrument(source, wanted, possible_faults, elsewhere)
    for name, module in list(sys.modules.items()):
        if getattr(module, "__file__", None) and Path(str(module.__file__)).parent == directory:
            del sys.modules[name]
    if str(directory) not in sys.path:
        sys.path.insert(0, str(directory))
    module = types.ModuleType(file[:-3])
    module.__file__ = str(directory / file)
    module.__dict__.update(zz_probe=zz_probe, zz_known=zz_known, zz_reach=zz_reach, zz_default=Default, zz_given=zz_given)
    sys.modules[file[:-3]] = module
    concerned.clear()
    exec(compile(tree, str(directory / file), "exec"), module.__dict__)
    unknown |= concerned                                        # a value that belongs to the module concerns every program
    compiler = run_cases.load_compiler(directory)
    seconds = {(name, variant): reference["tests"][name][variant]["seconds"] for name, variant in items}
    parts: list[list[Item]] = [[]]
    for item in sorted(items, key=lambda item: -seconds[item]):                # the long ones first, each of them alone
        parts[-1].append(item)
        if sum(seconds[entry] for entry in parts[-1]) > SECONDS:
            parts.append([])
    result: dict[int, set[Item]] = {position: set(items) if position in unknown else set() for position in wanted}
    work = [(part, tests, reference, compiler, folder / f"probe{n}") for n, part in enumerate(parts) if part]
    for _, answer, problem in run_cases.run_jobs(probe_job, work, jobs, 3600):
        if answer is None:
            raise RuntimeError(f"the probes fail: {problem}")
        for item, positions, same in answer:
            if not same:
                raise RuntimeError(f"the probes change the code of {item}: a function in PURE has a side effect")
            for position in positions:
                result[position].add(item)
    return result
