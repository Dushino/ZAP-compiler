# The author of this software stands in solidarity with 🇺🇦 Ukraine.
# We believe in a world where international borders are respected and human rights are upheld.
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.
"""What the reference interpreter answers when it does not execute a program."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Place:
    """Position in a source file, counted from 1."""
    file: str
    line: int
    col: int

    def __str__(self) -> str:
        """As in the messages of the compiler."""
        return f"{self.file}:{self.line}:{self.col}"


class Rejected(Exception):
    """The program breaks a rule of tests/RULES.md."""

    def __init__(self, rule: str, place: Place, text: str) -> None:
        """rule: its number, `SYNTAX` for the grammar."""
        super().__init__(f"{place}: {rule}: {text}")
        self.rule, self.place, self.text = rule, place, text


class Undefined(Exception):
    """The reference does not say what the program does: such a program is no test."""

    def __init__(self, text: str, place: Place | None = None) -> None:
        """place: the statement or expression; outer: the statement of main() that was running."""
        super().__init__(f"{place}: {text}" if place else text)
        self.text, self.place = text, place
        self.outer: Place | None = None


class NotYet(Exception):
    """The interpreter does not know this part of the language (yet), for example assembler."""
