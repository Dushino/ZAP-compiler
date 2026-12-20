# The author of this software stands in solidarity with 🇺🇦 Ukraine.
# We believe in a world where international borders are respected and human rights are upheld.
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.
"""The numbered rules of the language (tests/RULES.md) and the cases that check them."""
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

FILE = Path(__file__).resolve().parent / "RULES.md"


@dataclass
class Rule:
    """One rule; needs: "+", "-" or "+-"."""
    number: str
    needs: str
    text: str
    title: str = ""                                         # heading in the documentation
    allowed: list[str] = field(default_factory=list)        # cases with a result
    forbidden: list[str] = field(default_factory=list)      # cases with an error or a warning

    @property
    def area(self) -> str:
        """FOR of FOR-6"""
        return self.number.partition("-")[0]

    @property
    def missing(self) -> str:
        """The signs without a case."""
        return ("+" if "+" in self.needs and not self.allowed else "") + ("-" if "-" in self.needs and not self.forbidden else "")


# All rules by their numbers.
def load(path: Path = FILE) -> dict[str, Rule]:
    """ValueError for a wrong line or a number that is used twice."""
    rules: dict[str, Rule] = {}
    title = ""
    for place, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        heading = re.match(r"### \[(.+)\]\(", line)
        if heading:
            title = heading[1]
        if not line.startswith("- **"):
            continue
        match = re.fullmatch(r"- \*\*([A-Z]+-\d+)\*\* \((\+-|\+|-)\) (.+)", line)
        if not match or match[1] in rules:
            raise ValueError(f"{path}:{place}: {'the number is used twice' if match else 'not a rule'}: {line[:60]}")
        rules[match[1]] = Rule(match[1], match[2], match[3], title)
    return rules


# Enter the cases into their rules; returns the numbers that do not exist.
def assign(rules: dict[str, Rule], cases: Iterable) -> list[str]:
    """A case with a message checks what a rule forbids, one with a result what it allows; a warning with a result does both."""
    unknown = []
    for case in cases:
        for number in case.rules:
            rule = rules.get(number)
            if rule is None:
                unknown.append(f"{case.title}: there is no rule {number}")
                continue
            if case.messages:
                rule.forbidden.append(case.title)
            if not case.fails:
                rule.allowed.append(case.title)
    return unknown


# The rules without a test and the numbers of every area.
def report(rules: dict[str, Rule], areas: list[str]) -> list[str]:
    """With areas: only these, with the names of the cases."""
    lines = []
    chosen = [rule for rule in rules.values() if not areas or rule.area in areas]
    for rule in chosen:
        if areas:
            lines.append(f"{rule.number:<11} ({rule.needs:<2}) {'ok       ' if not rule.missing else 'missing ' + rule.missing} {rule.text}")
            lines += [f"{'':<27}{sign} {name}" for sign, names in (("+", rule.allowed), ("-", rule.forbidden)) for name in names]
        elif rule.missing:
            lines.append(f"{rule.number:<11} missing {rule.missing:<3} {rule.text[:150]}{'…' if len(rule.text) > 150 else ''}")
    lines.append("")
    for area in dict.fromkeys(rule.area for rule in chosen):
        some = [rule for rule in chosen if rule.area == area]
        lines.append(f"{area:<8} {sum(1 for rule in some if not rule.missing):>3} of {len(some):>3} rules have their tests")
    lines.append(f"{'all':<8} {sum(1 for rule in chosen if not rule.missing):>3} of {len(chosen):>3}")
    return lines
