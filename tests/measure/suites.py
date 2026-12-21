# The author of this software stands in solidarity with 🇺🇦 Ukraine.
# We believe in a world where international borders are respected and human rights are upheld.
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.
"""The tests of both formats, seen in the same way: compile a variant, judge the messages, run the program.

tests/cases (run_cases.py) and the older directories tests/pass and tests/fail (run_tests.py).  Everything runs inside of
this process except the tools of cc65; the callers fork a process for every compilation.
"""
import io
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "tests"))
import check_cli                                            # noqa: E402
import run_cases                                            # noqa: E402
import run_tests                                            # noqa: E402
from run_cases import Case, Result, VARIANTS                # noqa: E402

# Names of the variants in the files of the older tests
OLD_VARIANT = {"default": "default", "6502": "6502", "O1": "O1", "6502-O1": "6502_-O1"}


@dataclass
class Test:
    """One program of one of the two suites."""
    name: str                       # as in tests/metrics.lst
    variants: list[str]
    fails: bool                     # the compiler has to reject it
    case: Case | None = None
    source: Path | None = None      # of an older test, relative to ROOT
    cli: check_cli.Cli | None = None    # a check of the command line (tests/check_cli.py)

    @property
    def is_old(self) -> bool:
        """tests/pass or tests/fail"""
        return self.source is not None


# All tests.
def all_tests(suite: str = "all") -> list[Test]:
    """suite: cases, old or all"""
    tests = []
    if suite in ("cases", "all"):
        tests += [Test(case.title, case.variants, case.fails, case=case) for case in run_cases.select_cases([], run_cases.CASES)]
        tests += [Test(f"cli:{cli.name}", ["default"], cli.status != 0, cli=cli) for cli in check_cli.CHECKS]
    if suite in ("old", "all"):
        for source in sorted((ROOT / "tests").glob("pass/*/*.zap")) + sorted((ROOT / "tests").glob("fail/*/*.zap")):
            source = source.relative_to(ROOT)
            tests.append(Test(str(source.relative_to("tests").with_suffix("")), list(VARIANTS), source.parts[1] == "fail", source=source))
    return tests


# Compile one variant with the compiler of this process.
def compile_test(test: Test, variant: str, compiler, folder: Path) -> tuple[list[str], Path | None]:
    """Problems and the generated code."""
    if test.case:
        return run_cases.compile_variant(test.case, variant, compiler, folder)
    if test.cli:
        return check_cli.check(test.cli, compiler, folder), None
    assert test.source is not None
    code_file = folder / f"{variant}.s"
    code_file.unlink(missing_ok=True)
    status, output = run_cases.compile_case(compiler, [*VARIANTS[variant], *run_tests.extra_flags(ROOT / test.source), str(test.source), "-o", str(code_file)])
    if not test.fails:
        return ([f"compiler: {output.strip()[-300:]}"], None) if status else ([], code_file)
    expected = "\n".join(line for line in (ROOT / test.source).with_suffix(".err").read_text(encoding="utf-8").splitlines() if line)
    got = re.sub(r"^.*\.zap(?:lib)?:(?=[0-9])", "", output, flags=re.MULTILINE)
    if not status:
        return ["the program was accepted"], None
    return ([] if got.startswith(expected) else [f"message: {got.strip()[:200]}"]), None


# Run the generated code of one variant.
def execute_test(test: Test, variant: str, code_file: Path, simulator, headers: Path) -> Result:
    """Size, cycles and the problems of the results."""
    if test.case:
        return run_cases.execute_variant(test.case, variant, code_file, simulator, headers)
    assert test.source is not None
    source = ROOT / test.source
    place = str(source.parent)
    failed = run_cases.link_program(code_file, variant, headers, "-I", place, "--bin-include-dir", place)
    if failed:
        return Result([failed])
    config = json.loads(source.with_suffix(".json").read_text(encoding="utf-8"))
    program = code_file.with_suffix(".com").read_bytes()
    start, end = int.from_bytes(program[2:4], "little"), int.from_bytes(program[4:6], "little")
    memory = simulator.Memory()
    image = program[6:6 + end + 1 - start]              # (shorter than the range: variables are not in the file)
    memory.ram[start:start + len(image)] = image
    cpu = simulator.CPU(memory, "6502" if "6502" in variant else "65C02")
    cpu.reset(start)
    cpu.schedule_interrupts(*(value if isinstance(value, list) else [value] for value in (config.get("irq", []), config.get("nmi", []))))
    output = io.StringIO()
    with run_cases.contextlib.redirect_stdout(output):
        cpu.run(config["max_cycles"])
    result = Result([], len(program) - 6, cpu.cycles)
    if cpu.error:
        result.problems.append("simulator: " + " ".join(output.getvalue().split())[:200])
        return result
    dump = io.StringIO()
    for place in config["dump_memory"]:
        first, last = (int(number, 0) for number in place.split("-"))
        simulator.dump_memory(memory, first, last, file=dump)
    if dump.getvalue() != source.with_suffix(".ref").read_text(encoding="utf-8"):
        result.problems.append("the memory differs from the .ref file")
    elif source.with_suffix(".expect").is_file():
        result.problems += run_tests.check_expectations(source.with_suffix(".expect"), code_file.read_text(encoding="utf-8"), OLD_VARIANT[variant])
    return result


# Generated code without the lines that only contain a comment.
def bare_code(code_file: Path) -> str:
    """Two programs with the same text behave in the same way.  The folder of the program is left out of the paths (`.incbin`):
    every run has another one."""
    text = code_file.read_text(encoding="utf-8").replace(str(code_file.parent), "")
    return "\n".join(line for line in text.splitlines() if line and not line.startswith(";"))


# How many values a test compares.
def checked_values(test: Test) -> int:
    """Bytes of the memory dump, or expected variables of a case; 0 for a rejected program."""
    if test.case:
        return len(test.case.values) + len(test.case.code)
    if test.cli:
        return 1
    assert test.source is not None
    if test.fails:
        return 0
    ranges = json.loads((ROOT / test.source).with_suffix(".json").read_text(encoding="utf-8"))["dump_memory"]
    return sum(int(place.split("-")[1], 0) - int(place.split("-")[0], 0) + 1 for place in ranges)


# Messages that the tests expect.
def expected_messages(tests: list[Test]) -> list[str]:
    """Complete lines of cases, beginnings of the older tests."""
    messages: list[str] = []
    for test in tests:
        if test.case:
            messages += test.case.messages
        elif test.fails and test.source is not None:
            messages += (ROOT / test.source).with_suffix(".err").read_text(encoding="utf-8").splitlines()
    return [re.sub(r"^.*?\d+:\d+: (?:error|warning|info): ", "", message).strip() for message in messages if message.strip()]
