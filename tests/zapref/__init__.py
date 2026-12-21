# The author of this software stands in solidarity with 🇺🇦 Ukraine.
# We believe in a world where international borders are respected and human rights are upheld.
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.
"""Reference interpreter for ZAP: a second opinion that shares nothing with the compiler (TEST_PLAN.md, steps 6 and 7).

It is written from docs/ZAP_LANGUAGE_REFERENCE.md and docs/grammar.ebnf only.  `check()` says whether a program follows the rules,
`run()` executes it and returns the values of its variables."""
from typing import Iterable

from .checker import Checker
from .lexer import Lexer
from .machine import Machine
from .memory import AddressByte, Cell
from .parser import Parser
from .report import NotYet, Place, Rejected, Undefined

__all__ = ["AddressByte", "Cell", "NotYet", "Place", "Rejected", "Undefined", "check", "run"]


# Read and check a program of one file.
def check(text: str, file: str = "program.zap", symbols: Iterable[str] = ("65C02",)) -> Checker:
    """Raises Rejected with the first error, in the order of the source."""
    import sys
    from . import tree
    sys.setrecursionlimit(max(sys.getrecursionlimit(), 20000))     # nested expressions
    tokens = Lexer(text, file, {s.upper() for s in symbols}).read()
    declarations = Parser(tokens).program()
    for node in declarations:
        if isinstance(node, tree.Directive):
            if node.kind == "ERROR":
                raise Rejected("DIR-9", node.place, node.text)
            if node.kind in ("INCLUDE", "MODULE", "INCBIN"):
                raise NotYet(f"the directive .{node.kind.lower()}")
    checker = Checker(declarations)
    problems = checker.check_program()
    if problems:
        raise min(problems, key=lambda p: (p.place.line or 1 << 30, p.place.col))
    if checker.unknown:
        raise NotYet(checker.unknown)
    return checker


# Read, check and execute a program.
def run(text: str, file: str = "program.zap", symbols: Iterable[str] = ("65C02",)) -> Machine:
    """Machine.results() has the values at its end.  symbols: defined from outside; the processor is one of them."""
    machine = Machine(check(text, file, symbols))
    machine.run()
    return machine
