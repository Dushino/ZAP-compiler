# The author of this software stands in solidarity with 🇺🇦 Ukraine.
# We believe in a world where international borders are respected and human rights are upheld.
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.
"""The tests of all formats, seen in the same way: compile a variant, judge the messages, run the program.

tests/cases (run_cases.py), the checks of the command line (check_cli.py), tests/programs (judged by the reference
interpreter) and a fixed choice of the programs of generated_tests/flow/asmfuzz.py (assembly that the optimiser of
regopt.py changes, judged by running it unchanged).  Everything runs inside of this process except the tools of cc65; the callers fork a process for every
compilation.
"""
import functools
import re
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "tests"))
import check_cli                                            # noqa: E402
import check_reference                                      # noqa: E402
import metrics                                              # noqa: E402
import run_cases                                            # noqa: E402
import zapref                                               # noqa: E402
sys.path.insert(0, str(ROOT / "generated_tests" / "flow"))
import asmfuzz  # noqa: E402  # pyright: ignore[reportMissingImports]  (generated_tests/flow is in sys.path)
from run_cases import Case, Result, VARIANTS                # noqa: E402


@dataclass
class Test:
    """One program of one of the two suites."""
    name: str                       # as in tests/metrics.lst
    variants: list[str]
    fails: bool                     # the compiler has to reject it
    case: Case | None = None
    cli: check_cli.Cli | None = None    # a check of the command line (tests/check_cli.py)
    program: Path | None = None     # a program of tests/programs, judged by the interpreter
    asm: int | None = None          # the seed of a program of asmfuzz.py, judged by running it without the optimiser


# All tests.
def all_tests(suite: str = "all") -> list[Test]:
    """suite: cases (with the programs and the checks of the command line), programs or all (the same as cases)"""
    tests = []
    if suite in ("cases", "all"):
        tests += [Test(case.title, case.variants, case.fails, case=case) for case in run_cases.select_cases([], run_cases.CASES)]
        tests += [Test(f"cli:{cli.name}", ["default"], cli.status != 0, cli=cli) for cli in check_cli.CHECKS]
    if suite in ("cases", "programs", "all"):
        tests += [Test(f"programs:{path.stem}", list(VARIANTS), False, program=path) for path in sorted(PROGRAMS.glob("*.zap"))]
    if suite in ("cases", "all"):
        tests += [Test(f"{metrics.ASM_PREFIX}{seed}", ["asm"], False, asm=seed) for seed in ASM_SEEDS]
    return tests


# The programs of asmfuzz.py in the suite: the optimiser (regopt.py, asm_flow.py, asm_model.py) is their compiler.
ASM_SEEDS = [*range(1, 2001), *asmfuzz.FIXED]


# Folder of the programs judged by the interpreter
PROGRAMS = ROOT / "tests" / "programs"


# What the interpreter says about a program of tests/programs.
@functools.cache
def interpreted(program: Path):
    """The machine at the end, on a memory with zeros (make_programs.py has kept only programs that it executes)."""
    return zapref.run(program.read_text(encoding="utf-8"), program.name, zeroed=True, steps=check_reference.PROGRAM_STEPS)


# Compile one variant with the compiler of this process.
def compile_test(test: Test, variant: str, compiler, folder: Path) -> tuple[list[str], Path | None]:
    """Problems and the generated code."""
    if test.case:
        return run_cases.compile_variant(test.case, variant, compiler, folder)
    if test.cli:
        return check_cli.check(test.cli, compiler, folder), None
    if test.asm is not None:
        gen = asmfuzz.Gen(test.asm)
        code_file = folder / "asm.s"
        code_file.write_text("\n".join(asmfuzz.optimise(gen, gen.program())) + "\n", encoding="utf-8")
        return [], code_file
    if test.program:
        code_file = folder / f"{variant}.s"
        code_file.unlink(missing_ok=True)
        status, output = run_cases.compile_case(compiler, [*VARIANTS[variant], str(test.program), "-o", str(code_file)])
        return ([f"compiler: {output.strip()[-300:]}"], None) if status else ([], code_file)
    raise AssertionError("a test without a program")


# Run the generated code of one variant.
def execute_test(test: Test, variant: str, code_file: Path, simulator, headers: Path) -> Result:
    """Size, cycles and the problems of the results."""
    if test.case:
        return run_cases.execute_variant(test.case, variant, code_file, simulator, headers)
    if test.program:
        return execute_program(test.program, variant, code_file, simulator, headers)
    if test.asm is not None:
        return execute_asm(test.asm, code_file)
    raise AssertionError("a test without a program")


# Run a program of asmfuzz.py optimised and unchanged: the variables, the accesses to the volatile one and the stack must be the same.
def execute_asm(seed: int, code_file: Path) -> Result:
    """Size: the instructions of the optimised program; cycles: the instructions it executes (tests/metrics-asmfuzz.lst), so that
    a lost optimisation is noticed here, too."""
    try:
        before = asmfuzz.run(asmfuzz.Gen(seed).program(), seed)
    except KeyError:                    # (as in asmfuzz.check(): an ASM block has changed Y in front of (_Q),Y)
        before = None
    if before is None:                  # a program that cannot run unchanged is skipped
        return Result([])
    code = code_file.read_text(encoding="utf-8").splitlines()
    try:
        after = asmfuzz.run(code, seed)
    except Exception as error:          # e.g. a pull from an empty stack: as asmfuzz.check() it is a failure  # noqa: BLE001
        return Result([f"the optimised program fails: {type(error).__name__} {error}"])
    if after is None:
        return Result(["the optimised program does not end"])
    differences = [f"{a:04X}: {v:02X} -> {after[0][a]:02X}" for a, v in before[0].items() if after[0][a] != v]
    return Result([f"the optimised program gives other values {differences[:4]}" + (" and another trace" if before[1] != after[1] else "")]
                  if before[:2] != after[:2] else [], len(asmfuzz.assemble(code)), after[2])


# Run a program of tests/programs and compare its variables with the interpreter.
def execute_program(program: Path, variant: str, code_file: Path, simulator, headers: Path) -> Result:
    """On a memory with zeros, as the generators of the programs expect."""
    failed = run_cases.link_program(code_file, variant, headers)
    if failed:
        return Result([failed])
    image = code_file.with_suffix(".com").read_bytes()
    addresses, sizes = run_cases.read_variables(code_file.with_suffix(".dbg"))
    case = run_cases.Case(program.stem, program, 1, files={program.name: []}, cycles=100 * run_cases.MAX_CYCLES)
    cpu, _before, problems = run_cases.simulate(case, simulator, "6502" if "6502" in variant else "65C02", image, program.stem, zeroed=True)
    result = Result(list(problems), len(image) - 6, cpu.cycles)
    if not problems:
        result.problems += check_reference.differences(interpreted(program), cpu.memory.ram, addresses, sizes)[0]
    return result


# Generated code without the lines that only contain a comment.
def bare_code(code_file: Path) -> str:
    """Two programs with the same text behave in the same way.  The folder of the program is left out of the paths (`.incbin`):
    every run has another one."""
    text = code_file.read_text(encoding="utf-8").replace(str(code_file.parent), "")
    return "\n".join(line for line in text.splitlines() if line and not line.startswith(";"))


# How many values a test compares.
def checked_values(test: Test) -> int:
    """Expected variables and code lines of a case, compared bytes of a program; 0 for a rejected program."""
    if test.case:
        return len(test.case.values) + len(test.case.code)
    if test.cli:
        return 1
    if test.program:
        return sum(len(cells) for cells in interpreted(test.program).results().values())
    if test.asm is not None:
        return len(asmfuzz.ADDR)
    return 0


# Messages that the tests expect.
def expected_messages(tests: list[Test]) -> list[str]:
    """Complete lines of the cases and of the checks of the command line (their regular expressions without the backslashes)."""
    messages: list[str] = []
    for test in tests:
        if test.case:
            messages += test.case.messages
        if test.cli:
            messages += [re.sub(r"\\(.)", r"\1", line) for line in test.cli.output.split("\\n")]
    return [re.sub(r"^.*?\d+:\d+: (?:error|warning|info): ", "", message).strip() for message in messages if message.strip()]
