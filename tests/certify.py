#!/usr/bin/env python3
# The author of this software stands in solidarity with 🇺🇦 Ukraine.
# We believe in a world where international borders are respected and human rights are upheld.
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.
"""Everything that has to pass before a release: the conditions of chapter 2 of TEST_PLAN.md, the long matrices, the
fuzzers and random programs.

    python3 tests/certify.py                all checks, one after the other (several hours)
    python3 tests/certify.py --quick        fewer programs and faults, without the long matrices (about 20 minutes)
    python3 tests/certify.py --list         the checks with their commands
    python3 tests/certify.py rules random   only these checks: names, beginnings of names or groups of --list

The checks run one after the other: each one uses all processors, and the planted faults must not run beside other tests.
The output of every check goes to tests/measure/out/certify/NAME.txt. Checks with random programs start where the last run
stopped (tests/measure/out/certify.json), so every run tries new programs; condition 5 counts the random programs that ran
without a difference since the compiler changed last. Ends with status 1 when a check fails.
Needs Linux or macOS and Python 3.14 (the measuring tool), cc65 and the simulator.
"""
import argparse
import datetime
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "tests" / "measure" / "out"
STATE = OUT / "certify.json"
PY = sys.executable

CONDITIONS = {
    1: "every rule has a case for what it allows and for what it forbids",
    2: "every message has a test (unreachable ones are asserts) and the documented messages exist",
    3: "the cases and programs pass, the interpreter confirms their values",
    4: "every planted fault is noticed or listed as harmless",
    5: "random programs: no difference between the interpreter and the compiler",
    6: "no Python exception and no code that ca65 or ld65 reject, also for changed and damaged programs",
}


@dataclass
class Check:
    """One command (or several, one after the other); {seed} and {count} are filled in for checks with random programs."""
    name: str
    group: str                                          # condition1 … condition6, matrices, fuzzers, docs
    commands: list[list[str]]
    quick: int | None = None                            # number of programs in --quick (0: the same command), None: left out
    count: int = 0                                      # programs of a full run; > 0: the check is seeded
    cwd: str = "."
    env: dict[str, str] = field(default_factory=dict)
    judge: Callable[[int, str], tuple[bool, str]] | None = None


# The last line of the output that says something.
def last_line(output: str) -> str:
    """Without empty lines and the command lines; "ok" when the commands printed nothing."""
    lines = [line.strip() for line in output.splitlines() if line.strip() and not line.startswith("$ ")]
    return lines[-1][:200] if lines else "ok"


# Condition 1: `all 336 of 340` of run_cases.py --rules.
def judge_rules(status: int, output: str) -> tuple[bool, str]:
    """All rules have their cases."""
    found = re.search(r"^all\s+(\d+) of\s+(\d+)", output, re.M)
    if status or not found:
        return False, last_line(output)
    missing = [line.split()[0] for line in output.splitlines() if " missing " in line]
    return found[1] == found[2], f"{found[1]} of {found[2]} rules" + (f"; without a case: {', '.join(missing)}" if missing else "")


# Condition 2: `49 of 271 messages are expected by no test`.
def judge_messages(status: int, output: str) -> tuple[bool, str]:
    """No message without a test."""
    found = re.search(r"(\d+) of (\d+) messages are expected by no test", output)
    if status or not found:
        return False, last_line(output)
    return found[1] == "0", found[0]


# Condition 3: the answers of the interpreter for the cases (check_reference.py --all cases).
def judge_interpreter(status: int, output: str) -> tuple[bool, str]:
    """Confirmed, and why the others cannot be confirmed."""
    answers: dict[str, int] = {}
    for line in output.splitlines():
        kind = re.match(r"([a-z][a-z ]*[a-z]): \S+:\S", line)
        if kind:
            answers[kind[1]] = answers.get(kind[1], 0) + 1
    others = ", ".join(f"{count} {kind}" for kind, count in sorted(answers.items()) if kind != "same")
    return not status, f"{answers.get('same', 0)} cases confirmed by the interpreter; not comparable: {others}; {last_line(output)}"


# Condition 4: the line `all …` of the table of the planted faults.
def judge_faults(status: int, output: str) -> tuple[bool, str]:
    """measure.py ends with 1 for a fault that nobody noticed."""
    found = re.search(r"^all\s+(.*)$", output, re.M)
    return not status, " ".join(found[1].split()) if found else last_line(output)


# The exit status decides.
def judge_status(status: int, output: str) -> tuple[bool, str]:
    """The last line of the output says why."""
    return not status, last_line(output)


# All checks in the order in which they run.
def all_checks() -> list[Check]:
    """The commands are those of CLAUDE.md and tests/README.md."""
    combo, flow = "generated_tests/combo", "generated_tests/flow"
    checks = [
        Check("rules", "condition1", [[PY, "tests/run_cases.py", "--rules"]], quick=0, judge=judge_rules),
        Check("messages", "condition2", [[PY, "tests/measure/measure.py", "messages"]], quick=0, judge=judge_messages),
        Check("documented-messages", "condition2", [[PY, "generated_tests/docs/check_messages.py"]], quick=0),
        Check("cases", "condition3", [[PY, "tests/check_runner.py"], [PY, "tests/check_cli.py"], [PY, "tests/check_model.py"], [PY, "tests/run_cases.py"]], quick=0),
        Check("programs", "condition3", [[PY, "tests/check_reference.py", "programs"]], quick=0),
        Check("programs-some", "condition3", [[PY, "tests/check_reference.py", "programs", "--some", "{seed}"]], quick=0, count=1),
        Check("interpreter", "condition3", [[PY, "tests/check_reference.py", "--all", "cases"]], quick=0, judge=judge_interpreter),
        Check("faults", "condition4", [[PY, "tests/measure/measure.py", "faults", "--suite", "cases", "--count", "{count}", "--seed", "{seed}"]],
              quick=40, count=300, judge=judge_faults),
        *(Check(f"random-{profile}", "condition5", [[PY, "tests/check_reference.py", "--random", "{count}", "--seed", "{seed}", "--profile", profile]],
                quick=25, count=250) for profile in ("all", "loops", "switch", "flow", "parts", "algebra", "bytes")),
        Check("random-constants", "condition5", [[PY, "tests/check_reference.py", "--random", "{count}", "--seed", "{seed}", "--profile", "constants"]],
              quick=2000, count=20000),
        Check("random-routines", "condition5", [[PY, "tests/check_reference.py", "--random", "{count}", "--seed", "{seed}", "--profile", "routines"]],
              quick=100, count=500),
        Check("statements", "condition5", [[PY, "tests/check_statements.py", "--count", "{count}", "--seed", "{seed}"]], quick=1000, count=0),
        Check("damage", "condition6", [[PY, "tests/check_damage.py", "--count", "{count}", "--seed", "{seed}"]], quick=2, count=8),
        Check("invariance", "condition6", [[PY, "tests/check_invariance.py"]], quick=0),
        Check("invariance-zero-page", "condition6", [[PY, "tests/check_invariance.py", "--change", "zero-page", "--zpstart", "0x82,180,205,225,240"]]),
        Check("smallzp", "condition6", [[PY, "smallzp.py"]], cwd=flow),
        Check("docs", "docs", [[PY, "generated_tests/docs/check_docs.py"]], quick=0),
        Check("directives", "docs", [[PY, "generated_tests/directives/check_directives.py"]], quick=0),
        Check("algebrafuzz", "fuzzers", [[PY, "generated_tests/algebra/algebrafuzz.py", "{seed}", "{count}"]], quick=200, count=2000),
        Check("asmfuzz", "fuzzers", [[PY, "asmfuzz.py", "{seed}", "{count}"]], cwd=flow, quick=1000, count=6000),
        Check("fuzz", "fuzzers", [[PY, "fuzz.py", "{seed}", "{count}"]], cwd=flow, quick=60, count=600),
        Check("loopfuzz", "fuzzers", [[PY, "loopfuzz.py", "{seed}", "{count}"]], cwd=flow, quick=60, count=600),
        Check("irqfuzz", "fuzzers", [[PY, "irqfuzz.py", "{seed}", "{count}"]], cwd=flow, quick=20, count=240),
        Check("check-loops", "fuzzers", [[PY, "check_loops.py"]], cwd=flow, quick=0),
        Check("loopmix", "fuzzers", [[PY, "loopmix.py"]], cwd=flow),
        Check("switchcombo", "matrices", [[PY, "switchcombo.py", "{seed}", "{count}"]], cwd=combo, quick=100, count=400),
        Check("memcheck", "matrices", [[PY, "memcheck.py", "{seed}"]], cwd="generated_tests/memblock", quick=0, count=1),
        Check("mulcombo", "matrices", [[PY, "mulcombo.py"]], cwd=combo),
        Check("mathcheck", "matrices", [[PY, "mathcheck.py"]], cwd=combo),
        Check("storecombo", "matrices", [[PY, "storecombo.py"]], cwd=combo),
        Check("cmpcombo", "matrices", [[PY, "cmpcombo.py"]], cwd=combo),
        Check("argcombo", "matrices", [[PY, "argcombo.py"]], cwd=combo),
        Check("ptrcombo", "matrices", [[PY, "ptrcombo.py"]], cwd=combo),
        Check("indexcombo", "matrices", [[PY, "indexcombo.py"]], cwd=combo),
        Check("indexcombo-constants", "matrices", [[PY, "indexcombo.py", "--constants"]], cwd=combo),
        Check("namecombo", "matrices", [[PY, "namecombo.py"]], cwd="generated_tests/names"),
    ]
    for name, options, env in [("expressions", [], {}), ("truth", ["--truth"], {}), ("truth-1", ["--truth"], {"COMBO_VARS": "1"}),
                               ("truth-2", ["--truth"], {"COMBO_VARS": "2"}), ("leaves", ["--leaves"], {}),
                               ("truth-leaves", ["--truth", "--leaves"], {}), ("parts", ["--parts"], {}),
                               ("parts-leaves", ["--parts", "--leaves"], {}), ("parts-const", ["--parts", "--const"], {}),
                               ("const", ["--const"], {}), ("shift", ["--shift"], {}), ("shift-parts", ["--shift", "--parts"], {}),
                               ("shift-truth", ["--shift", "--truth"], {})]:
        checks.append(Check(f"combo-{name}", "matrices", [[PY, "combo.py", *options]], cwd=combo, env=env))
        checks.append(Check(f"reference-{name}", "matrices", [[PY, "tests/check_reference.py", "--matrix", name]]))
    return checks


# Identifier of the compiler: its sources, the library and the configurations of the linker.
def compiler_version() -> str:
    """Condition 5 counts the random programs since it changed."""
    digest = hashlib.sha256()
    for path in sorted([*ROOT.glob("*.py"), *(ROOT / "lib").rglob("*"), *(ROOT / "cfg").glob("*")]):
        if path.is_file() and path.suffix not in (".s", ".o", ".pyc", ".lst"):
            digest.update(path.name.encode() + path.read_bytes())
    return digest.hexdigest()[:12]


# Where the seeded checks go on, and the random programs of every version of the compiler.
def load_state() -> dict:
    """A run without a stored state starts at a seed that depends on the day, so that every machine tries other programs."""
    if STATE.is_file():
        return json.loads(STATE.read_text(encoding="utf-8"))
    return {"next": {}, "random": {}, "start": datetime.date.today().toordinal() % 997 * 1000 + 1}


# Command lines with seed and number of programs.
def commands_of(check: Check, quick: bool, seed: int) -> list[list[str]]:
    """{count} and {seed} are replaced."""
    count = check.quick if quick and check.quick else check.count
    return [[part.replace("{count}", str(count)).replace("{seed}", str(seed)) for part in command] for command in check.commands]


# Run one check; its output goes to a file.
def run(check: Check, commands: list[list[str]], log: Path) -> tuple[bool, str, float]:
    """Success, a line about the result, seconds."""
    start = time.monotonic()
    output, status = "", 0
    for command in commands:
        done = subprocess.run(command, cwd=ROOT / check.cwd, env=os.environ | check.env, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True, errors="replace")
        output += f"$ {' '.join(command)}\n{done.stdout}\n"
        status = status or done.returncode
    log.write_text(output, encoding="utf-8")
    ok, summary = (check.judge or judge_status)(status, output)
    return ok, summary, time.monotonic() - start


# The checks that were asked for.
def choose(checks: list[Check], names: list[str], quick: bool) -> list[Check]:
    """Names, beginnings of names or groups; --quick leaves out what has no quick form."""
    if quick:
        checks = [check for check in checks if check.quick is not None]
    if names:
        unknown = [name for name in names if not any(check.name.startswith(name) or check.group == name for check in checks)]
        if unknown:
            sys.exit(f"No such check: {', '.join(unknown)} (python3 tests/certify.py --list)")
        checks = [check for check in checks if any(check.name.startswith(name) or check.group == name for name in names)]
    return checks


# The table of the conditions of chapter 2.
def conditions(results: dict[str, tuple[bool, str, float]], checks: list[Check], state: dict, version: str) -> list[str]:
    """A condition that no chosen check belongs to is "not checked"."""
    lines = ["", "Conditions of chapter 2 of TEST_PLAN.md:"]
    for number, text in CONDITIONS.items():
        mine = [check.name for check in checks if check.group == f"condition{number}" and check.name in results]
        if not mine:
            lines.append(f"  ·  {number}. {text}: not checked")
            continue
        failed = [name for name in mine if not results[name][0]]
        lines.append(f"  {'❌' if failed else '✅'} {number}. {text}" + (f": {', '.join(failed)} failed" if failed else ""))
        for name in mine:
            lines.append(f"       {name}: {results[name][1]}")
        if number == 5:
            since = state["random"].get(version, {})
            lines.append(f"       {since.get('programs', 0)} random programs without a difference since the compiler changed last"
                         f" (version {version}, first run {since.get('since', 'today')})")
    others = [name for name in results if not any(check.name == name and check.group.startswith("condition") for check in checks)]
    if others:
        failed = [name for name in others if not results[name][0]]
        lines.append(f"  {'❌' if failed else '✅'} matrices, fuzzers and documentation: {len(others) - len(failed)} of {len(others)} passed"
                     + (f"; failed: {', '.join(failed)}" if failed else ""))
    return lines


# Command line.
def main() -> int:
    parser = argparse.ArgumentParser(description="Run every check before a release (TEST_PLAN.md, chapter 2).")
    parser.add_argument("check", nargs="*", help="names, beginnings of names or groups of checks (default: all)")
    parser.add_argument("--quick", action="store_true", help="fewer programs and faults, without the long matrices")
    parser.add_argument("--list", action="store_true", help="print the checks with their commands")
    options = parser.parse_args()
    checks = choose(all_checks(), options.check, options.quick)
    state = load_state()
    if options.list:
        for check in checks:
            for command in commands_of(check, options.quick, state["next"].get(check.name, state["start"])):
                where = f"(in {check.cwd}) " if check.cwd != "." else ""
                print(f"{check.group:<11} {check.name:<22} {where}{' '.join(Path(part).name if part == PY else part for part in command)}")
        return 0
    (OUT / "certify").mkdir(parents=True, exist_ok=True)
    version = compiler_version()
    results: dict[str, tuple[bool, str, float]] = {}
    for check in checks:
        seed = state["next"].get(check.name, state["start"])
        ok, summary, seconds = run(check, commands_of(check, options.quick, seed), OUT / "certify" / f"{check.name}.txt")
        results[check.name] = (ok, summary, seconds)
        print(f"{'✅' if ok else '❌'} {check.name:<22} {seconds:>6.0f} s  {summary}", flush=True)
        if any("{seed}" in part for command in check.commands for part in command):
            count = check.quick if options.quick and check.quick else check.count
            state["next"][check.name] = seed + max(count, 1)
            if check.name.startswith("random-") and check.name != "random-constants":        # (these programs have one statement)
                since = state["random"].setdefault(version, {"programs": 0, "since": datetime.date.today().isoformat()})
                since["programs"] += count if ok else 0
            STATE.write_text(json.dumps(state, indent=1), encoding="utf-8")
    print(*conditions(results, checks, state, version), sep="\n")
    failed = [name for name, (ok, _, _) in results.items() if not ok]
    print(f"\n{len(results) - len(failed)} of {len(results)} checks passed in {sum(seconds for _, _, seconds in results.values()) / 60:.0f} minutes;"
          f" the output is in {(OUT / 'certify').relative_to(ROOT)}/")
    return int(bool(failed))


if __name__ == "__main__":
    sys.exit(main())
