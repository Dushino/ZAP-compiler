#!/usr/bin/env python3
# The author of this software stands in solidarity with 🇺🇦 Ukraine.
# We believe in a world where international borders are respected and human rights are upheld.
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.
"""Checks of tests/run_cases.py itself: everything that can go wrong in a case has to be reported.

    python3 tests/check_runner.py

Every entry is a case with a mistake and the text that the runner must print.  Some of them need a compiler with a
fault: a small module that takes its place.
"""
import subprocess
import sys
import tempfile
from pathlib import Path

import zapref

ROOT = Path(__file__).resolve().parent.parent
MAIN = "byte n = 0\nproc main()\n    n = 3\nend\n"
WARN = "byte i, h\nproc main()\n    h = high(i)\nend\n"
WARNING = ";; warning 3:9: HIGH() of a BYTE expression is always 0\n"

# Cases that fail: name → (text behind `;; case NAME`, what the runner has to say)
FAILING = {
    "wrong-value": (MAIN + ";; expect n = 4", "[all] n is 03, expected 4"),
    "wrong-element": ("byte a[3] = {1, 2, 3}\nproc main()\nend\n;; expect a = {1, 5, 3}", "a is 01 02 03, expected {1, 5, 3} (first difference at byte 1)"),
    "too-few-values": ("byte a[3] = {1, 2, 3}\nproc main()\nend\n;; expect a = {1, 2}", "a: 2 value(s) for a variable with 3 bytes"),
    "wrong-width": ("word w = 1\nproc main()\nend\n;; expect w = byte 1", "w: 1 expected bytes for a variable with 2 bytes"),
    "value-does-not-fit": (MAIN + ";; expect n = 259", "n: 259 does not fit in 1 byte(s)"),
    "unknown-variable": (MAIN + ";; expect m = 3", "--keep-globals: the program has no global or static variable 'M'"),
    "variable-that-went": (MAIN + ";; flags --keep-globals=n\n;; expect m = 3", "m: there is no variable 'm' in the program"),
    "size-not-known": ("byte f @$0600\nproc main()\n    f = 1\nend\n;; writes $0600\n;; expect f = 1", "f: the size of the variable is not known"),
    "no-initial-value": ("byte n, m\nproc main()\n    m = n\nend\n;; expect m = 0", "_N is read before it has a value (byte 0)"),
    "no-value-in-local-array": ("byte m\nproc main()\n    byte a[4]\n    a[0] = 1\n    m = a[0] + a[2]\nend\n;; expect m = 1", "_MAIN$A is read before it has a value (byte 2)"),
    "unexpected-error": ("proc main()\n    missing = 1\nend\n;; expect n = 1", "unexpected message: unexpected-error.zap:2:5: error: Undefined variable 'MISSING'"),
    "wrong-message": ("proc main()\n    missing = 1\nend\n;; error 2:5: Undefined variable 'OTHER'", "missing message: wrong-message.zap:2:5: error: Undefined variable 'OTHER'"),
    "incomplete-message": ("proc main()\n    missing = 1\nend\n;; error 2:5: Undefined variable", "missing message: incomplete-message.zap:2:5: error: Undefined variable"),
    "wrong-column": ("proc main()\n    missing = 1\nend\n;; error 2:6: Undefined variable 'MISSING'", "missing message: wrong-column.zap:2:6:"),
    "error-missing": (MAIN + ";; error 3:5: something", "the program was accepted"),
    "warning-missing": (MAIN + WARNING + ";; expect n = 3", "missing message: warning-missing.zap:3:9: warning: HIGH()"),
    "warning-not-expected": (WARN + ";; expect h = 0", "unexpected message: warning-not-expected.zap:3:9: warning: HIGH()"),
    "does-not-end": ("byte n\nproc main()\n    while 1\n        n += 1\n    end\nend\n;; cycles 5000\n;; expect n = 1", "simulator: ERROR: Maximum cycles (5000) reached"),
    "ends-too-early": (MAIN.replace("    n = 3\n", "    n = 3\n    asm\n        .byte 0\n    end\n") + ";; expect n = 3", "the program did not reach its end: BRK"),
    "stack": (MAIN.replace("    n = 3\n", "    n = 3\n    asm\n        pla\n        pla\n        ldx #$ff\n        pha\n        pha\n        pha\n        jmp GLOBAL_START + 7\n    end\n")
              + ";; only 6502-O1\n;; expect n = 3", "the stack pointer is $FC at the end, $FF at the start"),
    "write-outside": (MAIN.replace("n = 3", "poke($0700, n)\n    poke($0701, 255 - peek($0701))") + ";; writes $0700\n;; expect n = 0", "outside of its variables, the first one at $0701"),
    "assembler": (MAIN.replace("    n = 3\n", "    n = 3\n    asm\n        lda nowhere\n    end\n") + ";; expect n = 3", "nowhere"),
    "wrong-code": (MAIN + ";; code main =2 STA", "code main =2 STA: found "),
    "irq-not-accepted": (MAIN + ";; irq 100000\n;; expect n = 3", "simulator: ERROR: 1 IRQ not accepted"),
}

# Case files that cannot be read: text → message
INVALID = {
    ";; case a\nproc main()\nend\n": "1: case 'a' expects nothing",
    ";; case a\n;; expect n = 1\n;; error 1:1: x\n": "1: case 'a' expects an error and results",
    ";; case a\n;; expect n = 1\n;; case a\n;; expect n = 1\n": "3: there are two cases 'a'",
    "byte n\n;; case a\n": "1: only comments can stand in front of the first case",
    ";; case a\n;; expct n = 1\n": "2: unknown option ';; expct'",
    ";; case a\n;; expect n\n": "2: variable = value expected",
    ";; case a\n;; expect n = {1, 2\n": "2: unbalanced brackets",
    ";; case a\n;; error FOR step cannot be 0\n": "2: line:column: message expected",
    ";; case a\n;; only O2\n": "2: the variants are",
    ";; case\n": "1: ';; case NAME",
}

# A compiler with a fault: (body of its main(), what the runner has to say)
COMPILERS = {
    "exception": ("raise KeyError('x')", "Python exception: Traceback"),
    "printed exception": ("print(sys.argv[-3] + ':1:1: error: ValueError: x', file=sys.stderr); sys.exit(1)", "Python exception in the compiler: fault.zap:1:1: error: ValueError: x"),
    "endless loop": ("while True: pass", "not finished after 1 seconds"),
    "crash": ("os._exit(7)", "the process ended with 7 and without a result"),
    "no output": ("sys.exit(3)", "the compiler ended with 3"),
    "code in spite of an error": ("open(sys.argv[-1], 'w').close(); print(sys.argv[-3] + ':3:5: error: x'); sys.exit(1)", "the compiler wrote code in spite of the error"),
}


# Run the cases of one text.
def run(folder: Path, text: str, *options: str) -> tuple[int, str]:
    """Exit code and output of the runner."""
    cases = folder / "cases"
    cases.mkdir(exist_ok=True)
    (cases / "check.zap").write_text(text, encoding="utf-8")
    done = subprocess.run([sys.executable, str(ROOT / "tests" / "run_cases.py"), "--cases", str(cases), *options], capture_output=True, text=True, encoding="utf-8")
    return done.returncode, done.stdout + done.stderr


# Output that belongs to one case.
def part(output: str, name: str) -> str:
    """From its headline to the next one."""
    return output.partition(f"❌ check:{name} ")[2].partition("\n❌ ")[0]


# Size and speed: recorded with --accept, worse values are errors.
def check_metrics(folder: Path, *options: str) -> list[str]:
    """What the runner missed."""
    missed = []
    source = f";; case good\n{MAIN};; expect n = 3\n"
    record = folder / "cases" / "metrics.lst"
    for step, change, arguments, code, want in (
            ("not recorded", None, (), 0, "1 cases are not recorded yet"),
            ("recorded", None, ("--accept",), 0, "0 failed"),
            ("the same", None, (), 0, "0 failed"),
            ("larger", (1, 0), (), 1, "worse than recorded: size "),
            ("slower", (0, 1), (), 1, " cycles (--accept"),
            ("accepted", None, ("--accept",), 0, "0 failed"),
            ("smaller", (-1, 0), (), 0, "1 are better than recorded")):
        if change:              # as if the program had been better or worse before
            lines = record.read_text(encoding="utf-8").splitlines()
            values = [value.split("/") for value in lines[-1].split()[1:]]
            lines[-1] = "check:good " + " ".join(f"{int(size) - change[0]}/{int(cycles) - change[1]}" for size, cycles in values)
            record.write_text("\n".join(lines) + "\n", encoding="utf-8")
        got, output = run(folder, source, *options, *arguments)
        if got != code or want not in output:
            missed.append(f"metrics, {step}: {want!r} is missing in: {output}")
        if change == (1, 0):            # back to the values of this program
            run(folder, source, *options, "--accept")
    return missed


# The interpreter: measure.py keeps the results of a program and runs others before it compares them.
def check_interpreter() -> list[str]:
    """What two programs mix up at the same fixed address."""
    first, second = (zapref.run(f"byte v @40000\nproc main()\n    v = {n}\n    poke(40001, {n})\nend\n", "check.zap", zeroed=True) for n in (1, 2))
    return [f"interpreter: program {n} has the memory of another one" for n, machine in ((1, first), (2, second))
            if machine.results()["V"] != [n] or machine.fixed != {40000: n, 40001: n}]


# All checks; the exit code is 1 when the runner missed something.
def main() -> int:
    missed = []
    options = sys.argv[1:]
    with tempfile.TemporaryDirectory(prefix="zap_runner_") as name:
        folder = Path(name)
        good = f";; case good\n{MAIN};; expect n = 3\n;; case good-warning\n{WARN}{WARNING};; expect h = 0\n"
        code, output = run(folder, good, *options)
        if code or "2 cases (8 variants)" not in output:
            missed.append(f"good cases: {output}")
        text = good + "".join(f";; case {case}\n{source}\n" for case, (source, _) in FAILING.items())
        code, output = run(folder, text, *options)
        missed += [f"{case}: {want!r} is missing in: {part(output, case) or 'nothing'}" for case, (_, want) in FAILING.items() if want not in part(output, case)]
        if code != 1 or f", {len(FAILING)} failed" not in output or "check:good" in output:
            missed.append(f"summary of the failing cases: {output.splitlines()[-1:]}")
        for source, want in INVALID.items():
            code, output = run(folder, source, *options)
            if code != 1 or f"check.zap:{want}" not in output:
                missed.append(f"{source!r}: {want!r} is missing in: {output}")
        for fault, (body, want) in COMPILERS.items():
            place = folder / fault.replace(" ", "_")
            place.mkdir(exist_ok=True)
            (place / "compiler.py").write_text(f"import os, sys\ndef main():\n    {body}\n", encoding="utf-8")
            expectation = ";; error 3:5: x\n" if "error" in fault else ";; expect n = 3\n"
            code, output = run(folder, f";; case fault\n{MAIN}{expectation}", "--compiler", str(place), "--variant", "default", "--time-limit", "1")
            if code != 1 or want not in output:
                missed.append(f"{fault}: {want!r} is missing in: {output}")
        missed += check_metrics(folder, *options) + check_interpreter()
    for line in missed:
        print("MISSED", line)
    print(f"{len(FAILING) + len(INVALID) + len(COMPILERS) + 3} mistakes, {len(missed)} not reported")
    return int(bool(missed))


if __name__ == "__main__":
    sys.exit(main())
