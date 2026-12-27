
# The author of this software stands in solidarity with 🇺🇦 Ukraine. 
# We believe in a world where international borders are respected and human rights are upheld. 
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.



"""Lexical analyser for the ZAP language.

Converts source text into a list of Token objects: names and keywords, numbers ($HEX, 0xHEX, %BIN, 0bBIN,
decimal), 'char' constants, strings, operators, the text of ASM blocks.  Comments are left out.
"""

import re
from bisect import bisect_right
from dataclasses import dataclass
from typing import NoReturn, cast
from token_types import *
from errors import TokenizerError

ESCAPES: dict[str, str] = {"n": "\n", "t": "\t", "\"": "\"", "'": "'", "\\": "\\"}      # \0 is an octal escape (\012 is 10)

# Words in upper case with the kind of their token; any other word is an identifier.
WORDS: dict[str, str] = {
    **dict.fromkeys(("PROC", "FUNC", "STRUCT", "UNION", "ENUM", "IF", "ELSE", "ELSEIF", "END", "FOR", "TO", "STEP", "WHILE", "REPEAT",
                     "UNTIL", "SWITCH", "CASE", "DEFAULT", "RETURN", "BREAK", "CONTINUE", "ASM"), TOK_KEYWORD),
    **dict.fromkeys(("BYTE", "WORD", "LONG"), TOK_TYPE),
    **dict.fromkeys(("CONST", "STATIC", "VOLATILE", "PORT"), TOK_TYPEMOD)}

# Operators and punctuation with the kind of their token; the longest one counts.
SIGNS: dict[str, str] = {
    **dict.fromkeys(("+", "-", "*", "/", "%", ">", "<", "[", "]", "&", "|", "~", "^", "!", ".",
                     "==", "!=", "<=", ">=", "&&", "||", "<<", ">>"), TOK_OP),
    **dict.fromkeys(("+=", "-=", "*=", "/=", "%=", "&=", "|=", "^=", "<<=", ">>="), TOK_COMPOUNDASSIGN),
    "=": TOK_EQU, ",": TOK_DELIM, "(": TOK_LBRACE, ")": TOK_RBRACE, "{": TOK_LCURLY, "}": TOK_RCURLY, "@": TOK_AT}

# Only ASCII letters, digits and blanks: characters above 127 are possible in comments (PROG-9).
_BLANKS = re.compile(r"(?:\s+|;[^\n]*)+", re.ASCII)
_COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)
_LINE = re.compile(r"[^\n]*")
_WORD = re.compile(r"[A-Za-z][A-Za-z0-9_]*")
_LETTER = re.compile(r"\w", re.ASCII)
_MODIFIER = re.compile(r"#([A-Za-z][A-Za-z0-9_]*)")
_NUMBER = re.compile(r"(?:\$|0[xX])(?P<hex>[0-9A-Fa-f]*)|(?:%(?=[01])|0[bB])(?P<bin>[01]*)|(?P<dec>[0-9]+)")
_STRING = re.compile(r'"((?:[^"\\\n]|\\[^\n])*)"')
_CHARACTER = re.compile(r"\\(?:b[01]{1,8}|x[0-9A-Fa-f]{0,2}|[0-7]{1,3}|[^\n])|[^\\\n]")
_SIGN = re.compile("|".join(re.escape(sign) for sign in sorted(SIGNS, key=len, reverse=True)))


@dataclass
class Token:
    """Simple token container with source position."""
    type: str
    value: str                          # upper case except for strings and ASM blocks; a number as a decimal one
    line: int
    col: int
    error: tuple[str, int] | None = None    # a mistake and its column: the parser reports it when it uses the token as a value

    # True when the token has this kind and one of these texts.
    def matches(self, kind: str, *values: str) -> bool:
        """A text in quotes can be the same as that of an operator."""
        return self.type == kind and self.value in values

    def __repr__(self) -> str:
        """Return a concise debug representation of the token."""
        return f"Token({self.type!r}, {self.value!r}, {self.line}:{self.col})"


class Tokenizer:
    """tokenize() returns the tokens of a source text."""

    # The text of a file without the directives of the preprocessor.
    def __init__(self, src: str) -> None:
        """Lines and columns count from 1."""
        self.src: str = src
        self.pos: int = 0
        self.line_starts: list[int] = [0] + [k + 1 for k, c in enumerate(src) if c == "\n"]
        self.tokens: list[Token] = []

    # Line and column of a character.
    def _place(self, pos: int) -> tuple[int, int]:
        """pos: its index in the text."""
        line: int = bisect_right(self.line_starts, pos)
        return line, pos - self.line_starts[line - 1] + 1

    # An error at a character.
    def _error(self, message: str, pos: int) -> NoReturn:
        """The first one ends the compilation."""
        line, col = self._place(pos)
        raise TokenizerError(message, line=line, col=col)

    # Append a token that begins at a character.
    def _emit(self, kind: str, start: int, value: str) -> Token:
        """The token, for the place of a mistake in it."""
        self.tokens.append(Token(kind, value, *self._place(start)))
        return self.tokens[-1]

    def tokenize(self) -> list[Token]:
        """The last one is TOK_EOF, at the last character of the text."""
        while self._skip_blanks():
            start: int = self.pos
            ch: str = self.src[start]
            if word := _WORD.match(self.src, start):
                self.pos = word.end()
                name: str = word[0].upper()
                self._emit(WORDS.get(name, TOK_IDENT), start, name)
                if name == "ASM":
                    self._read_asm_block()
            elif ch == '"':
                self._read_string()
            elif ch == "'":
                self._read_character()
            elif ch == "#":
                if self._read_modifier() == "ASM":          # the body is assembly from the next line on
                    self._read_modifiers_behind_asm()
                    self._read_asm_block()
            elif (number := _NUMBER.match(self.src, start)) and not (ch == "%" and self._behind_operand()):
                self._read_number(number)
            elif sign := _SIGN.match(self.src, start):
                self.pos = sign.end()
                kind: str = SIGNS[sign[0]]
                self._emit(kind, start, sign[0][:-1] if kind == TOK_COMPOUNDASSIGN else sign[0])        # (+= is "+")
            elif ch == "_":
                self._error("'_' is not allowed as first character", start)
            else:
                self._error(f"Unknown character: {ch if ch.isprintable() else f'U+{ord(ch):04X}'}", start)
        self._emit(TOK_EOF, len(self.src) - 1, "")      # (an empty text has no error at its end)
        return self.tokens

    # Skip blanks, line ends and comments.
    def _skip_blanks(self) -> bool:
        """False at the end of the text."""
        while True:
            if blanks := _BLANKS.match(self.src, self.pos):
                self.pos = blanks.end()
            if not self.src.startswith("/*", self.pos):
                return self.pos < len(self.src)
            comment = _COMMENT.match(self.src, self.pos)
            if comment is None:
                self._error("Missing */ at EOF", self.pos)
            self.pos = comment.end()

    # A number: $1F, 0x1F, %101, 0b101 or 123.
    def _read_number(self, found: re.Match[str]) -> None:
        """found: a match of _NUMBER, perhaps without digits."""
        start, self.pos = found.span()
        kind = cast(str, found.lastgroup)
        digits: str = found[kind]
        if not digits:
            self._error(f"{'Hexadecimal' if kind == 'hex' else 'Binary'} digit expected", start)
        # (the count of the digits first: int() of Python refuses decimal numbers with more than 4300 digits)
        if kind == "dec" and len(digits.lstrip("0")) > 10 or (value := int(digits, {"hex": 16, "bin": 2, "dec": 10}[kind])) > 0xFFFFFFFF:
            text: str = found[0]
            self._error(f"Number {text if len(text) <= 40 else text[:36] + '…'} does not fit in 32 bits", start)
        token: Token = self._emit(TOK_NUMBER, start, str(value))
        if behind := _LETTER.match(self.src, self.pos):             # LEX-8: `0b12`, `123abc` (as in C)
            # (reported where the number is a value: `byte 1abc` is "Expected identifier, got number")
            token.error = f"Invalid character '{behind[0]}' in number", token.col + self.pos - start

    # True behind a value: there % is the operator (a%10), anywhere else %10 is a binary number.
    def _behind_operand(self) -> bool:
        """Behind ^ a number follows an exclusive or (a ^ %10)."""
        last: Token | None = self.tokens[-1] if self.tokens else None
        return last is not None and (last.type in (TOK_IDENT, TOK_NUMBER, TOK_RBRACE) or (last.type, last.value) == (TOK_OP, "]"))

    # "text" with escape sequences.
    def _read_string(self) -> None:
        """It ends in its line."""
        found = _STRING.match(self.src, self.pos)
        if found is None:
            self._error("Missing end of string", self.pos)
        text: str = "".join(self._character(c, "string literal") for c in _CHARACTER.finditer(self.src, *found.span(1)))
        self._emit(TOK_STRING, self.pos, text)
        self.pos = found.end()

    # 'x': the number of its code.
    def _read_character(self) -> None:
        """Three quotes are the code of the quote."""
        found = _CHARACTER.match(self.src, self.pos + 1)
        if found is None:
            self._error("Missing end of character literal", self.pos)
        code: int = ord(self._character(found, "character literal"))
        if not self.src.startswith("'", found.end()):
            self._error("Expected closing quote in character literal", found.end())
        self._emit(TOK_NUMBER, self.pos, str(code))
        self.pos = found.end() + 1

    # The character that a match of _CHARACTER stands for.
    def _character(self, found: re.Match[str], where: str) -> str:
        """\\n, \\t, \\", \\', \\\\, \\xHH, \\OOO (octal), \\bBBBBBBBB (binary).  where: for the message."""
        text, at = found[0], found.start()
        if text[0] != "\\":
            if ord(text) > 127:             # CHAR-9: codes above 127 are written as escapes
                hint: str = f"Use \\x{ord(text):02X} escape instead." if ord(text) < 256 else "A character is one byte, use an \\xHH escape."
                self._error(f"Non-ASCII character in {where} (U+{ord(text):04X}). {hint}", at)
            return text
        kind, digits = text[1], text[2:]
        if kind in ESCAPES:
            return ESCAPES[kind]
        if kind in "01234567":
            if int(text[1:], 8) > 255:
                self._error(f"Octal escape out of range (0-377): {text}", at)
            return chr(int(text[1:], 8))
        if kind == "x" and not digits:
            self._error("Expected hex digit after \\x", at)
        if not digits:
            self._error(f"Unknown escape sequence: {text}", at)
        return chr(int(digits, 16 if kind == "x" else 2))

    # A modifier: # and a name.
    def _read_modifier(self) -> str:
        """Its name in upper case."""
        found = _MODIFIER.match(self.src, self.pos)
        if found is None:
            self._error("Expected identifier after '#'", self.pos)
        self._emit(TOK_DECLMOD, self.pos, found[1].upper())
        self.pos = found.end()
        return found[1].upper()

    # The rest of the line behind #ASM: more modifiers and a comment.
    def _read_modifiers_behind_asm(self) -> None:
        """Anything else is an error; the body begins in the next line."""
        end: int = self._line_end()
        while self.pos < end:
            if blanks := _BLANKS.match(self.src, self.pos, end):
                self.pos = blanks.end()
            elif self.src[self.pos] == "#":
                self._read_modifier()
            else:
                self._error("Only modifiers and a comment can follow #ASM in its line", self.pos)
        self.pos = min(end + 1, len(self.src))

    # End of the current line.
    def _line_end(self) -> int:
        """The place of the line end or of the end of the text."""
        return cast(re.Match[str], _LINE.match(self.src, self.pos)).end()

    # The lines of an ASM block up to END (a comment may follow END).
    def _read_asm_block(self) -> None:
        """The block begins here, behind `asm` or in the line below #ASM."""
        start: int = self.pos
        while True:
            at: int = self.pos
            self.pos = self._line_end()
            if self.src[at:self.pos].partition(";")[0].strip().upper() == "END":
                self._emit(TOK_ASM_BLOCK, start, self.src[start:at])
                return
            if self.pos == len(self.src):
                self._error("Missing END for ASM block", start)
            self.pos += 1
