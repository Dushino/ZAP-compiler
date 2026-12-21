# The author of this software stands in solidarity with 🇺🇦 Ukraine.
# We believe in a world where international borders are respected and human rights are upheld.
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.
"""Reference interpreter for ZAP: a second opinion that shares nothing with the compiler (TEST_PLAN.md, steps 6 and 7).

It is written from docs/ZAP_LANGUAGE_REFERENCE.md and docs/grammar.ebnf only.  `check()` says whether a program follows the rules,
`run()` executes it and returns the values of its variables."""
from pathlib import Path
from typing import Iterable

from . import tree
from .checker import Checker
from .lexer import Lexer
from .machine import Machine
from .memory import AddressByte, Cell
from .parser import Parser
from .report import NotYet, Place, Rejected, Undefined

__all__ = ["AddressByte", "Cell", "NotYet", "Place", "Rejected", "Undefined", "check", "run"]


class Files:
    """The files of a program: the first one and those that it includes (MOD-4 to MOD-10)."""

    def __init__(self, symbols: set[str], folders: Iterable[str]) -> None:
        """symbols: shared by all files; folders: of -I, searched behind the folder of the file that includes."""
        self.symbols, self.folders = symbols, [Path(folder) for folder in folders]
        self.loaded: dict[Path, str] = {}               # the files that are loaded or being loaded, with their names
        self.types: dict[str, set[str]] = {}            # file → files whose structs, unions and enums it can use as types (MOD-11)
        self.modules: dict[str, str] = {}               # file → name of its module
        self.order: list[str] = []                      # files whose includes are loaded, the deepest first (MOD-6)

    # The declarations of a file and of the files that it includes, at the places of their .include.
    def load(self, text: str, file: str) -> list[tree.Declaration]:
        """MOD-9: a file is loaded once; a file that includes one that is still being loaded goes on without it (MOD-10)."""
        self.loaded[Path(file).resolve()] = file
        found: list[tree.Declaration] = []
        included: list[str] = []
        for node in Parser(Lexer(text, file, self.symbols).read()).program():
            if isinstance(node, tree.Directive) and node.kind == "ERROR":
                raise Rejected("DIR-9", node.place, node.text)
            if isinstance(node, tree.Directive) and node.kind == "MODULE":
                if node.text in self.modules.values() and self.modules.get(file) != node.text:
                    raise Rejected("MOD-1", node.place, f"two modules have the name {node.text}")
                self.modules.setdefault(file, node.text)
            elif isinstance(node, tree.Directive) and node.kind == "INCLUDE":
                path = self.find(node.text, file, node.place, "MOD-4")
                if path.resolve() not in self.loaded:
                    found += self.load(path.read_text(encoding="utf-8"), str(path))
                included.append(self.loaded[path.resolve()])
                continue
            elif isinstance(node, tree.Directive) and node.kind == "INCBIN":
                self.find(node.text, file, node.place, "DIR-8")         # its bytes are code: no variable depends on them
                continue
            found.append(node)
        self.order.append(file)
        # (a file that is still being loaded has no entry yet: files that include each other, MOD-10)
        self.types[file] = {file}.union(*(self.types.get(name, set()) for name in included))
        return found

    # The path of an included file.
    def find(self, name: str, including: str, place: Place, rule: str) -> Path:
        """MOD-8: in the folder of the including file, then in those of -I."""
        for folder in [Path(including).parent, *self.folders]:
            if (folder / name).is_file():
                return folder / name
        raise Rejected(rule, place, f"the file {name} does not exist")


# Read and check a program.
def check(text: str, file: str = "program.zap", symbols: Iterable[str] = ("65C02",), folders: Iterable[str] = (), module: bool = False) -> Checker:
    """Raises Rejected with the first error, in the order of the source.  folders: of the option -I; module: of --module, a module
    alone, without main() (MOD-3)."""
    import sys
    sys.setrecursionlimit(max(sys.getrecursionlimit(), 20000))     # nested expressions
    files = Files({s.upper() for s in symbols}, folders)
    declarations = files.load(text, file)
    checker = Checker(declarations, files.modules, files.order, files.types, module, files.symbols)
    problems = checker.check_program()
    if problems:
        raise min(problems, key=lambda p: (p.place.file != file, p.place.line or 1 << 30, p.place.col))
    if checker.unknown:
        raise NotYet(checker.unknown)
    return checker


# Read, check and execute a program.
def run(text: str, file: str = "program.zap", symbols: Iterable[str] = ("65C02",), zeroed: bool = False, folders: Iterable[str] = (),
        steps: int = 2_000_000) -> Machine:
    """Machine.results() has the values at its end.  symbols: defined from outside; the processor is one of them.
    zeroed: global variables and the memory with numbers start with 0, as in the simulator (not a promise of the language).
    steps: statements and passes of loops, more is a program that does not end."""
    machine = Machine(check(text, file, symbols, folders), zeroed, steps)
    machine.run()
    return machine
