#!/usr/bin/env python3
"""Test suite of the ZAP compiler: compiles every test in four variants, several at the same time.

    python3 tests/run_tests.py                        all tests (the same as `make tests`)
    python3 tests/run_tests.py pass/35* fail          only these directories
    python3 tests/run_tests.py --jobs 4               at most 4 programs at the same time

Results are printed in the order of the directories; tests/tests_report.txt contains every command
with its output in the same order, no matter which test was finished first.
"""
import argparse
import concurrent.futures
import io
import os
import re
import shlex
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

import metrics

ROOT = Path(__file__).resolve().parent.parent
REPORT = Path("tests/tests_report.txt")
VARIANTS = ("", "-6502", "-O1", "-6502 -O1")
TIMEOUT = 300           # seconds for one program; nothing in the suite needs more than a few
SEPARATOR = "\n\n" + "-" * 63 + "\n"
ENVIRONMENT = {**os.environ, "PYTHONUTF8": "1"}        # the compiler prints UTF-8 on Windows, too


@dataclass(frozen=True)
class Tools:
    """Commands that the tests use (the variables of the Makefile)."""
    zc: list
    ca65: list
    ld65: list
    da65: list
    sim: list


@dataclass
class Outcome:
    """Result of one variant: what goes to the report, and the failed stage with its output."""
    report: str = ""
    error: str = ""
    detail: str = ""


@dataclass
class Test:
    """One .zap file with its variants."""
    source: Path
    must_fail: bool
    variants: list = field(default_factory=list)


# Name of a variant in the names of the generated files
def variant_name(flags):
    return "_" + (flags.replace(" ", "_").removeprefix("-") or "default")


# Text of a file of the test suite, the same on every system
def read_text(path):
    return path.read_text(encoding="utf-8")


# Extra compiler flags of a test: the first line of its .flags file
def extra_flags(source):
    path = source.with_suffix(".flags")
    lines = read_text(path).splitlines() if path.is_file() else []
    return shlex.split(lines[0]) if lines else []


# Run one program; returns its exit code and everything that it printed, with "\n" as end of line
def execute(command):
    try:
        done = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              stdin=subprocess.DEVNULL, timeout=TIMEOUT, env=ENVIRONMENT)
        return done.returncode, done.stdout.decode("utf-8", "replace").replace("\r\n", "\n")
    except subprocess.TimeoutExpired:
        return 1, f"{command[0]}: not finished after {TIMEOUT} seconds\n"
    except OSError as err:
        return 1, f"{command[0]}: {err}\n"


# An older simulator ignores "irq" and "nmi" in the .json; the program then waits until its cycles are used up
def old_simulator(tools, config):
    if not any(key in read_text(config) for key in ('"irq"', '"nmi"')) or "--irq" in execute([*tools.sim, "--help"])[1]:
        return ""
    return (f"The installed simulator ({' '.join(tools.sim)}) knows no interrupts (--irq, --nmi) and this test needs them: "
            "install its current version\n")


# Compile, assemble, link and simulate one variant of a pass test and compare the memory dump
def run_pass_variant(tools, source, flags):
    name = variant_name(flags)
    base = source.with_suffix("")
    cpu = "6502" if "-6502" in flags else "65c02"
    out = {ext: f"{base}{name}{ext}" for ext in (".s", ".o", "_exehdr.o", ".com", ".da65", ".txt")}
    assemble = [*tools.ca65, "-I", "lib", "-t", "none", "--cpu", cpu, "-g"]
    result = Outcome(f"{source}\n")

    # The disassembly is only for people who look at the code, its result is not checked
    def disassemble():
        command = [*tools.da65, "--cpu", cpu, "--multi-pass", "--info", "cfg/my_atari.info",
                   "--comments", "3", "--hexoffs", "--verbose", "--verbose", out[".com"]]
        Path(out[".da65"]).write_text(execute(command)[1], encoding="utf-8")

    text = ""
    steps = (
        ("ZAP_ERROR:", "ZAP compiler failed",
         [*tools.zc, *flags.split(), *extra_flags(source), str(source), "-o", out[".s"]]),
        ("CA65_ERROR:", "ca65 assembler failed", [*assemble, out[".s"], "-o", out[".o"]]),
        ("CA65_ERROR:exehdr-", "ca65 assembler failed on exehdr",
         [*assemble, "lib/atari/exehdr.s", "-o", out["_exehdr.o"]]),
        ("LD65_ERROR:", "ld65 linker failed",
         [*tools.ld65, "-C", "cfg/my_atari.cfg", out["_exehdr.o"], out[".o"], "-o", out[".com"]]),
        ("SIM_ERROR:", "Simulation failed",
         [*tools.sim, "--cpu", cpu, "--config", f"{base}.json", "--verbose",
          "--dump-file", out[".txt"], out[".com"]]),
    )
    for code, message, command in steps:
        if code == "SIM_ERROR:":
            disassemble()
        status, text = execute(command)
        result.report += quote(command) + "\n" + text
        if status != 0:
            if code == "SIM_ERROR:":
                text = old_simulator(tools, Path(f"{base}.json")) or text
            result.error, result.detail = f"[{code}{name}]", text
            result.report += message
            return result

    printed = text                          # size and cycles of the simulator
    ref, dump = Path(f"{base}.ref"), Path(out[".txt"])
    result.report += f'cmp "{ref}" "{dump}"\n'
    if not ref.is_file():
        result.error = "[NO_REF_FILE]"
        result.report += "Reference file not found"
    elif not dump.is_file() or read_text(ref) != read_text(dump):
        result.error = f"[OUTPUT_MISMATCH:{name}]"
        result.report += "Output does not match reference file"
    elif Path(f"{base}.expect").is_file():
        failed = check_expectations(Path(f"{base}.expect"), read_text(Path(out[".s"])), name.lstrip("_"))
        result.report += f'check "{base}.expect" "{out[".s"]}"\n' + "".join(f"{line}\n" for line in failed)
        if failed:
            result.error, result.detail = f"[ASM_EXPECTATION:{name}]", "\n".join(failed)
    if not result.error:
        worse = check_metrics(source, name, printed)
        if worse:
            result.error, result.detail = f"[WORSE_CODE:{name}]", worse
            result.report += worse
    return result


# Size and speed of one program against tests/metrics.lst; empty when nothing is worse
def check_metrics(source, name, printed):
    """`measure.py metrics --accept` records new values.  An older simulator counts fewer cycles, so it reports nothing wrong."""
    size, cycles = (re.search(pattern, printed) for pattern in (r"length: (\d+) bytes", r"Total cycles executed: (\d+)"))
    test = source.resolve().relative_to(ROOT / "tests").with_suffix("").as_posix()
    recorded = METRICS.get(test, {}).get(name.lstrip("_").replace("_-", "-"))
    return metrics.worse(recorded, (int(size.group(1)), int(cycles.group(1)))) if size and cycles else ""


METRICS = metrics.load()


# Expectations about the generated code (*.expect): the lines that are not fulfilled
def check_expectations(path, code, variant):
    """A line: [variants] ROUTINE =n regex (also >=n, <=n); ROUTINE * is the whole file.  The regex is searched
    in every line of the routine without its comment; '#' starts a comment line.  variant: default, 6502, O1 …"""
    failed = []
    for line in read_text(path).splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        only = re.match(r"\[([^\]]*)\]\s*", line)
        if only:
            line = line[only.end():]
            if variant not in [v.strip() for v in only.group(1).split(",")]:
                continue
        routine, count, pattern = line.split(None, 2)
        compare, number = re.findall(r"^(>=|<=|=)(\d+)$", count)[0]
        body = code
        if routine != "*":
            parts = code.split(f"\n_{routine}:", 1)
            body = parts[1].split("\n; -- ", 1)[0] if len(parts) == 2 else ""
        found = sum(1 for text in body.splitlines() if re.search(pattern, text.split(";", 1)[0].rstrip()))
        if not {"=": found == int(number), ">=": found >= int(number), "<=": found <= int(number)}[compare]:
            failed.append(f"{path.name}: {line}  — found {found}")
    return failed


# A command as it can be copied from the report into a shell: paths are quoted
def quote(command):
    return " ".join(f'"{word}"' if word.startswith("tests" + os.sep) else shlex.quote(word)
                    for word in command)


# Compile one variant of a fail test: it has to be rejected with the message of the .err file
def run_fail_variant(tools, source, flags):
    name = variant_name(flags)
    command = [*tools.zc, *flags.split(), *extra_flags(source), str(source),
               "-o", f"{source.with_suffix('')}{name}.s"]
    status, text = execute(command)
    result = Outcome(f"{source}\n{quote(command)}\n{text}")
    if status == 0:
        result.error = f"[UNEXPECTED_PASS:{name}]"
        result.report += "Compiled without an error"
        return result
    err_file = source.with_suffix(".err")
    if not err_file.is_file():
        result.error, result.detail = "[NO_ERR_FILE]", text
        return result
    expected = "\n".join(line for line in read_text(err_file).splitlines() if line)
    got = re.sub(r"^.*\.zap(?:lib)?:(?=[0-9])", "", text, flags=re.MULTILINE)
    if not got.startswith(expected):
        result.error = f"[MSG_MISMATCH:{name}]"
        result.detail = f"Expected: {expected}\nGot:      {got}"
        result.report += "Wrong error message"
    return result


# All tests below the given directories, in the order of their paths
def find_tests(directories):
    sources = set()
    for directory in directories:
        sources.update(directory.rglob("*.zap"))
    return [Test(source, source.is_relative_to("tests/fail")) for source in sorted(sources)]


# Directories given by the user: `pass/015-for-loop`, `tests/pass/015-for-loop`, `pass/35*`
def test_directories(name):
    pattern = str(Path(name).resolve().relative_to(ROOT)) if Path(name).exists() else name
    for base in (Path("."), Path("tests")):
        found = [path for path in base.glob(pattern) if path.is_dir() and path.is_relative_to("tests")]
        if found:
            return found
    sys.exit(f"Test directory not found: {name}")


# Text behind the name of a test; `failed` are the outcomes with an error
def verdict(test, failed):
    errors = "".join(" " + outcome.error for outcome in failed)
    if not test.must_fail:
        return (f"❌ FAIL ({len(failed)}/4 variants failed){errors}" if failed
                else "✅ PASS (all 4 variants)")
    accepted = sum("UNEXPECTED_PASS" in outcome.error for outcome in failed)
    if accepted:
        return f"❌ FAIL ({accepted}/4 variants passed){errors}"
    return (f"❌ FAIL (wrong error message){errors}" if failed
            else "✅ PASS (correctly rejected, error message verified)")


# Wait for the variants of one test, write the report and print the result; True = as expected
def finish_test(test, report):
    outcomes = [future.result() for future in test.variants]
    for outcome in outcomes:
        report.write(outcome.report + SEPARATOR)
    failed = [outcome for outcome in outcomes if outcome.error]
    print(f"{test.source.name + ': ':<50}{verdict(test, failed)}", flush=True)
    for detail in dict.fromkeys(outcome.detail.rstrip() for outcome in failed):
        if detail:
            print("    " + detail.replace("\n", "\n    "))
    return not failed


# Print a headline and the results of its tests; returns the number of good and bad tests
def run_group(title, tests, report):
    print(f"\n{title}\n{'-' * 42}")
    good = sum([finish_test(test, report) for test in tests])
    return good, len(tests) - good


# Command line: directories of tests and the programs to be used
def parse_arguments():
    parser = argparse.ArgumentParser(description="Run the test suite of the ZAP compiler.")
    parser.add_argument("directory", nargs="*", help="pass, fail or one of their directories")
    parser.add_argument("--jobs", type=int, default=os.cpu_count() or 1,
                        help="programs that run at the same time (default: number of CPUs)")
    for name, default in (("zc", [sys.executable, "compiler.py"]), ("ca65", ["ca65"]), ("ld65", ["ld65"]),
                          ("da65", ["da65"]), ("sim", ["6502_simulator"])):
        parser.add_argument(f"--{name}", type=shlex.split, default=default,
                            help=f"default: {' '.join(default)}")
    return parser.parse_args()


# Run the tests that the command line selects; returns the exit code
def main():
    args = parse_arguments()
    os.chdir(ROOT)
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")        # ✅ and ❌ on Windows
    tools = Tools(args.zc, args.ca65, args.ld65, args.da65, args.sim)
    tests = find_tests([path for name in args.directory or ("pass", "fail") for path in test_directories(name)])
    if not tests:
        sys.exit("No tests found")
    print("=" * 42 + "\nRunning ZAP Compiler Test Suite\n" + "=" * 42)
    with concurrent.futures.ThreadPoolExecutor(max(args.jobs, 1)) as pool, \
            open(REPORT, "w", encoding="utf-8") as report:
        for test in tests:
            run = run_fail_variant if test.must_fail else run_pass_variant
            test.variants = [pool.submit(run, tools, test.source, flags) for flags in VARIANTS]
        try:
            passed, errors = run_group("Testing files that SHOULD PASS...",
                                       [t for t in tests if not t.must_fail], report)
            rejected, more = run_group("Testing files that SHOULD FAIL...",
                                       [t for t in tests if t.must_fail], report)
        except KeyboardInterrupt:
            pool.shutdown(wait=False, cancel_futures=True)
            print("\nInterrupted")
            return 130
    errors += more
    print("\n" + "=" * 42 + "\nTest Results Summary\n" + "=" * 42)
    print(f"Should-pass tests: {passed} passed")
    print(f"Should-fail tests: {rejected} correctly rejected with the expected message")
    print(f"Errors: {errors}\n")
    print(f"❌ {errors} test(s) behaved incorrectly" if errors
          else " ✅ All tests behaved as expected!")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
