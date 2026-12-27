# The author of this software stands in solidarity with 🇺🇦 Ukraine.
# We believe in a world where international borders are respected and human rights are upheld.
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.
"""DECL-11 to DECL-16: a local scalar or pointer gets a value on every path before it is read.

Written from the language reference ("Uninitialized Variable Detection") and docs/ADVANCED_TOPICS.md ("Safety Features")."""
import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Iterable

from . import tree as t
from .kinds import NumberKind, PointerKind
from .report import Rejected

if TYPE_CHECKING:
    from .checker import Checker, RoutineInfo, VariableInfo

# The variables with a value; None where the program cannot be.
State = frozenset["VariableInfo"] | None


@dataclass
class Exits:
    """The states at break and continue of a loop or switch."""
    kind: str
    breaks: list[State] = field(default_factory=list)
    continues: list[State] = field(default_factory=list)


# The common part of several paths that meet.
def meet(states: Iterable[State]) -> State:
    """Only the paths that exist count."""
    found = [state for state in states if state is not None]
    if not found:
        return None
    result = found[0]
    for state in found[1:]:
        result &= state
    return result


class Assignments:
    """The analysis of one routine."""

    def __init__(self, checker: "Checker", routine: "RoutineInfo") -> None:
        """problems: the reads without a value."""
        self.checker, self.routine = checker, routine
        self.tracked = {info for info in routine.names.values() if self.is_tracked(info)}
        self.exits: list[Exits] = []
        self.problems: list[Rejected] = []
        self.rule = "DECL-11"

    # True for a variable that the analysis follows.
    @staticmethod
    def is_tracked(info: "VariableInfo") -> bool:
        """DECL-12: not constants, parameters, fixed addresses, static variables, arrays and structs."""
        return (not info.is_param and not info.is_const and not info.is_static and info.node.address is None
                and isinstance(info.kind, (NumberKind, PointerKind)))

    # Check the initializers and the body.
    def run(self) -> list[Rejected]:
        """DECL-13: the initializers in the order of the declarations."""
        state: State = frozenset()
        self.rule = "DECL-13"
        for node in self.routine.node.locals:
            info = self.routine.names.get(node.name)
            if info is None or info.node is not node:
                continue                                    # declared twice
            if node.initial is not None and info.is_static:
                self.read_at_start(info, node.initial)
            elif node.initial is not None:
                self.read(node.initial, state)
                if info in self.tracked:
                    state = state | {info}
        self.rule = "DECL-11"
        self.block(self.routine.node.body, state)
        return self.problems

    # The initializer of a static variable.
    def read_at_start(self, static: "VariableInfo", initial: t.Expr) -> None:
        """STATIC-7: it runs once, before any routine: neither parameters nor other variables of the routine have a value, nor itself."""
        rule, tracked = self.rule, self.tracked
        self.rule = "STATIC-7"
        self.tracked = tracked | {info for info in self.routine.names.values() if (info.is_param or info is static) and isinstance(info.kind, (NumberKind, PointerKind))}
        self.read(initial, frozenset())
        self.rule, self.tracked = rule, tracked

    # Statements one after the other.
    def block(self, statements: list[t.Statement], state: State) -> State:
        """The state behind them."""
        for statement in statements:
            state = self.statement(statement, state)
        return state

    # One statement.
    def statement(self, statement: t.Statement, state: State) -> State:
        """Code that cannot be reached is not looked at (PROG-1)."""
        if state is None:
            return None
        match statement:
            case t.Assign():
                self.read_target(statement.target, state, bool(statement.op))
                self.read(statement.value, state)
                return self.assigned(statement.target, state)
            case t.CallStatement():
                self.read(statement.call, state)
            case t.Return():
                if statement.value is not None:
                    self.read(statement.value, state)
                return None
            case t.If():
                ends: list[State] = []
                for condition, body in statement.parts:
                    if condition is not None:
                        self.read(condition, state)
                    ends.append(self.block(body, state))
                if statement.parts[-1][0] is not None:
                    ends.append(state)                      # without else
                return meet(ends)
            case t.While():
                self.read(statement.condition, state)
                self.loop("loop", statement.body, state)
            case t.Repeat():
                end, exits = self.loop("loop", statement.body, state)
                until = meet([end, *exits.continues])
                if until is not None:
                    self.read(statement.condition, until)
                return meet([until, *exits.breaks])
            case t.For():
                self.read(statement.start, state)
                state = self.assigned(statement.variable, state)
                self.read(statement.bound, state)
                if statement.step is not None:
                    self.read(statement.step, state)
                self.loop("loop", statement.body, state)
            case t.Switch():
                self.read(statement.value, state)
                self.exits.append(Exits("switch"))
                end: State = None
                for _label, body in statement.clauses:
                    end = self.block(body, state)          # a case without break goes on into the next one
                exits = self.exits.pop()
                default = any(label is None for label, _body in statement.clauses)
                return meet([end, *exits.breaks, *([] if default else [state])])
            case t.Jump(kind="BREAK"):
                if self.exits:
                    self.exits[-1].breaks.append(state)
                return None
            case t.Jump():
                inner = next((exits for exits in reversed(self.exits) if exits.kind == "loop"), None)
                if inner is not None:
                    inner.continues.append(state)
                return None
            case t.Asm():
                return state | self.named_in_asm(statement.text)
        return state

    # The body of a loop.
    def loop(self, kind: str, body: list[t.Statement], state: State) -> tuple[State, Exits]:
        """The state at the end of a pass and the exits; behind a while or for loop the state of the entry is left, because
        the body may not run at all."""
        self.exits.append(Exits(kind))
        end = self.block(body, state)
        return end, self.exits.pop()

    # The variables that an asm block names.
    def named_in_asm(self, text: str) -> frozenset["VariableInfo"]:
        """DECL-15: `_PROC$NAME` counts as an assignment."""
        prefix = re.escape(f"_{self.routine.node.name}$")
        names = {match.upper() for match in re.findall(prefix + r"(\w+)", text, re.IGNORECASE)}
        return frozenset(info for info in self.tracked if info.node.name in names)

    # A variable that gets a value.
    def assigned(self, target: t.Expr, state: State) -> State:
        """Only a whole variable counts."""
        info = self.checker.infos.get(target) if isinstance(target, t.Name) else None
        if state is not None and info in self.tracked:
            return state | {info}                           # type: ignore[operator]
        return state

    # What the target of an assignment reads.
    def read_target(self, target: t.Expr, state: State, compound: bool) -> None:
        """Indices and pointers; the variable itself with `op=`."""
        if isinstance(target, t.Name) and not compound:
            return
        self.read(target, state)

    # Report every variable without a value that an expression reads.
    def read(self, e: t.Expr | None, state: State) -> None:
        """DECL-14: `@x` does not read x."""
        if e is None or state is None:
            return
        match e:
            case t.Name():
                info = self.checker.infos.get(e)
                if info in self.tracked and info not in state:
                    self.problems.append(Rejected(self.rule, e.place, f"{e.name} is read before it has a value"))
            case t.Unary(op="@", operand=t.Name()):
                pass
            case t.Unary():
                self.read(e.operand, state)
            case t.Binary():
                self.read(e.left, state)
                self.read(e.right, state)
            case t.Index():
                self.read(e.base, state)
                self.read(e.index, state)
            case t.Field() | t.Deref():
                self.read(e.base, state)
            case t.Call(name="SIZEOF"):
                pass
            case t.Call():
                for argument in e.args:
                    self.read(argument, state)
            case t.List():
                for value in e.values:
                    self.read(value, state)
