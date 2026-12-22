
# The author of this software stands in solidarity with 🇺🇦 Ukraine. 
# We believe in a world where international borders are respected and human rights are upheld. 
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.



"""Lexical analyser for the ZAP language.

Converts source text into a stream of Token objects.  Handles $HEX,
%BIN, decimal literals, 'char' constants, ;line and /* block */
comments, string literals, and all ZAP keywords/operators.
"""

from dataclasses import dataclass
from token_types import *
from errors import TokenizerError

ESCAPES: dict[str, str]         = {"n":"\n","t":"\t","\"":"\"","'":"'","\\":"\\"}     # \0 is an octal escape (\012 is 10)
KEYWORDS: set[str]        = {"proc", "func", "struct", "union", "enum",
                   "if","else", "elseif", "end",
                   "for", "to", "step",
                   "while", "repeat", "until",
                   "switch", "case", "default",
                   "return", "break", "continue",
                   "asm"}
TYPES: set[str]           = {"byte", "word", "long"}
TYPEMOD: set[str]         = {"const", "static", "volatile", "port"}
SINGLE_OPS: set[str]      = set("+-*/%><[]&|~^!")
TWO_CHAR_OPS: set[str]    = {"==","!=","<=",">=","&&","||","<<",">>"}
# Compound assignment operators — value stored is the bare operator (without '=')
COMPOUND_ASSIGN_TWO: dict[str, str] = {
    "+=": "+", "-=": "-", "*=": "*", "/=": "/", "%=": "%",
    "&=": "&", "|=": "|", "^=": "^",
}
COMPOUND_ASSIGN_THREE: dict[str, str] = {
    "<<=": "<<", ">>=": ">>",
}
DELIMIN: set[str]         = {","}

@dataclass
class Token:
    """Simple token container with source position."""
    type: str
    value: str
    line: int
    col: int
    error: str = ""                     # a mistake that the parser reports when it uses the token as a value
    error_col: int = 0
    def __repr__(self) -> str:
        """Return a concise debug representation of the token."""
        return f"Token({self.type!r}, {self.value!r}, {self.line}:{self.col})"


# Letters and digits of names and numbers: ASCII only, str.isalpha() and str.isdigit() know many more.
def _is_letter(ch: str) -> bool:
    """a-z, A-Z"""
    return ch.isascii() and ch.isalpha()


def _is_digit(ch: str) -> bool:
    """0-9"""
    return ch.isascii() and ch.isdigit()


class Tokenizer:
    def __init__(self, src: str) -> None:
        """Initialize tokenizer state for the given source text."""
        self.src: str = src
        self.pos = 0
        self.line = 1
        self.col = 1
        self.pline = 1
        self.pcol = 1
        self.sline = 1
        self.scol = 1
        self.length: int = len(src)
        self.tokenList: list[Token] = []

    def _getTokens(self) -> list[Token]:
        """Return the collected tokens after tokenization."""
        return self.tokenList

    def _peek(self, offset=0) -> str | None:
        """Peek ahead in the source without consuming characters."""
        i: int = self.pos + offset
        if i < self.length:
            return self.src[i]
        return None

    def _advance(self, n=1) -> str | None:
        """Advance the cursor by n characters while tracking line/column; the next character, None at the end.  The callers
        have looked at the characters before (never beyond the end)."""
        for _ in range(n):
            self.pline: int = self.line
            self.pcol: int = self.col
            ch: str = self.src[self.pos]
            self.pos += 1
            if ch == '\n':
                self.line += 1
                self.col = 1
            else:
                self.col += 1
        return self._peek()

    def _process_escape_sequence(self) -> str:
        """Process escape sequence and return the character.

        Supported escape sequences:
        - \\n, \\t - control chars
        - \\0 - null byte
        - \\" - double quote
        - \\' - single quote
        - \\\\ - backslash
        - \\xHH - hex byte (e.g., \\xFF)
        - \\OOO - octal byte (e.g., \\377 for 255)
        - \\bBBBBBBBB - binary byte (e.g., \\b11111111 for 255)
        """
        esc: str = self.src[self.pos]          # (the callers end the literal at the end of the line or file)
        at: dict[str, int] = {"line": self.pline, "col": self.pcol}        # the backslash: errors are reported there

        # Binary escape: \bBBBBBBBB (1-8 binary digits, at most 255)
        if esc == 'b' and self._peek(1) in ('0', '1'):
            self._advance(1)
            binary_digits: str = ""
            while len(binary_digits) < 8 and (c := self._peek()) is not None and c in "01":
                binary_digits += c
                self._advance(1)
            return chr(int(binary_digits, 2))
        
        # Standard single-character escapes
        if esc in ESCAPES:
            self._advance(1)
            return ESCAPES[esc]
        
        # Hex escape: \xHH (1-2 hex digits)
        if esc == 'x':
            self._advance(1)
            hex_digits: str = ""
            while len(hex_digits) < 2 and (c := self._peek()) is not None and c in "0123456789abcdefABCDEF":
                hex_digits += c
                self._advance(1)
            if not hex_digits:
                raise TokenizerError("Expected hex digit after \\x", **at)
            return chr(int(hex_digits, 16))
        
        # Octal escape: \OOO (1-3 octal digits)
        if esc in "01234567":
            octal_digits: str = ""
            while len(octal_digits) < 3 and (c := self._peek()) is not None and c in "01234567":
                octal_digits += c
                self._advance(1)
            value = int(octal_digits, 8)
            if value > 255:
                raise TokenizerError(f"Octal escape out of range (0-377): \\{octal_digits}", **at)
            return chr(value)
        
        raise TokenizerError(f"Unknown escape sequence: \\{esc}", **at)

    # A character of a string or character literal (CHAR-9): codes above 127 are written as escapes.
    def _check_ascii(self, c: str, where: str) -> None:
        """At the position of the character."""
        if ord(c) > 127:
            raise TokenizerError(
                f"Non-ASCII character in {where} (U+{ord(c):04X}). "
                + (f"Use \\x{ord(c):02X} escape instead." if ord(c) < 256 else "A character is one byte, use an \\xHH escape."),
                line=self.line, col=self.col)

    def _emit(self, ttype: str, start_line: int, start_col: int, value: str | None = None) -> None:
        """Create and append a token with normalized casing rules."""
        if value is None:
            value = ""
        # Keep strings case-sensitive, but uppercase identifiers, keywords and types
        if ttype in (TOK_STRING, TOK_ASM_BLOCK):
            t1 = Token(ttype, value, start_line, start_col)
        else:
            t1 = Token(ttype, value.upper(), start_line, start_col)
        self.tokenList.append(t1)

    # Number token; `digits` with the prefix 0x or 0b for the parser.
    def _emit_number(self, start: int, digits: str) -> None:
        """start: position of the number in the source, as it is written there."""
        decimal: bool = digits[:2] not in ("0x", "0b")
        # (the count of the digits first: int() of Python refuses decimal numbers with more than 4300 digits)
        if decimal and len(digits.lstrip("0")) > 10 or int(digits, 0) > 0xFFFFFFFF:
            text: str = self.src[start:self.pos]
            raise TokenizerError(f"Number {text if len(text) <= 40 else text[:36] + '…'} does not fit in 32 bits", line=self.sline, col=self.scol)
        self._emit(TOK_NUMBER, self.sline, self.scol, digits)
        behind: str = self.src[self.pos:self.pos + 1]
        if behind and (_is_letter(behind) or _is_digit(behind) or behind == "_"):      # LEX-8: `0b12`, `123abc` (as in C)
            # (reported where the number is a value: `byte 1abc` is "Expected identifier, got number" in the older test fail/067)
            self.tokenList[-1].error = f"Invalid character '{behind}' in number"
            self.tokenList[-1].error_col = self.scol + self.pos - start

    # True behind a value: there % is the operator (a%10), anywhere else %10 is a binary number.
    def _behind_operand(self) -> bool:
        """Behind ^ a number follows an exclusive or (a ^ %10)."""
        last: Token | None = self.tokenList[-1] if self.tokenList else None
        return last is not None and (last.type in (TOK_IDENT, TOK_NUMBER, TOK_RBRACE) or last.type == TOK_OP and last.value == "]")

    def _consume_asm_block(self) -> None:
        """Read an inline ASM block until the matching END line (a comment may follow END)."""
        start_line: int = self.line
        start_col: int = self.col
        block_parts: list[str] = []
        while True:
            if self._peek() is None:
                raise TokenizerError("Missing END for ASM block", line=start_line, col=start_col)
            line_start: int = self.pos
            while self._peek() not in (None, "\n"):
                self._advance()
            line_text: str = self.src[line_start:self.pos]
            if line_text.partition(";")[0].strip().upper() == "END":
                break
            block_parts.append(line_text)
            if self._peek() == "\n":
                block_parts.append("\n")
                self._advance()
        self._emit(TOK_ASM_BLOCK, start_line, start_col, "".join(block_parts))

    # Skip a comment that begins with ; up to the end of its line.
    def _skip_to_line_end(self) -> None:
        """The line end stays."""
        while self._peek() not in (None, '\n'):
            self._advance(1)

    # A modifier: # and a name, the current character is the #.
    def _read_modifier(self) -> str:
        """Its name in upper case; the token is appended."""
        self.sline, self.scol = self.line, self.col
        self._advance(1)
        start: int = self.pos
        nxt: str | None = self._peek()
        if nxt is None or not _is_letter(nxt):
            raise TokenizerError("Expected identifier after '#'", line=self.sline, col=self.scol)
        while (c := self._peek()) is not None and (_is_letter(c) or _is_digit(c) or c == '_'):
            self._advance(1)
        text: str = self.src[start:self.pos].upper()
        self._emit(TOK_DECLMOD, self.sline, self.scol, text)
        return text

    # The rest of the line behind #ASM: more modifiers and a comment.
    def _modifiers_behind_asm(self) -> None:
        """Anything else is an error; the body begins in the next line."""
        while (c := self._peek()) not in (None, '\n'):
            if c.isspace():
                self._advance(1)
            elif c == ';':
                self._skip_to_line_end()
            elif c == '#':
                self._read_modifier()
            else:
                raise TokenizerError("Only modifiers and a comment can follow #ASM in its line", line=self.line, col=self.col)
        if self._peek() == '\n':
            self._advance(1)

    def tokenize(self) -> None:
        """Tokenize the entire source into a list of tokens (once: the positions begin with those of __init__)."""
        while True:
            ch: str | None = self._peek(0)
            if ch is None:
                self._emit(TOK_EOF, self.pline, self.pcol, "")
                return

            if ch.isspace():
                self._advance()
                continue

            self.sline: int = self.line
            self.scol: int = self.col

            # Single-line comment
            if ch == ';':
                self._skip_to_line_end()
                continue

            # Block comment /* ... */
            if ch == '/' and self._peek(1) == '*':
                self._advance(2)
                while True:
                    if self._peek() is None:
                        raise TokenizerError("Missing */ at EOF", line=self.sline, col=self.scol)
                    if self._peek() == '*' and self._peek(1) == '/':
                        self._advance(2)
                        break
                    self._advance(1)
                continue

            # String literal
            if ch == '"':
                self._advance(1)
                buf: list[str] = []
                while True:
                    c: str | None = self._peek()
                    if c is None or c == '\n' or c == '\\' and self._peek(1) in (None, '\n'):
                        raise TokenizerError("Missing end of string", line=self.sline, col=self.scol)
                    if c == '\\':
                        self._advance(1)
                        escaped_char: str = self._process_escape_sequence()
                        buf.append(escaped_char)
                        continue
                    if c == '"':
                        self._advance(1)
                        break
                    self._check_ascii(c, "string literal")
                    buf.append(c)
                    self._advance(1)
                self._emit(TOK_STRING, self.sline, self.scol, "".join(buf))
                continue

            # $<hex>
            if ch == '$':
                self._advance(1)
                startp: int = self.pos
                while True:
                    c: str | None = self._peek()
                    if c is None or not (_is_digit(c) or c.lower() in "abcdef"):
                        break
                    self._advance(1)
                if startp == self.pos:
                    raise TokenizerError("Hexadecimal digit expected", line=self.sline, col=self.scol)
                self._emit_number(startp - 1, "0x" + self.src[startp:self.pos])
                continue

            # %<binary>
            if ch == '%' and self._peek(1) in ('0', '1') and not self._behind_operand():
                self._advance(1)
                startp: int = self.pos
                while True:
                    c: str | None = self._peek()
                    if c is None or c not in '01':
                        break
                    self._advance(1)
                self._emit_number(startp - 1, "0b" + self.src[startp:self.pos])     # (a 0 or 1 is behind % already)
                continue

            # 0x / 0X
            if ch == '0' and (self._peek(1) in ('x', 'X')):
                startp: int = self.pos
                ch2: str | None = self._advance(2)
                if ch2 is None or not (_is_digit(ch2) or ch2.lower() in 'abcdef'):
                    raise TokenizerError("Hexadecimal digit expected", line=self.sline, col=self.scol)
                while True:
                    c: str | None = self._peek()
                    if c is None or not (_is_digit(c) or c.lower() in 'abcdef'):
                        break
                    self._advance(1)
                self._emit_number(startp, self.src[startp:self.pos])
                continue

            # 0b / 0B
            if ch == '0' and (self._peek(1) in ('b', 'B')):
                startp: int = self.pos
                ch2: str | None = self._advance(2)
                if ch2 not in ('0', '1'):           # (also at the end of the file: None)
                    raise TokenizerError("Binary digit expected", line=self.sline, col=self.scol)
                while True:
                    c: str | None = self._peek()
                    if c not in ('0', '1'):
                        break
                    self._advance(1)
                self._emit_number(startp, self.src[startp:self.pos])
                continue

            # ASCII character literal 'x'
            if ch == '\'':
                self._advance(1)
                c: str | None = self._peek()
                if c is None or c == '\n' or c == '\\' and self._peek(1) in (None, '\n'):
                    raise TokenizerError("Missing end of character literal", line=self.sline, col=self.scol)
                if c == '\\':
                    self._advance(1)
                    escaped_char: str = self._process_escape_sequence()
                    char_val: int = ord(escaped_char)
                else:
                    self._check_ascii(c, "character literal")
                    char_val: int = ord(c)
                    self._advance(1)
                if self._peek() != '\'':
                    raise TokenizerError("Expected closing quote in character literal", line=self.line, col=self.col)
                self._advance(1)
                self._emit(TOK_NUMBER, self.sline, self.scol, str(char_val))
                continue

            # '=' and '=='
            if ch == '=':
                ch2: str | None = self._peek(1)
                if ch2 == '=':
                    self._emit(TOK_OP, self.sline, self.scol, '==')
                    self._advance(2)
                else:
                    self._emit(TOK_EQU, self.sline, self.scol, '')
                    self._advance(1)
                continue

            # decimal number
            if _is_digit(ch):
                start: int = self.pos
                while True:
                    c: str | None = self._peek()
                    if c is None or not _is_digit(c):
                        break
                    self._advance(1)
                self._emit_number(start, self.src[start:self.pos].lstrip('0') or '0')
                continue

            # leading underscore is invalid
            if ch == '_':
                raise TokenizerError("'_' is not allowed as first character", line=self.sline, col=self.scol)

            # identifiers, keywords, types (no longer accepts leading .)
            if _is_letter(ch):
                start: int = self.pos
                while True:
                    c: str | None = self._peek()
                    if c is None or not (_is_digit(c) or _is_letter(c) or c == '_'):
                        break
                    self._advance(1)
                text: str = self.src[start:self.pos]
                if text.lower() in TYPES:
                    self._emit(TOK_TYPE, self.sline, self.scol, text.upper())
                    continue
                if text.lower() in TYPEMOD:
                    self._emit(TOK_TYPEMOD, self.sline, self.scol, text.upper())
                    continue
                if text.lower() in KEYWORDS:
                    self._emit(TOK_KEYWORD, self.sline, self.scol, text.upper())
                    if text.lower() == 'asm':
                        self._consume_asm_block()
                    continue
                self._emit(TOK_IDENT, self.sline, self.scol, text)
                continue

            # Declaration modifiers like #KEEP, #NOEXPORT, #EXPORT
            if ch == '#':
                if self._read_modifier() == 'ASM':
                    # #asm on a proc means the entire body is raw assembly: it is read from the next line on, so that the
                    # tokenizer never tries to read ca65 syntax (e.g. lda #$FF)
                    self._modifiers_behind_asm()
                    self._consume_asm_block()
                continue

            # compound assignment and two-char ops
            c1: str = ch
            c2: str = self._peek(1) or ''
            di: str = c1 + c2

            # Three-char compound assignments: <<= and >>= (must precede two-char ops)
            c3_ch: str = self._peek(2) or ''
            tri: str = di + c3_ch
            if tri in COMPOUND_ASSIGN_THREE:
                self._emit(TOK_COMPOUNDASSIGN, self.sline, self.scol, COMPOUND_ASSIGN_THREE[tri])
                self._advance(3)
                continue

            # Two-char compound assignments: +=, -=, *=, /=, %=, &=, |=, ^=
            if di in COMPOUND_ASSIGN_TWO:
                self._emit(TOK_COMPOUNDASSIGN, self.sline, self.scol, COMPOUND_ASSIGN_TWO[di])
                self._advance(2)
                continue

            if di in TWO_CHAR_OPS:
                self._emit(TOK_OP, self.sline, self.scol, di)
                self._advance(2)
                continue

            # single-char ops and punctuation
            if ch in SINGLE_OPS:
                self._emit(TOK_OP, self.sline, self.scol, ch)
                self._advance(1)
                continue

            if ch == '{':
                self._advance(1)
                self._emit(TOK_LCURLY, self.sline, self.scol, ch)
                continue

            if ch == '}':
                self._advance(1)
                self._emit(TOK_RCURLY, self.sline, self.scol, ch)
                continue

            if ch in DELIMIN:
                self._emit(TOK_DELIM, self.sline, self.scol, ch)
                self._advance(1)
                continue

            if ch == '(':
                self._advance(1)
                self._emit(TOK_LBRACE, self.sline, self.scol, ch)
                continue

            if ch == ')':
                self._advance(1)
                self._emit(TOK_RBRACE, self.sline, self.scol, ch)
                continue

            if ch == '@':
                self._advance(1)
                self._emit(TOK_AT, self.sline, self.scol, ch)
                continue

            if ch == '.':
                self._advance(1)
                self._emit(TOK_OP, self.sline, self.scol, ch)
                continue

            # Unknown char: report error
            raise TokenizerError(f"Unknown character: {ch}", line=self.sline, col=self.scol)
        return