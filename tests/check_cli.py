#!/usr/bin/env python3
# The author of this software stands in solidarity with 🇺🇦 Ukraine.
# We believe in a world where international borders are respected and human rights are upheld.
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.
"""Checks of the command line that a case cannot make (PROG-4, PROG-9): a case always gives a source file in UTF-8 and `-o`.

    python3 tests/check_cli.py

Every check writes its files into a folder of its own, calls the compiler with its arguments and compares the exit status, everything
that was printed (a regular expression, the folder left out) and the files that the compiler has to write.  The measuring tool
(tests/measure) counts them with the cases."""
import os
import re
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import run_cases as runner


@dataclass
class Cli:
    """One call of the compiler.  {NAME} (without spaces) in an argument or a file is the path of NAME in the folder of the check."""
    name: str
    args: list[str]
    status: int
    output: str                                         # regular expression for the whole output
    files: dict[str, bytes] = field(default_factory=dict)
    writes: list[str] = field(default_factory=list)    # files that the compiler has to write
    here: bool = False                                  # the folder of the check is the current one
    twice: bool = False                                 # a second call in the same process prints the same (nothing of the first is left)


PROGRAM = b"byte r = 5\nproc main()\n    r += 1\nend\n"
CHECKS = [
    Cli("version", ["--version"], 0, r"zapc \d+\.\d+\.\d+\n"),
    Cli("usage-without-a-source-file", [], 1, r"Usage: zapc .*\n"),
    Cli("code-on-the-screen", ["{p.zap}"], 0, r"(?s).*\n_MAIN:\n.*", {"p.zap": PROGRAM}),
    Cli("folder-for-the-code", ["{p.zap}", "-o", "{new/sub/p.s}"], 0, r"", {"p.zap": PROGRAM}, ["new/sub/p.s"]),
    Cli("source-that-is-not-utf-8", ["{p.zap}", "-o", "{p.s}"], 1, r"p\.zap:2:6: error: The source is not a UTF-8 text: byte \$E9\n",
        {"p.zap": b"byte a = 1\n; caf\xe9\nproc main()\nend\n"}),
    Cli("included-file-that-is-not-utf-8", ["{p.zap}", "-o", "{p.s}"], 1, r"part\.zap:1:3: error: The source is not a UTF-8 text: byte \$FF\n",
        {"p.zap": b'.include "part.zap"\nproc main()\nend\n', "part.zap": b"; \xff\n"}),
    Cli("byte-that-is-not-utf-8-behind-an-empty-line", ["{p.zap}", "-o", "{p.s}"], 1, r"p\.zap:2:1: error: The source is not a UTF-8 text: byte \$E9\n",
        {"p.zap": b"\n\xe9\n"}),
    Cli("byte-that-is-not-utf-8-at-the-beginning", ["{p.zap}", "-o", "{p.s}"], 1, r"p\.zap:1:1: error: The source is not a UTF-8 text: byte \$E9\n",
        {"p.zap": b"\xe9\n"}),
    Cli("wrong-option", ["--fast", "{p.zap}"], 1, r"<cli>:1:1: error: Unknown option '--fast'\nUsage: zapc .*\n", {"p.zap": PROGRAM}),
    Cli("configuration-that-does-not-exist", ["-cfg", "{nothing.cfg}", "{p.zap}"], 1, r"<cli>:1:1: error: Linker config file not found: nothing\.cfg\n",
        {"p.zap": PROGRAM}),
    Cli("configuration-that-is-a-folder", ["-cfg", "{cfg}", "{p.zap}"], 1,
        r"<cli>:1:1: error: Cannot read linker config file 'cfg': (Is a directory|Permission denied)\n", {"p.zap": PROGRAM, "cfg/x": b""}),
    Cli("configuration-that-is-not-utf-8", ["-cfg", "{z.cfg}", "{p.zap}", "-o", "{p.s}"], 0, r"",
        {"p.zap": PROGRAM, "z.cfg": b"# caf\xe9\nMEMORY {\n    ZP: start = $0082, size = $007E;\n}\nSEGMENTS {\n    ZEROPAGE: load = ZP, type = zp;\n}\n"}, ["p.s"]),
    Cli("configuration-without-a-zero-page", ["-cfg", "{z.cfg}", "{p.zap}"], 1, r"<cli>:1:1: error: Cannot resolve ZEROPAGE start address .*\n",
        {"p.zap": PROGRAM, "z.cfg": b"MEMORY {\n}\n"}),
    Cli("code-in-the-current-folder", ["{p.zap}", "-o", "p.s"], 0, r"", {"p.zap": PROGRAM}, ["p.s"], here=True),
    Cli("two-compilations-in-one-process", ["{p.zap}"], 0, r"(?s).*HIGH\(\) of a BYTE expression is always 0\n.*_MAIN:\n.*",
        {"p.zap": b'.include "counter.zap"\n.ifdef NOTHING\nbyte unused\n.endif\nbyte r = 5\nproc main()\n    asm\n        nop\n    end\n'
                  b'    tick()\n    r = count() + high(r)\nend\n',
         "counter.zap": b'.module "counter"\nbyte n = 0 #noexport\nproc tick()\n    n += 1\nend\nfunc byte count()\n    return n\nend\n'},
        twice=True),
    Cli("option-without-its-value", ["{p.zap}", "-o"], 1, r"<cli>:1:1: error: -o requires an output filename\nUsage: zapc .*\n", {"p.zap": PROGRAM}),
    Cli("output-in-front-of-the-source", ["-o", "{p.s}", "{p.zap}"], 0, r"", {"p.zap": PROGRAM}, ["p.s"]),
    Cli("include-with-an-absolute-path", ["{p.zap}", "-o", "{p.s}"], 0, r"", {"p.zap": b'.include "{part.zap}"\nproc main()\nend\n', "part.zap": b"byte x\n"},
        ["p.s"]),
]


# Run one check with a loaded compiler.
def check(cli: Cli, compiler, folder: Path) -> list[str]:
    """The problems, nothing when it is right."""
    folder.mkdir(parents=True, exist_ok=True)
    path = lambda text: re.sub(r"\{([^}\s]+)\}", lambda m: str(folder / m[1]), text)
    for name, data in cli.files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(path(data.decode("latin-1")).encode("latin-1"))
    args = [path(arg) for arg in cli.args]
    before = os.getcwd()
    try:
        if cli.here:
            os.chdir(folder)
        first = runner.compile_case(compiler, args)
        second = runner.compile_case(compiler, args) if cli.twice else first
    finally:
        os.chdir(before)
    status, output = first[0], first[1].replace(f"{folder}{os.sep}", "")
    problems = [] if status == cli.status else [f"exit status {status}, expected {cli.status}"]
    if second != first:
        problems.append("the second call in the same process printed something else")
    if not re.fullmatch(cli.output, output):
        problems.append(f"printed {output[:200]!r}")
    return problems + [f"{name} was not written" for name in cli.writes if not (folder / name).is_file()]


# All checks.
def main() -> int:
    """Exit status 1 when one of them fails."""
    compiler = runner.load_compiler(runner.ROOT)
    failed = 0
    with tempfile.TemporaryDirectory(prefix="zap_cli_") as folder:
        for cli in CHECKS:
            problems = check(cli, compiler, Path(folder) / cli.name)
            failed += bool(problems)
            for problem in problems:
                print(f"❌ {cli.name}: {problem}")
    print(f"{'❌' if failed else '✅'} {len(CHECKS)} checks of the command line, {failed} failed")
    return int(failed > 0)


if __name__ == "__main__":
    sys.exit(main())
