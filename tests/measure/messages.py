# The author of this software stands in solidarity with 🇺🇦 Ukraine.
# We believe in a world where international borders are respected and human rights are upheld.
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.
"""Which messages of the compiler are expected by a test.

The messages are read from the sources: the texts in calls that report something.  A part that is known only at run time
matches everything.
"""
import ast
import re
from dataclasses import dataclass
from pathlib import Path

# Functions and exceptions whose text argument the user can see
REPORTS = re.compile(r"(Semantic|Syntax|Tokenizer|Preprocessor|NotConstant|CfgParse|Compile)Error$|^_?(raise_)?(item_|stmt_|cli_|ret_type_)?error"
                     r"|^_cli_error_in_source$|^warn|^print$")


@dataclass
class Message:
    """One text in the sources; parts: the fixed pieces, None for a part that changes."""
    place: str
    parts: list[str | None]

    @property
    def text(self) -> str:
        """As it is printed in the list."""
        return "".join("…" if part is None else part for part in self.parts)

    # Does a test expect this message?
    def is_expected(self, expected: str) -> bool:
        """The whole expected message or its end behind ": " (a message inside of another one: "Error loading include 'x':
        File not found: x"); a test can contain only the beginning of a message."""
        endings = [expected] + [expected[found.end():] for found in re.finditer(": ", expected)]
        for count in range(len(self.parts), 0, -1):
            some = self.parts[:count]
            if count < len(self.parts) and sum(len(part or "") for part in some) < 12:
                return False
            if any(re.fullmatch("".join(".*" if part is None else re.escape(part) for part in some), ending) for ending in endings):
                return True
        return False


# Parts of a text in the sources, None when it is not a text.
def text_parts(node: ast.expr) -> list[str | None] | None:
    """Constants, f-strings and sums of them."""
    if isinstance(node, ast.Constant):
        return [node.value] if isinstance(node.value, str) else None
    if isinstance(node, ast.JoinedStr):
        return [value.value if isinstance(value, ast.Constant) else None for value in node.values]      # type: ignore[misc]
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = text_parts(node.left), text_parts(node.right)
        return None if left is None and right is None else (left or [None]) + (right or [None])
    return None


# All messages in the sources.
def source_messages(directory: Path) -> list[Message]:
    """One entry for every text; the same text in several places is listed once with its first place."""
    found: dict[str, Message] = {}
    for path in sorted(directory.glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8-sig"))):
            if not isinstance(node, ast.Call):
                continue
            name = getattr(node.func, "attr", getattr(node.func, "id", ""))
            if not REPORTS.search(name):
                continue
            for argument in node.args:
                parts = text_parts(argument)
                if not parts:
                    continue
                if name == "print":         # only complete messages: "<cli>:1:1: warning: …"
                    start = next((i for i, part in enumerate(parts) if part and re.search(r"(error|warning|info): ", part)), None)
                    if start is None:
                        continue
                    parts = [re.sub(r"^.*(error|warning|info): ", "", parts[start] or ""), *parts[start + 1:]]
                merged: list[str | None] = []
                for part in parts:
                    if part is None and merged and merged[-1] is None or part == "":
                        continue
                    if part is not None and merged and merged[-1] is not None:
                        merged[-1] += part
                    else:
                        merged.append(part)
                message = Message(f"{path.name}:{node.lineno}", merged)
                if len("".join(part or "" for part in merged).split()) >= 2:
                    found.setdefault(message.text, message)
    return list(found.values())


# Messages that no test can reach in a reasonable time, with the reason.
UNTESTABLE = {
    "Expression too long or nested too deeply: store a part of it in a variable":
        "a RecursionError of Python: expressions are limited by the parser (PROG-8), so only thousands of nested statements reach "
        "it, and they need minutes to compile",
}


# Messages that no test expects.
def untested(messages: list[Message], expected: list[str]) -> list[Message]:
    """In the order of the sources; without those of UNTESTABLE."""
    texts = set(expected)
    return [message for message in messages if message.text not in UNTESTABLE and not any(message.is_expected(text) for text in texts)]
