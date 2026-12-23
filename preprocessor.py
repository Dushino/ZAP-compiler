
# The author of this software stands in solidarity with 🇺🇦 Ukraine. 
# We believe in a world where international borders are respected and human rights are upheld. 
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


#!/usr/bin/env python3
"""Preprocessor for handling conditional compilation directives.

It works on lines, before the tokenizer, but sees comments, strings and ASM blocks like the tokenizer does:
a directive in a comment is only text, and a comment may follow a directive.
"""

import re
from dataclasses import dataclass
from typing import NamedTuple, NoReturn, cast

from errors import CompileError

# What can contain the characters of a comment, and the words that start an ASM block
_LEXEME = re.compile(r'''"(?:\\.|[^"\\])*"? | '(?:\\[^'\\]+|\\.|[^\\])' | /\* | ; | [.#]?[A-Za-z_]\w* | \s+ | .''', re.VERBOSE)
_DIRECTIVE = re.compile(r'\s*(\.\w+)\b(?!\s*=)(.*)', re.DOTALL)       # (not .FIELD = value of a union)


class PreprocessorError(CompileError):
    def __init__(self, message: str, line: int, col: int):
        """Create a preprocessor-specific error with line/column info."""
        super().__init__(message, line=line, col=col)


class SourceLine(NamedTuple):
    """A line that is compiled."""
    number: int     # in the file, from 1
    text: str
    code: str       # the line without comments, in the same columns
    in_asm: bool    # line of an ASM block
    rest: str       # what must stay when a directive is taken out of the line: ends of block comments


@dataclass
class _Conditional:
    """An open .ifdef / .ifndef, or a conditional of ca65 (.if, .ifblank ... in an ASM block), which stays in the
    text with its .else and .endif."""
    active: bool            # the current branch is compiled
    matched: bool | None    # a branch has been compiled; None: conditional of ca65
    line: int
    in_asm: bool            # inside of an ASM block at the start: every branch begins like this
    asm_after: bool         # the same at the end of the compiled branch
    has_else: bool = False


# Names for .define and -D; 6502 and 65C02 are symbols, too.
def valid_symbol(name: str) -> bool:
    """A symbol is defined or not, it has no value."""
    return re.fullmatch(r"[A-Za-z0-9_]+", name) is not None


class Preprocessor:
    def __init__(self, predefined_symbols: set[str] | None = None):
        """Initialize the preprocessor with optional predefined symbols."""
        self.defined_symbols: set[str] = predefined_symbols.copy() if predefined_symbols else set()
        self.kept: list[SourceLine] = []            # result of the last process()
        self._in_asm: bool                              # inside of an ASM block (set by process())
        self._comment: tuple[int, int] | None = None    # line and column of the open block comment

    # The line without its comments.
    def _code(self, line: str, number: int) -> str:
        """Comments are replaced by spaces.  Follows block comments and ASM blocks from line to line."""
        if self._in_asm:
            code = line.partition(';')[0]
            self._in_asm = code.strip().upper() != 'END'
            return code
        code, at = '', 0
        while at < len(line):
            if self._comment:
                end = line.find('*/', at)
                at = len(line) if end == -1 else end + 2
                code = code.ljust(at)
                if end != -1:
                    self._comment = None
                continue
            match = _LEXEME.match(line, at)
            text: str = match[0] if match else line[at]
            if text == ';':
                break
            at += len(text)
            if text == '/*':
                self._comment = (number, at - 1)       # (the comment becomes blanks: ljust() above)
                continue
            code += text
            if text.upper() in ('ASM', '#ASM'):         # the rest of the line belongs to the block
                tail = line[at:].partition(';')[0]
                self._in_asm = tail.strip().upper() != 'END'          # (`asm end` in one line is an empty block)
                return code + tail
        return code

    # The symbol behind .define, .undef, .ifdef or .ifndef.
    @staticmethod
    def _symbol(name: str, args: str, number: int, col: int) -> str:
        """Exactly one word is allowed."""
        words = args.split()
        if not words:
            raise PreprocessorError(f"Missing symbol in {name}", number, col)
        if len(words) > 1:
            raise PreprocessorError(f"Unexpected text behind {name} {words[0]} (a symbol has no value)", number, col)
        if not valid_symbol(words[0]):
            raise PreprocessorError(f"Invalid symbol '{words[0]}' (letters, digits and _ only; a symbol has no value)", number, col)
        return words[0].upper()

    def process(self, source: str) -> tuple[str, set[str]]:
        """Process conditional directives and return filtered source and symbols.

        `kept` has the compiled lines with their numbers for later diagnostics.
        """
        self.kept = []
        self._in_asm, self._comment = False, None
        stack = [_Conditional(True, True, 0, False, False)]
        for number, line in enumerate(source.split('\n'), 1):
            was_asm, was_comment, was_active = self._in_asm, self._comment is not None, stack[-1].active
            code = self._code(line, number)
            match = _DIRECTIVE.match(code)
            removed = match is not None and self._directive(match, number, was_asm, stack)
            # A comment may end in front of the directive and another one may start behind it
            rest = ('*/' if was_comment and was_active else '') + ('/*' if self._comment and stack[-1].active else '')
            if removed and rest:
                self.kept.append(SourceLine(number, rest, '', was_asm, rest))
            elif not removed and was_active:
                self.kept.append(SourceLine(number, line, code, was_asm, rest))

        if len(stack) > 1:
            comment = cast(tuple[int, int] | None, self._comment)       # (set while the lines were read)
            if comment:
                raise PreprocessorError("Missing */ at EOF", *comment)
            raise PreprocessorError("Unclosed .ifdef/.ifndef (missing .endif)", line=stack[-1].line, col=1)
        return '\n'.join(line.text for line in self.kept), self.defined_symbols

    # Carry out one directive.
    def _directive(self, match: re.Match[str], number: int, in_asm: bool, stack: list[_Conditional]) -> bool:
        """False: not a directive of the preprocessor, the line stays."""
        name, args, col = match[1].lower(), match[2], match.start(1) + 1
        top = stack[-1]

        def error(message: str) -> NoReturn:
            raise PreprocessorError(message, number, col)

        if name == '.define':
            if not top.active:
                return True
            macro = in_asm and len(args.split()) > 1        # '.define NAME text' of ca65: for both of them
            symbol = self._symbol(name, args.split()[0] if macro else args, number, col)
            if symbol in self.defined_symbols:
                raise PreprocessorError(f"Symbol '{symbol}' already defined", number, match.string.upper().find(symbol, match.start(2)) + 1)
            self.defined_symbols.add(symbol)
            return not macro
        if name == '.undef':
            if top.active:
                self.defined_symbols.discard(self._symbol(name, args, number, col))
            return True
        if name in ('.ifdef', '.ifndef'):
            defined = self._symbol(name, args, number, col) in self.defined_symbols
            active = top.active and defined == (name == '.ifdef')
            stack.append(_Conditional(active, active, number, in_asm, in_asm))
            return True
        if name.startswith('.if'):
            stack.append(_Conditional(top.active, None, number, in_asm, in_asm))
            return False
        if name not in ('.else', '.elseif', '.endif'):
            return False
        if top.matched is None:
            if name == '.endif':
                stack.pop()
            return False
        if name == '.elseif':
            error("Unknown directive '.ELSEIF' (use .else and another .ifdef)")
        if len(stack) == 1:
            error(f"Unexpected {name} without .ifdef/.ifndef")
        if args.strip():
            error(f"Unexpected text behind {name}")
        if top.active:
            top.asm_after = in_asm
        if name == '.endif':
            stack.pop()
            self._in_asm = top.asm_after
            return True
        if top.has_else:
            error(f"Second .else for the conditional in line {top.line}")
        top.has_else = True
        top.active = stack[-2].active and not top.matched
        self._in_asm = top.in_asm
        return True
