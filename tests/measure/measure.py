#!/usr/bin/env python3
# The author of this software stands in solidarity with 🇺🇦 Ukraine.
# We believe in a world where international borders are respected and human rights are upheld.
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.
"""What the tests of the compiler are worth, in numbers.

    python3 tests/measure/measure.py                        the table of TEST_PLAN.md, chapter 1 (about 1 minute)
    python3 tests/measure/measure.py coverage [FILE ...]    lines and branches that no test runs
    python3 tests/measure/measure.py messages               messages of the compiler that no test expects
    python3 tests/measure/measure.py metrics [--accept]     size and speed of all programs against tests/metrics.lst
    python3 tests/measure/measure.py faults --count 300     planted faults: which ones does no test notice?
    python3 tests/measure/measure.py faults --count 0 FILE  all faults of a file; --match TEXT chooses some of them

--suite cases | programs | all selects tests/cases with tests/programs, only the programs, or all (the same as cases).
Needs Linux or macOS and Python 3.14.
The results stay in tests/measure/out/.
"""
import argparse
import collections
import contextlib
import hashlib
import json
import math
import os
import pickle
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import branches
import faults
import messages
import suites
from suites import ROOT, Test, VARIANTS

import metrics
import rules
import run_cases

OUT = Path(__file__).resolve().parent / "out"
LIMIT = 300                     # seconds for one variant of a test


# ---------------------------------------------------------------------------
# The reference: every test once with the unchanged compiler
# ---------------------------------------------------------------------------

# Identifier of the sources and tests that a result belongs to.
def version_of(directory: Path) -> str:
    """Generated files do not count."""
    digest = hashlib.sha256()
    generated = {".s", ".o", ".com", ".txt", ".da65", ".pyc", ".lst"}
    places = [*directory.glob("*.py"), *(ROOT / "lib").rglob("*"), *(ROOT / "cfg").glob("*"), *(ROOT / "tests").glob("*.py"),
              *(ROOT / "tests" / "measure").glob("*.py"),     # (the reference depends on how the tool runs the tests, too)
              *(path for name in ("cases", "programs") for path in (ROOT / "tests" / name).rglob("*"))]
    for path in sorted(places):
        if path.is_file() and path.suffix not in generated:
            digest.update(str(path.name).encode() + path.read_bytes())
    return digest.hexdigest()[:16]


# Compile and run one variant; the recorder was started before the compiler was loaded.
def reference_job(test: Test, variant: str, recorder: branches.Recorder, folder: Path, headers: Path) -> dict:
    """Everything that is known about this variant."""
    folder.mkdir(parents=True, exist_ok=True)
    compiler, simulator = run_cases.LOADED
    recorder.restart()
    started = time.time()
    problems, code_file = suites.compile_test(test, variant, compiler, folder)
    seconds = time.time() - started
    recorder.stop()
    answer = {"problems": problems, "seconds": seconds, "lines": recorder.lines, "branches": recorder.branches, "code": None, "size": 0, "cycles": 0, "run": 0.0}
    if code_file:
        result = suites.execute_test(test, variant, code_file, simulator, headers)
        answer |= {"problems": problems + result.problems, "code": suites.bare_code(code_file), "size": result.size, "cycles": result.cycles, "run": time.time() - started - seconds}
    shutil.rmtree(folder, ignore_errors=True)
    return answer


# Run all tests, or take the result of the last run when nothing has changed.
def make_reference(tests: list[Test], directory: Path, folder: Path, jobs: int) -> dict:
    """{"tests": name → variant → …, "items": [(name, variant)], "lines": file → line → users, "branches": branch → users}

    users is a number with one bit for every item; LOADING is the bit of places that run when the compiler is loaded."""
    version, store = version_of(directory), OUT / "reference.pickle"
    if store.is_file():
        stored = pickle.loads(store.read_bytes())
        if stored["version"] == version and {test.name for test in tests} <= stored["tests"].keys():
            return stored
    recorder = branches.Recorder(directory)
    recorder.start()
    run_cases.LOADED = run_cases.load_compiler(directory), run_cases.load_simulator()
    items = [(test.name, variant) for test in tests for variant in test.variants]
    result: dict = {"version": version, "tests": {test.name: {} for test in tests}, "items": items, "lines": {}, "branches": {}}
    size = len(items) // 8 + 1                                  # one bit for every item and the one of LOADING
    line_users: dict = collections.defaultdict(lambda: bytearray(size))
    branch_users: dict = collections.defaultdict(lambda: bytearray(size))

    def note(place: int, lines: set, jumps: set) -> None:
        """Sets the bit with this number."""
        byte, bit = place >> 3, 1 << (place & 7)
        for line in lines:
            line_users[line][byte] |= bit
        for jump in jumps:
            branch_users[jump][byte] |= bit

    note(0, recorder.lines, recorder.branches)                  # (faults.LOADING)
    work = [(test, variant, recorder, folder / "reference" / str(i) / variant, folder) for i, test in enumerate(tests) for variant in test.variants]
    for count, (index, answer, problem) in enumerate(run_cases.run_jobs(reference_job, work, jobs, LIMIT), 1):
        test, variant = work[index][:2]
        answer = answer or {"problems": [problem], "seconds": 0.0, "lines": set(), "branches": set(), "code": None, "size": 0, "cycles": 0, "run": 0.0}
        note(1 + index, answer.pop("lines"), answer.pop("branches"))
        result["tests"][test.name][variant] = answer
        progress("tests", count, len(work))
    recorder.stop()
    for (file, line), users in line_users.items():
        result["lines"].setdefault(file, {})[line] = int.from_bytes(users, "little")
    result["branches"] = {jump: int.from_bytes(users, "little") for jump, users in branch_users.items()}
    store.write_bytes(pickle.dumps(result))
    return result


# Only on a terminal: one line that changes.
def progress(what: str, count: int, total: int) -> None:
    """Every 25th step."""
    if sys.stderr.isatty() and (count % 25 == 0 or count == total):
        print(f"\r{what}: {count} of {total}", end="\n" if count == total else "", file=sys.stderr, flush=True)


# ---------------------------------------------------------------------------
# Evaluation
# ---------------------------------------------------------------------------

# Executable lines of a file.
def executable_lines(path: Path) -> set[int]:
    """Those with an instruction."""
    return {line for code in branches.code_objects(compile(path.read_text(encoding="utf-8-sig"), str(path), "exec")) for _, _, line in code.co_lines() if line}


# The bits of some tests.
def users_of(reference: dict, names: set[str]) -> int:
    """Without the loading of the compiler."""
    return sum(faults.LOADING << 1 + index for index, (name, _) in enumerate(reference["items"]) if name in names)


# Coverage of every file.
def coverage(reference: dict, names: set[str], directory: Path) -> dict[str, tuple[int, int, int, int, list]]:
    """file → (lines run, lines, branches run, branches, [(line, target line)] of the missing branches)"""
    result = {}
    some = users_of(reference, names) | faults.LOADING
    for path in sorted(directory.glob("*.py")):
        lines = executable_lines(path)
        seen = {line for line, users in reference["lines"].get(path.name, {}).items() if users & some}
        jumps = branches.all_branches(path)
        reached = {jump for jump in jumps if reference["branches"].get(jump, 0) & some}
        result[path.name] = len(lines & seen), len(lines), len(reached), len(jumps), sorted(jumps[jump] for jump in jumps.keys() - reached)
    return result


# How many tests are needed for a part of the branches, and how many have none of their own.
def overlap(reference: dict, names: set[str], count: int = 100) -> tuple[float, int]:
    """Share of the branches that the best `count` tests reach together; number of tests without a branch of their own."""
    by_test: dict[str, set] = {name: set() for name in names}
    own, total = set(), 0
    bits = {name: users_of(reference, {name}) for name in names}
    for jump, users in reference["branches"].items():
        if users & faults.LOADING:
            continue
        mine = [name for name, bit in bits.items() if users & bit]
        total += bool(mine)
        if len(mine) == 1:
            own.add(mine[0])
        for name in mine:
            by_test[name].add(jump)
    covered: set = set()
    rest = dict(by_test)
    for _ in range(min(count, len(rest))):
        best = max(sorted(rest), key=lambda name: len(rest[name] - covered))
        covered |= rest.pop(best)
    return len(covered) / max(1, total), len(names - own)


# Share in percent.
def percent(part: float, whole: float) -> str:
    """`91 %`, rounded down: 100 % only when nothing is missing"""
    return f"{math.floor(100 * part / whole)} %" if whole else "—"


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

# The tests that failed with the unchanged compiler.
def failures(reference: dict, tests: list[Test]) -> list[str]:
    """Without them nothing can be measured."""
    return [f"{test.name} [{variant}]: {answer['problems'][0].splitlines()[0]}" for test in tests for variant, answer in reference["tests"][test.name].items() if answer["problems"]]


# Lines and branches of every file; for the named files the places of the missing branches.
def show_coverage(reference: dict, tests: list[Test], directory: Path, files: list[str]) -> None:
    """A target line 0 is the end of the function."""
    found = coverage(reference, {test.name for test in tests}, directory)
    if not files:
        for file, (lines, all_lines, jumps, all_jumps, _) in found.items():
            print(f"{file:<24} lines {lines:>5} of {all_lines:>5} {percent(lines, all_lines):>6}   branches {jumps:>5} of {all_jumps:>5} {percent(jumps, all_jumps):>6}")
    for name in files:
        path = directory / (name if name.endswith(".py") else f"{name}.py")
        source = path.read_text(encoding="utf-8-sig").splitlines()
        for line, target in found[path.name][4]:
            print(f"{path.name}:{line}: {source[line - 1].strip()[:110] if line else ''}  → {target if target != line else 'the same line'}")


# Size and speed of all programs.
def show_metrics(reference: dict, tests: list[Test], accept: bool) -> int:
    """1 when something is worse than recorded."""
    recorded = metrics.load()
    measured = {test.name: {variant: (answer["size"], answer["cycles"]) for variant, answer in reference["tests"][test.name].items() if answer["size"] and not answer["problems"]} for test in tests}
    measured = {name: values for name, values in measured.items() if values}
    print(*metrics.totals(recorded, measured), sep="\n")
    bad = [(name, variant, text) for name, values in sorted(measured.items()) for variant, value in values.items()
           if (text := metrics.worse(recorded.get(name, {}).get(variant), value))]
    if accept:
        known = {test.name for test in suites.all_tests()}
        metrics.save({name: values for name, values in recorded.items() if name in known} | measured)
        print(f"{len(measured)} programs recorded in {metrics.FILE.relative_to(ROOT)}")
        return 0
    for name, variant, text in bad:
        print(f"❌ {name} [{variant}] {text}")
    print(f"{len(measured)} programs, {len({name for name, _, _ in bad})} are worse than recorded, {sum(1 for name in measured if name not in recorded)} are not recorded")
    return int(bool(bad))


# Plant faults and list those that nobody noticed.
def show_faults(reference: dict, tests: list[Test], directory: Path, folder: Path, options) -> int:
    """1 when a fault was not noticed and is not listed as harmless, or an entry of harmless.lst has no fault."""
    possible = [entry for entry in faults.collect(directory, options.file) if not options.match or any(text in entry[0].key for text in options.match)]
    codes = {file: faults.function_codes(directory, file) for file in {fault.file for fault, _ in possible}}
    harmless = faults.known_harmless()
    files = {fault.file for fault, _ in possible}
    outdated = set() if options.match else {key for key in harmless if not options.file or key.split(" | ")[0] in files} - {fault.key for fault, _ in possible}
    for key in sorted(outdated):
        print(f"{'no such fault':<16} {faults.HARMLESS.name}: {key}")
    earlier: list[dict] = []            # harmless ones whose function is the same
    before: dict[str, str] = {}         # what noticed the others: tried first
    if options.again:
        stored = json.loads(options.again.read_text(encoding="utf-8"))["results"]
        before = {entry["key"]: entry["by"] for entry in stored if entry["state"] == "noticed"}
        known = {(entry["key"], entry["code"]): entry for entry in stored if entry["state"] != "noticed" and entry["key"] in harmless}
        places = [(fault.key, codes[fault.file].get(fault.function, "")) for fault, _ in possible]
        earlier = [known[place] for place in places if place in known]
        possible = [entry for entry, place in zip(possible, places) if place not in known]
    chosen = faults.sample(possible, options.count, options.seed)
    results = faults.run(chosen, tests, reference, directory, folder / "faults", folder, metrics.load(), options.jobs, lambda count, total: progress("faults", count, total), before)
    for (fault, _), entry in zip(chosen, results):
        entry["code"] = codes[fault.file].get(fault.function, "")
    results += earlier
    stored = {"version": reference["version"], "suite": options.suite, "files": options.file, "seed": options.seed, "results": results,
              "commit": subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()}
    (OUT / ("faults.json" if not options.file and not options.match else "faults-files.json")).write_text(json.dumps(stored, indent=1), encoding="utf-8")
    unknown = [entry for entry in results if entry["state"] != "noticed" and entry["key"] not in harmless]
    for entry in sorted(unknown, key=lambda entry: (entry["state"], entry["file"], entry["line"])):
        print(f"{entry['state']:<16} {entry['file']}:{entry['line']}: {entry['key'].split(' | ', 1)[1]}" + (f"  ({entry['noticed']})" if entry["state"] == "tool error" else ""))
    for entry in results:
        if entry["state"] == "noticed" and entry["key"] in harmless:
            print(f"{'noticed':<16} {faults.HARMLESS.name}: {entry['key']}: not needed there any more ({entry['noticed']})")
    print(*fault_table(stored["results"], harmless), sep="\n")
    return int(bool(unknown or outdated))


# Numbers of the faults, for every part of the compiler.
def fault_table(results: list[dict], harmless: dict[str, str]) -> list[str]:
    """Lines of text."""
    lines = []
    for name in ("all", "front end", "semantics", "code generation", "optimiser"):
        some = [entry for entry in results if name in ("all", faults.area(entry["file"]))]
        states = collections.Counter("harmless" if entry["state"] != "noticed" and entry["key"] in harmless else entry["state"] for entry in some)
        if some:
            counted = len(some) - states["harmless"]
            lines.append(f"{name:<16} {states['noticed']:>5} of {counted:>5} noticed ({percent(states['noticed'], counted)}); not run by any test {states['not run']}, "
                         f"nothing changed {states['nothing changed']}, code changed {states['code changed']}, harmless {states['harmless']}"
                         + (f", TOOL ERRORS {states['tool error']}" if states["tool error"] else ""))
    return lines


# The table of TEST_PLAN.md.
def show_table(reference: dict, tests: list[Test], directory: Path, options) -> None:
    """Markdown."""
    names = {test.name for test in tests}
    good, bad = [test for test in tests if not test.fails], [test for test in tests if test.fails]
    failed = {line.split(" [")[0] for line in failures(reference, tests)}
    covered = coverage(reference, names, directory)
    sums = [sum(counts) for counts in zip(*(entry[:4] for entry in covered.values()))]
    weakest = sorted((entry for entry in covered.items() if entry[1][3]), key=lambda entry: entry[1][2] / entry[1][3])[:6]
    share, without = overlap(reference, names)
    texts = messages.source_messages(directory)
    missing = messages.untested(texts, suites.expected_messages(tests))
    few = sum(1 for test in good if suites.checked_values(test) <= 2)
    seconds = [sum(answer[key] for name in names for answer in reference["tests"][name].values()) for key in ("seconds", "run")]
    rows = [
        ("Does the suite pass?", ("yes" if not failed else f"NO, {len(failed)} tests fail") + f": {len(good)} programs with a result and {len(bad)} that have to be rejected, {sum(len(test.variants) for test in tests)} variants"),
        ("How much of the compiler does it run?", f"{percent(sums[0], sums[1])} of the lines, {percent(sums[2], sums[3])} of the branches; weakest: "
         + ", ".join(f"`{file}` {percent(entry[2], entry[3])}" for file, entry in weakest)),
        ("How many faults does it notice?", describe_faults(reference["version"])),
        ("Do the tests complement each other?", f"100 of {len(names)} tests reach {100 * share:.0f} % of all branches that the suite reaches, {without} tests reach none of their own"),
        ("How much does a test check?", f"{few} of {len(good)} programs compare one or two values"),
        ("Are the rules of the language tested?", describe_rules(tests)),
        ("Are the error messages tested?", f"{len(missing)} of {len(texts)} message texts in the sources are expected by no test"),
        ("Where does the time go?", f"{sum(seconds):.0f} s of computing time: the compiler {percent(seconds[0], sum(seconds))}, cc65 and the simulator {percent(seconds[1], sum(seconds))}"),
    ]
    print(f"Suite: {options.suite}, version {reference['version']}\n\n| Question | Result |\n|---|---|")
    for question, answer in rows:
        print(f"| {question} | {answer} |")


# Rules of tests/RULES.md that have their cases.
def describe_rules(tests: list[Test]) -> str:
    """Only the cases name their rules."""
    numbered = rules.load()
    rules.assign(numbered, [test.case for test in tests if test.case])
    done = sum(1 for rule in numbered.values() if not rule.missing)
    return f"{done} of {len(numbered)} rules have a case for what they allow and for what they forbid ({percent(done, len(numbered))})"


# The last run of `faults` without files.
def describe_faults(version: str) -> str:
    """It takes too long to be repeated for the table."""
    store = OUT / "faults.json"
    if not store.is_file():
        return "not measured yet: `measure.py faults --count 300`"
    stored = json.loads(store.read_text(encoding="utf-8"))
    parts = [line.split(";")[0] for line in fault_table(stored["results"], faults.known_harmless())]
    totals = fault_table(stored["results"], faults.known_harmless())[0].split("; ", 1)[1]
    return (f"{' '.join(parts[0].split()[1:])}: " + ", ".join(" ".join(part.split()).replace(" noticed", "") for part in parts[1:]) + f"; {totals}"
            + ("" if stored["version"] == version else f" (measured with another version, commit {stored['commit']})"))


# Command line.
def parse_arguments():
    parser = argparse.ArgumentParser(description="Measure the tests of the ZAP compiler.")
    parser.add_argument("command", nargs="?", default="table", choices=["table", "coverage", "messages", "metrics", "faults"])
    parser.add_argument("file", nargs="*", help="files of the compiler, for coverage and faults")
    parser.add_argument("--suite", choices=["all", "cases", "programs"], default="all")
    parser.add_argument("--count", type=int, default=300, help="number of faults, 0 for all (default: 300)")
    parser.add_argument("--seed", type=int, default=1, help="another seed chooses other faults")
    parser.add_argument("--match", metavar="TEXT", action="append", help="faults: only those with this text in their description (file | function | line | change)")
    parser.add_argument("--again", type=Path, metavar="FILE", help="faults: first with the test that noticed the fault according to these results "
                        "(a copy of out/faults.json or out/faults-files.json); without those that are listed as harmless and whose function is the same")
    parser.add_argument("--accept", action="store_true", help="metrics: record the measured values")
    parser.add_argument("--jobs", type=int, default=faults.default_jobs(), help="programs at the same time")
    parser.add_argument("--compiler", type=Path, default=ROOT, metavar="DIR", help="directory of another compiler.py")
    return parser.parse_args()


# Returns the exit code.
def main() -> int:
    options = parse_arguments()
    if sys.version_info < (3, 14) or not run_cases.CAN_FORK:
        sys.exit("measure.py needs Python 3.14 and a system with fork (Linux, macOS)")
    os.chdir(ROOT)
    directory = options.compiler.resolve()
    tests = suites.all_tests(options.suite)
    if options.command == "messages":
        texts = messages.source_messages(directory)
        missing = messages.untested(texts, suites.expected_messages(tests))
        for message in missing:
            print(f"{message.place:<28} {message.text}")
        print(f"{len(missing)} of {len(texts)} messages are expected by no test")
        return 0
    if not metrics.exact_cycles(run_cases.load_simulator()):
        sys.exit("This simulator does not count the cycles of taken branches: install the current version")
    OUT.mkdir(exist_ok=True)
    with contextlib.ExitStack() as stack:
        folder = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="zap_measure_")))
        run_cases.make_headers(folder)
        reference = make_reference(tests, directory, folder, options.jobs)
        wrong = failures(reference, tests)
        print(*wrong[:20], sep="\n", end="\n" if wrong else "")
        if options.command == "coverage":
            show_coverage(reference, tests, directory, options.file)
        elif options.command == "metrics":
            return show_metrics(reference, tests, options.accept)
        elif options.command == "faults":
            if wrong:
                sys.exit("Tests fail without a fault: nothing can be measured")
            return show_faults(reference, tests, directory, folder, options)
        else:
            show_table(reference, tests, directory, options)
    return int(bool(wrong))


if __name__ == "__main__":
    sys.exit(main())
