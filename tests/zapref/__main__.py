# The author of this software stands in solidarity with 🇺🇦 Ukraine.
# We believe in a world where international borders are respected and human rights are upheld.
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.
"""Run one program:  cd tests; python3 -m zapref FILE.zap [-D SYMBOL ...]"""
import sys
from pathlib import Path

from . import AddressByte, NotYet, Rejected, Undefined, run


# Print the variables of a program at its end.
def main() -> int:
    """1 when it has no defined result."""
    arguments = sys.argv[1:]
    symbols = [arguments[k + 1] for k, a in enumerate(arguments[:-1]) if a == "-D"]
    files = [a for k, a in enumerate(arguments) if a != "-D" and arguments[k - 1:k] != ["-D"]]
    if len(files) != 1:
        sys.exit(__doc__)
    try:
        machine = run(Path(files[0]).read_text(encoding="utf-8"), files[0], ["65C02", *symbols])
    except (Rejected, Undefined, NotYet) as answer:
        print(f"{type(answer).__name__}: {answer}")
        return 1
    for name, cells in machine.results().items():
        print(f"{name:<24}", " ".join("--" if c is None else f"@{c.address.block.name}" if isinstance(c, AddressByte) else f"{c:02X}" for c in cells))
    return 0


if __name__ == "__main__":
    sys.exit(main())
