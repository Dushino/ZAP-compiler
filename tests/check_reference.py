#!/usr/bin/env python3
# The author of this software stands in solidarity with 🇺🇦 Ukraine.
# We believe in a world where international borders are respected and human rights are upheld.
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.
"""Compares the compiler with the reference interpreter (tests/zapref): two opinions about the same program.

    python3 tests/check_reference.py                    all cases of tests/cases and the programs of tests/programs
    python3 tests/check_reference.py cases              only these: cases, programs, or files
    python3 tests/check_reference.py --all FILE.zap     also prints why a program cannot be compared
    python3 tests/check_reference.py --random 200       random programs in all four variants (--seed N: the first number)
    python3 tests/check_reference.py --random 200 --profile loops    more weight on loops over arrays (also switch, flow)
    python3 tests/check_reference.py --random 9000 --profile constants    a constant expression in every kind of place
    python3 tests/check_reference.py --matrix const     the programs of a matrix of generated_tests/combo in all four variants
    python3 tests/check_reference.py programs --some 1  only some of the variables are compared: the compiler leaves out the others and what nobody reads

A program is compiled (65C02 without optimisation; random programs in all variants), executed by the simulator and by the interpreter; then the values of all
variables are compared, also the addresses in pointers.  A program that has to be rejected has to be rejected by both.
Every difference is a mistake in one of them; the language reference decides."""
import argparse
import collections
import contextlib
import json
import os
import random
import shlex
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any
from pathlib import Path

import metrics
import run_cases as runner
import zapref
from zapref.kinds import ArrayKind
from zapref.memory import AddressByte
from zapref.programs import LOCALS, PROFILES, STEPS, Generator, assemble, constant_program
from zapref.routine_programs import routines_program

TESTS = runner.ROOT / "tests"
OUTSIDE = ("<cli>:", "Zero page", "Math stack overflow",       # errors that no rule of the language describes: options, limits of the compiler
           "values wait for the right operand",                # (PROG-8: which values wait depends on how the compiler computes them)
           "cannot wait on the stack")                         # (EXPR-23: which values wait depends on what the compiler finds out about the calls)
GROUPS = ("cases",)                     # (and the programs of tests/programs, check_programs())
PROGRAM_STEPS = 200_000                 # statements of the interpreter for a program of a matrix or of tests/programs
ALL_GLOBALS = "--keep-globals"          # option of the compiler: every global and static variable has its last value at the end


@dataclass
class Program:
    """One program of any source."""
    title: str
    case: runner.Case
    path: Path
    in_place: bool = False          # compiled where it is, next to the files that it includes

    # The source file to compile.
    def source(self, folder: Path) -> Path:
        """The file itself, or the files of a case written into the folder."""
        if self.in_place:
            return self.path
        return write_files(self.case, folder)

    @property
    def symbols(self) -> list[str]:
        """Of the option -D."""
        flags = self.case.flags
        return ["65C02", *(flags[k + 1] for k, flag in enumerate(flags[:-1]) if flag == "-D")]

    @property
    def zeroed(self) -> bool:
        """The programs of tests/programs are written for a memory with zeros, the cases for a memory with random bytes."""
        return self.path.parent == TESTS / "programs"


# A program that is a file of its own.
def read_program(path: Path) -> Program:
    """With the options of a .flags file and the limit of cycles of a .json file next to it, when there are such files."""
    flags = path.with_suffix(".flags")
    case = runner.Case(path.stem, path, 1, files={path.name: path.read_text(encoding="utf-8", errors="surrogateescape").splitlines()})
    case.flags = shlex.split(flags.read_text(encoding="utf-8")) if flags.exists() else []
    config = path.with_suffix(".json")
    if config.exists():
        case.cycles = json.loads(config.read_text(encoding="utf-8")).get("max_cycles", case.cycles)
    return Program(str(path.relative_to(TESTS) if path.is_relative_to(TESTS) else path), case, path, True)


# Write the files of a case.
def write_files(case: runner.Case, folder: Path) -> Path:
    """The path of the first one, which is compiled."""
    for name, lines in case.files.items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(case.text(lines), encoding="utf-8", errors="surrogateescape")
    return folder / next(iter(case.files))


# The programs that the user wants.
def select(names: list[str]) -> list[Program]:
    """Groups or files."""
    found: list[Program] = []
    for name in names or GROUPS:
        if name == "programs":
            continue                                    # (check_programs())
        if name == "cases":
            found += [Program(case.title, case, case.path) for case in runner.select_cases([], runner.CASES)]
        else:
            found.append(read_program(Path(name).resolve()))
    return found


# Address of an object of the interpreter in the compiled program.
def real_address(cell: AddressByte, addresses: dict[str, int]) -> int | None:
    """None when it has no label, for example a string."""
    name = cell.address.block.name
    label = "_" + (name[len("the code of "):] if name.startswith("the code of ") else name.replace(".", "$"))
    return addresses[label] + cell.address.offset & 0xFFFF if label in addresses else None


# Compare the memory at the end.
def differences(machine, ram: bytearray, addresses: dict[str, int], sizes: dict[str, int], names: set[str] | None = None) -> tuple[list[str], int]:
    """Problems and the number of compared bytes.  names: only these variables, and the memory with fixed addresses."""
    problems, compared = [], 0
    places = []
    for name, cells in machine.results().items():
        if names is not None and name not in names:
            continue
        try:
            address, _size = runner.find_variable(name, addresses, sizes)
        except runner.CaseError:
            continue                                    # nothing uses it, or a constant without memory
        places.append((name, address, dict(enumerate(cells))))
    places.append(("the memory", 0, machine.fixed))
    for name, address, cells in places:
        wrong = []
        for k, cell in sorted(cells.items()):
            if isinstance(cell, AddressByte):
                target = real_address(cell, addresses)
                want = None if target is None else target >> 8 * cell.part & 0xFF
            else:
                want = cell
            if want is None:
                continue
            compared += 1
            if ram[address + k & 0xFFFF] != want:
                wrong.append((k, want, ram[address + k & 0xFFFF]))
        if wrong:
            k, want, got = wrong[0]
            problems.append(f"{name}: {len(wrong)} byte(s) differ, byte {k} is ${got:02X}, the interpreter says ${want:02X}")
    return problems, compared


# A compiled program that was executed.
@dataclass
class Observed:
    """The first error of the compiler, or what is left at the end."""
    errors: list[str]
    ram: bytearray = field(default_factory=bytearray)
    addresses: dict[str, int] = field(default_factory=dict)     # of the variables
    sizes: dict[str, int] = field(default_factory=dict)
    measured: metrics.Measured = (0, 0)


# Compile a program and execute it.
def observe(case: runner.Case, variant: str, folder: Path, headers: Path, zeroed: bool = False,
            source: Path | None = None, wanted: str = ALL_GLOBALS) -> Observed:
    """An error of the linker or the simulator is a CaseError.
    zeroed: the memory starts with zeros instead of random bytes; source: the file to compile, else the first file of the case;
    wanted: the option that says which variables keep their last values, see wanted_globals()."""
    compiler, simulator = runner.LOADED
    folder.mkdir(parents=True, exist_ok=True)
    source, code = source or write_files(case, folder), folder / f"{variant}.s"
    flags = [flag for flag in runner.case_flags(case, source.parent) if not flag.startswith(ALL_GLOBALS)]
    status, output = runner.compile_case(compiler, [*runner.VARIANTS[variant], *flags, wanted, str(source), "-o", str(code)])
    if status:
        errors = [line for line in runner.message_lines(output, folder) if ": error: " in line]
        return Observed(errors[:1] or [output.strip()[:200]])
    failed = runner.link_program(code, variant, headers)
    if failed:
        raise runner.CaseError(failed)
    addresses, sizes = runner.read_variables(code.with_suffix(".dbg"))
    image = code.with_suffix(".com").read_bytes()
    cpu, _before, problems = runner.simulate(case, simulator, "6502" if "6502" in variant else "65C02", image, case.title, zeroed)
    if problems:
        raise runner.CaseError(problems[0])
    return Observed([], cpu.memory.ram, addresses, sizes, (len(image) - 6, cpu.cycles))


# Compare one program.
def examine(program: Program, folder: Path, headers: Path, variant: str = "default") -> tuple[str, list[str], int]:
    """(answer, explanations, compared bytes); the answer is same, DIFFERENT, or why there is nothing to compare."""
    case = program.case
    folder.mkdir(parents=True, exist_ok=True)
    source = program.source(folder)
    text = case.text(next(iter(case.files.values())))
    folders = runner.include_folders(case, source.parent)
    if case.compile_only or "--module" in case.flags:
        return compare_check(program, text, source, folder, folders)
    machine, reason = None, None
    try:
        machine = zapref.run(text, str(source), program.symbols, program.zeroed, folders)
    except zapref.NotYet as answer:
        return "not yet", [str(answer)], 0
    except (zapref.Rejected, zapref.Undefined) as answer:
        reason = answer
    seen = observe(case, variant, folder, headers, program.zeroed, source)
    error = seen.errors[0] if seen.errors else ""
    if any(sign in error for sign in OUTSIDE):
        return "not the language", [error], 0
    if isinstance(reason, zapref.Rejected):
        if error:
            file, line = error.split(":")[:2]
            same = Path(file).name == Path(reason.place.file).name and line == str(reason.place.line)
            return ("same", [str(reason)], 0) if same else ("other line", [f"{reason} (the compiler: {error})"], 0)
        return "DIFFERENT", [f"accepted by the compiler, the interpreter: {reason}"], 0
    if machine is None:
        if "uninitialized variable" in error:
            return "not yet", ["uninitialized variables (DECL-11)"], 0
        if "by zero in constant expression" in error and str(reason).endswith("division by zero"):      # known only behind the width (CONST-13)
            return "same", [str(reason)], 0
        return ("DIFFERENT", [f"rejected by the compiler: {error}, the interpreter: {reason}"], 0) if error else ("undefined", [str(reason)], 0)
    if error:
        return "DIFFERENT", [f"rejected by the compiler: {error}"], 0
    problems, compared = differences(machine, seen.ram, seen.addresses, seen.sizes)
    return "DIFFERENT" if problems else "same" if compared else "nothing to compare", problems, compared


# Compare a program that is only compiled: a module alone, other segments.
def compare_check(program: Program, text: str, source: Path, folder: Path, folders: list[str]) -> tuple[str, list[str], int]:
    """Both accept it, or both reject it in the same line."""
    case = program.case
    try:
        zapref.check(text, str(source), program.symbols, folders, "--module" in case.flags)
        reason = None
    except zapref.NotYet as answer:
        return "not yet", [str(answer)], 0
    except zapref.Rejected as answer:
        reason = answer
    compiler, _simulator = runner.LOADED
    status, output = runner.compile_case(compiler, [*runner.case_flags(case, folder), str(source), "-o", str(folder / "default.s")])
    errors = [line for line in runner.message_lines(output, folder) if ": error: " in line]
    if any(sign in errors[0] for sign in OUTSIDE) if errors else False:
        return "not the language", errors[:1], 0
    if reason is None and not status:
        return "same", ["compiled by both"], 0
    if reason is not None and errors:
        file, line = errors[0].split(":")[:2]
        same = Path(file).name == Path(reason.place.file).name and line == str(reason.place.line)
        return ("same", [str(reason)], 0) if same else ("other line", [f"{reason} (the compiler: {errors[0]})"], 0)
    return "DIFFERENT", [f"the compiler: {errors[0] if errors else 'accepted'}, the interpreter: {reason or 'accepted'}"], 0


# Some variables of a program: only their last values are compared, so that the compiler leaves out the others and what nobody reads (PROG-11).
def choose_globals(machine, choice: str) -> set[str]:
    """All arrays, about a third of the others; another text in choice chooses other ones."""
    chosen = random.Random(choice)
    kinds = {machine.title(info): info.kind for info, block in machine.blocks.items() if block.exists and not info.is_const}
    return {name for name in sorted(kinds) if chosen.random() < 0.3 or isinstance(kinds[name], ArrayKind)}


# What is wrong with a defined program in one variant.
def faults(text: str, variant: str, folder: Path, headers: Path, steps: int = STEPS, zeroed: bool = False,
           recorded: metrics.Measured | None = None, choice: str = "") -> tuple[list[str], int]:
    """Nothing when the interpreter does not accept it, so that a program can be made shorter.  zeroed: the memory starts with zeros;
    recorded: size and cycles that it must not exceed; choice: only some of the variables are compared, see choose_globals()."""
    try:
        machine = zapref.run(text, zeroed=zeroed, steps=steps)
    except (zapref.NotYet, zapref.Rejected, zapref.Undefined):
        return [], 0
    case = runner.Case("random", Path("random.zap"), 1, files={"random.zap": text.splitlines()}, cycles=100 * runner.MAX_CYCLES)
    names = choose_globals(machine, choice) if choice else None
    try:
        seen = observe(case, variant, folder, headers, zeroed, wanted=ALL_GLOBALS + ("" if names is None else f"={','.join(sorted(names))}"))
    except runner.CaseError as problem:
        return [str(problem)], 0
    if seen.errors:
        return [f"rejected by the compiler: {seen.errors[0]}"], 0
    problems, compared = differences(machine, seen.ram, seen.addresses, seen.sizes, names)
    loss = metrics.worse(recorded, seen.measured, metrics.exact_cycles(runner.LOADED[1]), accept="make metrics ACCEPT=1")
    return problems + [loss] * bool(loss), compared


# Leave out lines as long as a difference remains.
def shorten(statements: list[str], program: Callable[[list[str]], str], variant: str, folder: Path, headers: Path, choice: str) -> list[str]:
    """Halves first, then single ones; program: makes the source of the lines; choice: see choose_globals()."""
    size = len(statements) // 2
    while size:
        at = 0
        while at < len(statements):
            rest = statements[:at] + statements[at + size:]
            if faults(program(rest), variant, folder, headers, choice=choice)[0]:
                statements = rest
            else:
                at += size
        size //= 2
    return statements


# One random program in all variants.
def examine_random(seed: int, folder: Path, headers: Path, profile: str = "all") -> tuple[list[str], int, int]:
    """(differences, compared bytes, wrong statements that were tried); profile: see zapref.programs.PROFILES."""
    if profile == "constants":
        return examine_constant(constant_program(seed), folder, headers)
    if profile == "routines":
        text, wrong, program = routines_program(seed), [], "\n".join
        lines = text.split("\n")
    else:
        (text, wrong), program = Generator(seed, profile).program(PROFILES[profile]), assemble
        lines = [line.strip() for line in text[text.index("proc main()"):].splitlines()[1 + len(LOCALS):-1]]
    found, total = [], 0
    for k, variant in enumerate(runner.VARIANTS):
        # two of the variants with all variables, the other two with some of them
        choice = f"{seed} {variant}" if (k >> 1 ^ k ^ seed) & 1 else ""
        problems, compared = faults(text, variant, folder, headers, choice=choice)
        total += compared
        if problems:
            rest = shorten(lines, program, variant, folder, headers, choice)
            problems = faults(program(rest), variant, folder, headers, choice=choice)[0]
            found.append("\n        ".join([f"[{variant}{', some variables' * bool(choice)}] {problems[0]}", *rest]))
            break
    for source, rule in wrong:
        case = runner.Case("wrong", Path("wrong.zap"), 1, files={"wrong.zap": source.splitlines()})
        try:
            accepted = not observe(case, "default", folder, headers).errors
        except runner.CaseError:
            accepted = True
        if accepted:
            found.append(f"accepted by the compiler: {source.splitlines()[-2].strip()}\n        the interpreter: {rule}")
    return found, total, len(wrong)


# A program with one constant expression.
def examine_constant(text: str, folder: Path, headers: Path) -> tuple[list[str], int, int]:
    """Both reject it in the same line, or it gives the same values in all variants."""
    case = runner.Case("constants", Path("constants.zap"), 1, files={"constants.zap": text.splitlines()})
    answer, problems, compared = examine(Program("constants", case, case.path), folder, headers)
    if answer in ("DIFFERENT", "other line"):
        return [f"{problems[0]}\n{text}"], compared, 0
    for variant in runner.VARIANTS if compared else ():
        problems, compared = faults(text, variant, folder, headers)
        if problems:
            return [f"[{variant}] {problems[0]}\n{text}"], compared, 0
    return [], compared, answer == "same" and not compared


# Compare random programs.
def check_random(count: int, seed: int, jobs: int, folder: Path, profile: str = "all") -> int:
    """Exit code"""
    total = tried = different = 0
    for index, result, problem in runner.run_jobs(examine_random, [(seed + k, folder / f"r{k}", folder, profile) for k in range(count)], jobs,
                                                  10 * runner.TIME_LIMIT):
        found, compared, wrong = result or ([problem], 0, 0)
        total, tried, different = total + compared, tried + wrong, different + bool(found)
        for text in found:
            print(f"seed {seed + index}: {text}", flush=True)
    print(f"{'❌' if different else '✅'} {count} random programs ({profile}), {total} bytes of variables compared, {tried} wrong statements tried, {different} programs with differences")
    return int(different > 0)


# The matrices of generated_tests/combo/combo.py: name → its options.
MATRICES: dict[str, tuple[str, ...]] = {
    "expressions": (), "const": ("--const",), "leaves": ("--leaves",), "truth": ("--truth",), "truth-1": ("--truth",), "truth-2": ("--truth",),
    "truth-leaves": ("--truth", "--leaves"), "parts": ("--parts",), "parts-leaves": ("--parts", "--leaves"), "parts-const": ("--parts", "--const"),
    "shift": ("--shift",), "shift-parts": ("--shift", "--parts"), "shift-truth": ("--shift", "--truth")}


# The programs of a matrix, made by combo.py as for its own model.
def matrix_programs(name: str) -> list[tuple[str, str, list[tuple[str, str]]]]:
    """(title, source, [(context, expression)] in the order of the results res[k]).  truth-1 and truth-2 are the truth contexts
    with the values of COMBO_VARS=1 and 2.  The values in the comparisons are those of the model: they only choose the branch."""
    import importlib
    sys.path.insert(0, str(runner.ROOT / "generated_tests" / "combo"))
    os.environ["COMBO_VARS"] = name[-1] if name in ("truth-1", "truth-2") else ""
    combo: Any = importlib.import_module("combo")
    options = MATRICES[name]
    if "--shift" in options:
        combo.VARS.update(combo.COUNTS)
    leaves, const, shift = "--leaves" in options, "--const" in options, "--shift" in options
    expressions = combo.leaf_exprs() if leaves else combo.const_exprs() if const else combo.shift_exprs() if shift else combo.exprs()
    contexts = (combo.TRUTH if "--truth" in options else combo.PART_CONTEXTS if "--parts" in options
                else combo.LEAF_CONTEXTS if leaves else combo.CONTEXTS)
    chunk = 40 if leaves else 45
    found = []
    for context in contexts:
        valid = [e for e in expressions if combo.valid(context, e)]
        for start in range(0, len(valid), chunk):
            entries = [(context, e) for e in valid[start:start + chunk]]
            source, _expected = combo.program(entries, f"{name} {context} {start // chunk}")
            found.append((f"{context} {start // chunk}", source, [(c, combo.text(e)) for c, e in entries]))
    return found


# One program of a matrix in all variants.
def examine_matrix(title: str, text: str, entries: list[tuple[str, str]], folder: Path, headers: Path,
                   recorded: dict[str, metrics.Measured] | None = None, choice: str = "") -> tuple[list[str], int]:
    """(differences, compared bytes); a difference in res names its expression, a program that is worse than recorded is one, too.  A program that the interpreter does not run is a
    difference, too: nothing would be compared.  The memory starts with zeros, as combo.py expects."""
    try:
        zapref.run(text, zeroed=True, steps=PROGRAM_STEPS)
    except (zapref.NotYet, zapref.Rejected, zapref.Undefined) as reason:
        return [f"{title}: the interpreter does not run it: {reason}"], 0
    found, total = [], 0
    for variant in runner.VARIANTS:
        problems, compared = faults(text, variant, folder, headers, steps=PROGRAM_STEPS, zeroed=True, recorded=(recorded or {}).get(variant),
                                    choice=choice)
        total += compared
        for problem in problems:
            where = problem.split(":")[0]
            byte = problem.split("byte ")[1].split(" ")[0] if where == "RES" and "byte " in problem else ""
            entry = f" ({entries[int(byte) // 4][0]}: {entries[int(byte) // 4][1]})" if byte.isdigit() and int(byte) // 4 < len(entries) else ""
            found.append(f"{title} [{variant}] {problem}{entry}")
    return found, total


# Compare the programs of a matrix.
def check_matrix(name: str, jobs: int, folder: Path) -> int:
    """Exit code"""
    programs = matrix_programs(name)
    total = different = 0
    arguments = [(title, text, entries, folder / f"m{k}", folder) for k, (title, text, entries) in enumerate(programs)]
    for _index, result, problem in runner.run_jobs(examine_matrix, arguments, jobs, 10 * runner.TIME_LIMIT):
        found, compared = result or ([problem], 0)
        total, different = total + compared, different + bool(found)
        for text in found:
            print(text, flush=True)
    results = sum(len(entries) for _title, _text, entries in programs)
    print(f"{'❌' if different else '✅'} matrix {name}: {len(programs)} programs with {results} results in 4 variants, {total} bytes of variables "
          f"compared, {different} programs with differences")
    return int(different > 0)


# The programs of tests/programs (a choice of the matrices and of loopfuzz.py) in all variants.
def check_programs(jobs: int, folder: Path, measure: bool, some: int) -> int:
    """Number of programs with differences.  measure: also those that are larger or slower than recorded in tests/metrics.lst;
    some: only some of the variables are compared (another number chooses others), 0: all."""
    recorded = metrics.load() if measure and not some else {}
    files = sorted((TESTS / "programs").glob("*.zap"))
    arguments = [(path.stem, path.read_text(encoding="utf-8"), [], folder / f"p{k}", folder, recorded.get(f"programs:{path.stem}"),
                  f"{some} {path.stem}" * bool(some))
                 for k, path in enumerate(files)]
    total = different = 0
    for _index, result, problem in runner.run_jobs(examine_matrix, arguments, jobs, 10 * runner.TIME_LIMIT):
        found, compared = result or ([problem], 0)
        total, different = total + compared, different + bool(found)
        for text in found:
            print(text, flush=True)
    print(f"{'❌' if different else '✅'} {len(files)} programs of tests/programs in 4 variants, {total} bytes of {'some ' * bool(some)}variables compared, "
          f"{different} with differences")
    return different


# Command line.
def main() -> int:
    parser = argparse.ArgumentParser(description="Compare the compiler with the reference interpreter.")
    parser.add_argument("program", nargs="*", help="cases, programs, or files (default: cases and programs)")
    parser.add_argument("--all", action="store_true", help="print every program with its answer")
    parser.add_argument("--random", type=int, metavar="COUNT", help="random programs instead of the tests")
    parser.add_argument("--seed", type=int, default=1, help="number of the first random program (default: 1)")
    parser.add_argument("--profile", choices=sorted(PROFILES), default="all",
                        help="parts of the language with more weight in random programs: loops, switch, flow, parts of values; constants: one constant "
                             "expression in one place (default: all)")
    parser.add_argument("--some", type=int, default=0, metavar="N", help="the programs of tests/programs: compare only some of the variables, so that the "
                        "compiler leaves out the others (another number: others)")
    parser.add_argument("--matrix", choices=sorted(MATRICES), help="the programs of a matrix of generated_tests/combo")
    parser.add_argument("--jobs", type=int, default=os.cpu_count() or 1)
    parser.add_argument("--compiler", type=Path, default=runner.ROOT, metavar="DIR", help="directory of another compiler.py")
    options = parser.parse_args()
    programs = [] if options.random or options.matrix else select(options.program)
    answers: dict[str, collections.Counter[str]] = {}
    reasons: collections.Counter[str] = collections.Counter()
    total = 0
    with contextlib.ExitStack() as stack:
        folder = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="zap_reference_")))
        runner.load(options.compiler.resolve())
        runner.make_headers(folder)
        if options.random:
            return check_random(options.random, options.seed, max(1, options.jobs), folder, options.profile)
        if options.matrix:
            return check_matrix(options.matrix, max(1, options.jobs), folder)
        jobs = [(program, folder / str(k), folder) for k, program in enumerate(programs)]
        for index, result, problem in runner.run_jobs(examine, jobs, max(1, options.jobs), runner.TIME_LIMIT):
            program = programs[index]
            answer, texts, compared = result or ("DIFFERENT", [problem], 0)
            group = program.title.split("/")[0] if "/" in program.title else "cases" if ":" in program.title else "files"
            answers.setdefault(f"{group}, {'rejected' if program.case.fails else 'executed'}", collections.Counter())[answer] += 1
            total += compared
            if answer == "not yet":
                reasons[texts[0]] += 1
            if options.all or answer == "DIFFERENT":
                print(f"{answer}: {program.title}", *texts, sep="\n    ", flush=True)
    for group, counts in sorted(answers.items()):
        print(f"{group:<20}", ", ".join(f"{count} {answer}" for answer, count in counts.most_common()))
    if reasons:
        print("not yet:", ", ".join(f"{count} × {reason}" for reason, count in reasons.most_common(8)))
    different = sum(counts["DIFFERENT"] for counts in answers.values())
    if programs or not options.program:
        print(f"{'❌' if different else '✅'} {len(programs)} programs, {total} bytes of variables compared, {different} different")
    if not options.program or "programs" in options.program:
        with tempfile.TemporaryDirectory(prefix="zap_reference_") as other:
            runner.make_headers(Path(other))
            different += check_programs(max(1, options.jobs), Path(other), options.compiler.resolve() == runner.ROOT, options.some)
    return int(different > 0)


if __name__ == "__main__":
    sys.exit(main())
