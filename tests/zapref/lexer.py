# The author of this software stands in solidarity with 🇺🇦 Ukraine.
# We believe in a world where international borders are respected and human rights are upheld.
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.
"""Preprocessor and lexer in one pass over the text (rules LEX, CHAR, DIR of tests/RULES.md).

Written from the language reference only: nothing here may be copied from the compiler."""
import re
from dataclasses import dataclass
from typing import Any

from .report import Place, Rejected

WORDS = frozenset("""BYTE WORD LONG CONST STATIC VOLATILE PORT PROC FUNC STRUCT UNION ENUM END IF ELSE ELSEIF WHILE REPEAT UNTIL FOR
    TO STEP SWITCH CASE DEFAULT BREAK CONTINUE RETURN ASM""".split())
MODIFIERS = frozenset("KEEP NOEXPORT EXPORT RD WR ASM INTERRUPT COPY PORT ZP BSS".split())
CONDITIONS = frozenset("IFDEF IFNDEF ELSE ENDIF".split())
PREPROCESSOR = CONDITIONS | {"DEFINE", "UNDEF"}
TEXT_DIRECTIVES = frozenset("ERROR WARNING INFO INCLUDE MODULE INCBIN".split())
SIGNS = ("<<=", ">>=", "<<", ">>", "<=", ">=", "==", "!=", "&&", "||", "+=", "-=", "*=", "/=", "%=", "&=", "|=", "^=",
         *"+-*/%&|^~!@=<>()[]{},.:")
ESCAPES = {"n": 10, "t": 9, '"': 34, "'": 39, "\\": 92}
MAX_NUMBER = 0xFFFFFFFF


@dataclass(frozen=True)
class Token:
    """kind: name, word (reserved), number, text, sign, modifier, directive, asm, end."""
    kind: str
    value: Any
    place: Place

    def __str__(self) -> str:
        """For messages."""
        return "end of the file" if self.kind == "end" else f"'{self.value}'"


class Lexer:
    """One source file.  The set of symbols is shared by all files of a program."""

    def __init__(self, text: str, file: str, symbols: set[str]) -> None:
        """symbols: defined with `.define` or -D, in upper case."""
        self.text, self.file, self.symbols = text.removeprefix("\ufeff").replace("\r\n", "\n").replace("\r", "\n"), file, symbols
        self.at, self.line, self.line_start = 0, 1, 0
        self.tokens: list[Token] = []
        self.conditions: list[dict[str, Any]] = []      # open .ifdef: place, active, inactive outside of it, else seen
        self.raw_body = False                           # behind #ASM: the lines up to `end` are assembler

    # Position of a character.
    def place(self, at: int | None = None) -> Place:
        """The current one without an argument."""
        return Place(self.file, self.line, (self.at if at is None else at) - self.line_start + 1)

    # Go on by some characters and count the lines.
    def skip(self, count: int) -> str:
        """Returns them."""
        part = self.text[self.at:self.at + count]
        self.at += len(part)
        lines = part.count("\n")
        if lines:
            self.line += lines
            self.line_start = self.at - len(part) + part.rindex("\n") + 1
        return part

    # Match a regular expression at the current position.
    def match(self, pattern: str) -> str:
        """Empty when it does not match; does not go on."""
        found = re.compile(pattern).match(self.text, self.at)
        return found[0] if found else ""

    # Skip blanks and comments; True when a new line has begun (or the file).
    def skip_blanks(self, new_line: bool, inside_line: bool = False) -> bool:
        """inside_line: stop in front of the end of the line."""
        while self.at < len(self.text):
            if self.text[self.at] == "\n":
                if inside_line:
                    return new_line
                self.skip(1)
                new_line = True
                if self.raw_body:
                    self.raw_body = False
                    self.read_asm()
            elif self.text[self.at].isascii() and self.text[self.at].isspace():
                self.skip(1)
            elif self.text[self.at] == ";":
                self.skip(len(self.match(r"[^\n]*")))
            elif self.text.startswith("/*", self.at):
                place, end = self.place(), self.text.find("*/", self.at + 2)
                if end < 0:
                    raise Rejected("LEX-7", place, "the comment has no end")
                if "\n" in self.skip(end + 2 - self.at):
                    new_line = True
                    if inside_line:
                        return new_line
            else:
                break
        return new_line

    # True when the current part of the file is compiled.
    @property
    def active(self) -> bool:
        """All open .ifdef have to be true."""
        return all(c["active"] for c in self.conditions)

    # All tokens of the file.
    def read(self) -> list[Token]:
        """The last one is `end`."""
        new_line = True
        while True:
            new_line = self.skip_blanks(new_line)
            if self.at >= len(self.text):
                break
            if new_line and self.text[self.at] == "." and self.read_directive():
                new_line = True
                continue
            new_line = False
            if self.active:
                self.read_token()
            elif not self.skip(len(self.match(r'"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'|[A-Za-z0-9_]+'))):
                self.skip(1)
        if self.conditions:
            raise Rejected("DIR-6", self.conditions[-1]["place"], "the condition has no .endif")
        self.tokens.append(Token("end", "", self.last_place()))
        return self.tokens

    # Position of the last character of the file.
    def last_place(self) -> Place:
        """An error at the end of the file is reported there, also when it is the line end of the last line."""
        last = len(self.text) - 1
        if last < 0:
            return Place(self.file, 1, 1)
        line_start = self.text.rfind("\n", 0, last) + 1
        return Place(self.file, self.text.count("\n", 0, last) + 1, last - line_start + 1)

    # A directive at the beginning of a line; False when it is something else, for example a field.
    def read_directive(self) -> bool:
        """Conditions are followed in the parts that are not compiled, too."""
        name = self.match(r"\.[A-Za-z_]\w*")[1:].upper()
        place = self.place()
        if name == "ELSEIF" and self.conditions:
            raise Rejected("DIR-7", place, "there is no .elseif")
        if name not in PREPROCESSOR | TEXT_DIRECTIVES or name not in CONDITIONS and not self.active:
            return False
        if name in TEXT_DIRECTIVES and self.match(r"\.\w+\s*="):
            return False                                # { .include = 1 } for a union with this field
        self.skip(1 + len(name))
        ended = self.skip_blanks(False, True)
        if name in TEXT_DIRECTIVES:
            if self.match('"') != '"':
                raise Rejected("DIR-9" if name in ("ERROR", "WARNING", "INFO") else "MOD-4", self.place(), f".{name.lower()} needs a text in double quotes")
            text = bytes(self.read_text('"')).decode("latin-1")
            self.tokens.append(Token("directive", (name, text), place))
        else:
            symbol = "" if ended else self.match(r"\w+").upper()
            if bool(symbol) != (name not in ("ELSE", "ENDIF")):
                raise Rejected("DIR-4", self.place(), f".{name.lower()} {'needs a symbol' if not symbol else 'stands alone'}")
            self.skip(len(symbol))
            self.preprocess(name, symbol, place)
        if not ended and not self.skip_blanks(False, True) and self.at < len(self.text) and self.text[self.at] != "\n":
            raise Rejected("DIR-4", self.place(), "only a comment can stand behind a directive")
        return True

    # .define, .undef and the conditions.
    def preprocess(self, name: str, symbol: str, place: Place) -> None:
        """A condition inside of a part that is not compiled is not tested."""
        if name == "DEFINE":
            if symbol in self.symbols:
                raise Rejected("DIR-2", place, f"{symbol} is defined already")
            self.symbols.add(symbol)
        elif name == "UNDEF":
            self.symbols.discard(symbol)
        elif name in ("IFDEF", "IFNDEF"):
            self.conditions.append({"place": place, "active": (symbol in self.symbols) == (name == "IFDEF"), "else": False})
        elif not self.conditions:
            raise Rejected("DIR-6", place, f".{name.lower()} without .ifdef")
        elif name == "ENDIF":
            self.conditions.pop()
        else:
            last = self.conditions[-1]
            if last["else"]:
                raise Rejected("DIR-6", place, "a second .else")
            last["else"], last["active"] = True, not last["active"]

    # One token that is no directive.
    def read_token(self) -> None:
        """Appends it."""
        place, ch = self.place(), self.text[self.at]
        if self.raw_body and ch != "#":
            raise Rejected("ASM-6", place, "only modifiers and a comment can follow #asm in its line")
        word = self.match(r"[A-Za-z][A-Za-z0-9_]*")
        if word:
            self.skip(len(word))
            kind = "word" if word.upper() in WORDS else "name"
            self.tokens.append(Token(kind, word.upper(), place))
            if word.upper() == "ASM":
                self.read_asm()
        elif ch == "_":
            raise Rejected("PROG-10", place, "a name cannot begin with _")
        elif ch.isdigit() or ch == "$" or ch == "%" and not self.behind_operand() and self.match(r"%[01]"):
            self.read_number(place)
        elif ch == '"':
            self.tokens.append(Token("text", bytes(self.read_text('"')), place))
        elif ch == "'":
            codes = self.read_text("'")
            if len(codes) != 1:
                raise Rejected("CHAR-2", place, "a character literal has exactly one character")
            self.tokens.append(Token("number", codes[0], place))
        elif ch == "#":
            name = self.match(r"#\w*")[1:].upper()
            if name not in MODIFIERS:
                raise Rejected("MODIF-7", place, f"unknown modifier #{name}")
            self.skip(1 + len(name))
            self.tokens.append(Token("modifier", name, place))
            self.raw_body |= name == "ASM"
        else:
            sign = next((s for s in SIGNS if self.text.startswith(s, self.at)), "")
            if not sign:
                raise Rejected("PROG-9" if ord(ch) > 127 else "SYNTAX", place, f"unexpected character {ch!r}")
            self.skip(len(sign))
            self.tokens.append(Token("sign", sign, place))

    # True behind something that can be the left side of an operator.
    def behind_operand(self) -> bool:
        """There % is the remainder."""
        last = self.tokens[-1] if self.tokens else None
        return last is not None and (last.kind in ("name", "number") or last.kind == "sign" and last.value in ")]")

    # A number in any notation.
    def read_number(self, place: Place) -> None:
        """42, $2A, 0x2A, %101010, 0b101010"""
        for pattern, base, prefix in ((r"0[xX][0-9A-Fa-f]+", 16, 2), (r"0[bB][01]+", 2, 2), (r"\$[0-9A-Fa-f]+", 16, 1), (r"%[01]+", 2, 1), (r"[0-9]+", 10, 0)):
            digits = self.match(pattern)
            if digits:
                break
        else:
            raise Rejected("LEX-8", place, "a number needs digits")
        self.skip(len(digits))
        if self.match(r"\w"):
            raise Rejected("LEX-8", self.place(), "this character does not belong to the number")
        significant = digits[prefix:].lstrip("0")
        if len(significant) > {16: 8, 2: 32, 10: 10}[base] or int(significant or "0", base) > MAX_NUMBER:
            raise Rejected("LEX-10", place, f"the number {digits if len(digits) <= 40 else digits[:36] + '…'} has more than 32 bits")
        value = int(significant or "0", base)
        self.tokens.append(Token("number", value, place))

    # Characters between quotes.
    def read_text(self, quote: str) -> list[int]:
        """The current character is the first quote."""
        start = self.place()
        self.skip(1)
        codes: list[int] = []
        while True:
            place, ch = self.place(), self.text[self.at:self.at + 1]
            if ch in ("", "\n"):
                raise Rejected("CHAR-8", start, "the closing quote is missing")
            self.skip(1)
            if ch == quote:
                return codes
            if ch == "\\":
                codes.append(self.read_escape(place))
            elif ord(ch) > 127:
                raise Rejected("CHAR-9", place, "characters above 127 need an escape")
            else:
                codes.append(ord(ch))

    # The part of an escape behind the backslash.
    def read_escape(self, place: Place) -> int:
        """One byte."""
        for pattern, base, prefix, rule in ((r"x[0-9A-Fa-f]{1,2}", 16, 1, "CHAR-5"), (r"b[01]{1,8}", 2, 1, "CHAR-7"), (r"[0-7]{1,3}", 8, 0, "CHAR-6")):
            digits = self.match(pattern)
            if digits:
                self.skip(len(digits))
                value = int(digits[prefix:], base)
                if value > 255:
                    raise Rejected(rule, place, "an escape is one byte")
                return value
        ch = self.skip(1)
        if ch not in ESCAPES:
            raise Rejected({"x": "CHAR-5", "b": "CHAR-7"}.get(ch, "CHAR-4"), place, f"unknown escape \\{ch}")
        return ESCAPES[ch]

    # The lines of an assembler block; `end` stays.
    def read_asm(self) -> None:
        """The rest of the current line is the first one.  BLOCK-3, BLOCK-4: .ifdef, .ifndef, .else, .endif, .define and .undef belong to
        ZAP also here; a line of a part that is not compiled is left out, and the first `end` of a compiled part ends the block (it stays
        for the parser).  Everything else is not changed."""
        place, lines = self.place(), []
        while True:
            if self.at >= len(self.text):
                raise Rejected("BLOCK-5", place, "the asm block has no end")
            stop = self.text.find("\n", self.at)
            line = self.text[self.at:len(self.text) if stop < 0 else stop]
            code = line.partition(";")[0].strip()
            directive = re.fullmatch(r"\.(\w+)\b\s*(.*)", code)
            name = directive[1].upper() if directive else ""
            assembler = bool(self.conditions) and self.conditions[-1].get("asm", False)
            if name.startswith("IF") and name not in ("IFDEF", "IFNDEF"):     # a condition of the assembler: it stays, with its .else
                self.conditions.append({"place": self.place(), "active": self.active, "else": False, "asm": True})
                if self.active:
                    lines.append(line)
            elif name in ("ELSE", "ELSEIF", "ENDIF") and assembler:
                if name == "ENDIF":
                    self.conditions.pop()
                if self.active:
                    lines.append(line)
            elif name in PREPROCESSOR:
                at = self.place(self.at + line.index("."))
                words = directive[2].split() if directive else []
                if self.active or name in CONDITIONS:
                    if name == "DEFINE" and len(words) > 1:         # also a macro of the assembler: the line stays for it
                        lines.append(line)
                    self.preprocess(name, (words[0].upper() if words else ""), at)
            elif self.active and code.upper() == "END":
                self.skip(line.upper().index("END"))
                break
            elif self.active:
                lines.append(line)
            self.skip(len(line) + (stop >= 0))
        self.tokens.append(Token("asm", "\n".join(lines), place))
