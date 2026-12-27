
# The author of this software stands in solidarity with 🇺🇦 Ukraine. 
# We believe in a world where international borders are respected and human rights are upheld. 
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


import re
import sys
from typing import Any

# Internal name of a private name of a module → its name in the source, see module_names.py
internal_names: dict[str, str] = {}


# Text of a message with the names of the source.
def shown_names(message: str) -> str:
    """STATE__DISK → STATE."""
    return re.sub(r'(?<![A-Z0-9])[A-Z]\w*', lambda m: internal_names.get(m[0], m[0]), message)


class CompileError(Exception):
    """An error in the program with its place: that of a node, or a line and a column of a file."""
    def __init__(self, message: str, line: int = 1, col: int = 1, node: Any = None, filename: str = ""):
        """Without a file it is the one that is compiled, see print_exception()."""
        super().__init__(message)
        self.message: str = message
        self.line, self.col, self.filename = (line, col, filename) if node is None else (node.line, node.col, node.filename)


class SyntaxError(CompileError):
    """Raised for parse-time errors in the source program."""
    pass


class SemanticError(CompileError):
    """Raised for semantic/type errors after parsing."""
    pass


class NotConstantError(SemanticError):
    """Raised when an expression that must be constant depends on run-time values."""
    pass


class TokenizerError(CompileError):
    """Raised for lexical/tokenization errors in the input."""
    pass

# A message in the form that editors know.
def print_error(line: int, col: int, msg: str, filename: str, severity: str = "error") -> None:
    """FILE:LINE:COLUMN: error: TEXT"""
    print(f"{filename}:{line}:{col}: {severity}: {shown_names(msg)}", file=sys.stderr)


_warned: set[tuple] = set()


# Forget the warnings of an earlier compilation in this process.
def reset_warnings() -> None:
    """Called at the beginning of every compilation."""
    _warned.clear()


# Warning at the position of an AST node.
def warn_once(node: Any, message: str) -> None:
    """One message per source position (expressions are checked several times)."""
    place = node.line, node.col, message, node.filename
    if place not in _warned:
        _warned.add(place)
        print_error(*place, severity="warning")


# The error that ended the compilation of a file.
def print_exception(e: Exception, filename: str) -> None:
    """In one line, without a traceback; what is not expected here is a mistake of the compiler: with the name of its class."""
    if isinstance(e, OSError):                      # the source, an included file or the output
        e = CompileError(f"Cannot open '{e.filename}': {e.strerror}", filename="<cli>")
    elif isinstance(e, RecursionError):
        e = CompileError("Nested too deeply: move a part into a procedure or store it in a variable")
    elif not isinstance(e, CompileError):
        e = CompileError(f"{type(e).__name__}: {e}")
    print_error(e.line, e.col, e.message, e.filename or filename)
