# The author of this software stands in solidarity with 🇺🇦 Ukraine.
# We believe in a world where international borders are respected and human rights are upheld.
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.
"""Which lines and branches of the compiler run: a recorder for sys.monitoring and the list of everything that could run.

A branch is one direction of a conditional jump in the bytecode, so every part of `a and b` counts for itself, and so does
the end of a loop.  Needs Python 3.14 (CodeType.co_branches).
"""
import sys
from pathlib import Path
from types import CodeType
from typing import Iterator

TOOL = 4                        # an identifier that no debugger or profiler uses
Branch = tuple[str, str, int, int, int]         # (file, function, its first line, offset of the jump, direction 0 or 1)
Line = tuple[str, int]


# The code objects of a file: modules, functions, comprehensions.
def code_objects(code: CodeType) -> Iterator[CodeType]:
    """The object itself comes first.  The annotations of functions are not evaluated by a normal run."""
    yield code
    for constant in code.co_consts:
        if isinstance(constant, CodeType) and constant.co_name != "__annotate__":
            yield from code_objects(constant)


# All branches of a source file with their places.
def all_branches(path: Path) -> dict[Branch, tuple[int, int]]:
    """Branch → (line of the condition, line of the target)."""
    result: dict[Branch, tuple[int, int]] = {}
    for code in code_objects(compile(path.read_text(encoding="utf-8-sig"), str(path), "exec")):
        lines = {offset: line or 0 for first, last, line in code.co_lines() for offset in range(first, last, 2)}
        for jump, *targets in code.co_branches():
            for side, target in enumerate(targets):
                result[path.name, code.co_qualname, code.co_firstlineno, jump, side] = lines.get(jump, 0), lines.get(target, 0)
    return result


class Recorder:
    """Collects the lines and branches of the files in one directory.  Every place is reported once, then it costs nothing."""

    def __init__(self, directory: Path) -> None:
        self.directory = str(directory)
        self.lines: set[Line] = set()
        self.branches: set[Branch] = set()
        self.names: dict[str, str] = {}             # file name of a code object → name of the source, "" for other files

    # Name of a source file of the compiler.
    def _name(self, code: CodeType) -> str:
        """Empty for the files of Python itself."""
        name = self.names.get(code.co_filename)
        if name is None:
            path = Path(code.co_filename)
            name = self.names[code.co_filename] = path.name if str(path.parent) == self.directory else ""
        return name

    def _line(self, code: CodeType, line: int):
        name = self._name(code)
        if name:
            self.lines.add((name, line))
        return sys.monitoring.DISABLE

    def _branch(self, code: CodeType, jump: int, side: int):
        name = self._name(code)
        if name:
            self.branches.add((name, code.co_qualname, code.co_firstlineno, jump, side))
        return sys.monitoring.DISABLE

    def start(self) -> None:
        """Until stop(), also in forked processes."""
        monitoring = sys.monitoring
        events = monitoring.events
        monitoring.use_tool_id(TOOL, "ZAP measure")
        monitoring.register_callback(TOOL, events.LINE, self._line)
        monitoring.register_callback(TOOL, events.BRANCH_LEFT, lambda code, jump, _: self._branch(code, jump, 0))
        monitoring.register_callback(TOOL, events.BRANCH_RIGHT, lambda code, jump, _: self._branch(code, jump, 1))
        monitoring.set_events(TOOL, events.LINE | events.BRANCH_LEFT | events.BRANCH_RIGHT)

    def restart(self) -> None:
        """Forget everything: the next test reports all its places again."""
        self.lines, self.branches = set(), set()
        sys.monitoring.restart_events()

    @staticmethod
    def stop() -> None:
        """Other tools can use the identifier again."""
        sys.monitoring.set_events(TOOL, 0)
        sys.monitoring.free_tool_id(TOOL)
