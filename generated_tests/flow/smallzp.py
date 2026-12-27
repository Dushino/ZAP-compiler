#!/usr/bin/env python3
"""The programs of tests/programs once more with a small zero page: some variables and pointers are then outside of it, other
ones have to make room.  The variables must still have the values of the reference interpreter.  The cases get the same with
`python3 tests/check_invariance.py --change zero-page --zpstart 0x82,180,205,225,240`.

usage: smallzp.py [--jobs N] [PROGRAM …]       names of tests/programs without .zap, also with * and ?
"""
import argparse
import fnmatch
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "tests"))
os.chdir(ROOT)
import check_reference  # noqa: E402
import run_cases as runner  # noqa: E402
import zapref  # noqa: E402

STARTS = ("0x82", "180", "205", "225", "240")
VARIANTS = ("default", "6502-O1")


# One program with one start of the zero page in one variant.
def check(path: Path, start: str, variant: str, folder: Path, headers: Path) -> str:
    """'ok', 'full' (the zero page is too small) or what is wrong."""
    text = path.read_text(encoding="utf-8")
    case = runner.Case(path.stem, path, 1, files={path.name: text.splitlines()}, flags=["-ZPSTART", start], cycles=100 * runner.MAX_CYCLES)
    try:
        seen = check_reference.observe(case, variant, folder, headers, zeroed=True)
    except runner.CaseError as error:
        return "full" if "overflows memory area" in str(error) or "Range error" in str(error) else str(error)[:200]
    if seen.errors:
        return "full" if "ero page" in seen.errors[0] else seen.errors[0][:200]
    machine = zapref.run(text, path.name, zeroed=True, steps=check_reference.PROGRAM_STEPS)
    problems, _compared = check_reference.differences(machine, seen.ram, seen.addresses, seen.sizes)
    return problems[0] if problems else "ok"


def main() -> int:
    parser = argparse.ArgumentParser(description="The programs of tests/programs with small zero pages.")
    parser.add_argument("program", nargs="*")
    parser.add_argument("--jobs", type=int, default=os.cpu_count() or 1)
    options = parser.parse_args()
    programs = [p for p in sorted((ROOT / "tests" / "programs").glob("*.zap"))
                if not options.program or any(fnmatch.fnmatch(p.stem, pattern) for pattern in options.program)]
    tally, bad = {"ok": 0, "full": 0}, 0
    with tempfile.TemporaryDirectory(prefix="zap_smallzp_") as tmp:
        folder = Path(tmp)
        runner.make_headers(folder)
        if runner.CAN_FORK:
            runner.LOADED = runner.load_compiler(runner.ROOT), runner.load_simulator()
        jobs = [(p, s, v, folder / f"{k}", folder) for k, (p, s, v) in enumerate((p, s, v) for p in programs for s in STARTS for v in VARIANTS)]
        for index, result, problem in runner.run_jobs(check, jobs, options.jobs, 10 * runner.TIME_LIMIT):
            path, start, variant = jobs[index][:3]
            answer = result or problem
            if answer in tally:
                tally[answer] += 1
            else:
                bad += 1
                print(f"{path.stem} -ZPSTART {start} [{variant}]: {answer}", flush=True)
    print(f"{len(jobs)} runs: {tally['ok']} ok, {tally['full']} zero page too small, {bad} wrong")
    return int(bad > 0)


if __name__ == "__main__":
    sys.exit(main())
