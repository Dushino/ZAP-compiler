#!/usr/bin/env python3
# The author of this software stands in solidarity with 🇺🇦 Ukraine.
# We believe in a world where international borders are respected and human rights are upheld.
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.
"""Writes the programs of tests/programs: a fixed choice of the programs of the matrices of generated_tests/combo and of
generated_tests/flow/loopfuzz.py and loopmix.py.  The reference interpreter judges them (no expected values in the files): the measuring tool
(suite `programs`) and `check_reference.py programs` compile them in all four variants and compare the variables with it, on a
memory with zeros as the generators expect.

    python3 tests/programs/make_programs.py         writes the files again (only when the generators change)

Only programs that the interpreter executes are kept.  The files `older-*.zap` are long programs of the older tests (tests/pass,
retired in step 19 of TEST_PLAN.md): written once, judged by the interpreter as well, never written again here."""
import importlib
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "tests"))
import check_reference                                      # noqa: E402
import zapref                                               # noqa: E402

# Matrix → every n-th of its programs.
MATRICES: dict[str, int] = {
    "expressions": 12, "const": 70, "leaves": 90, "truth": 9, "truth-1": 15, "truth-2": 15, "truth-leaves": 120, "parts": 8,
    "parts-leaves": 150, "parts-const": 40, "shift": 30, "shift-parts": 20, "shift-truth": 20}
LOOP_SEEDS = range(1, 101)                                  # seeds of loopfuzz.py
MIX_EVERY = 24                                              # every n-th program of loopmix.py


# Programs of the matrices.
def matrix_programs() -> dict[str, str]:
    """name → source"""
    found: dict[str, str] = {}
    for name, every in MATRICES.items():
        for title, source, _entries in check_reference.matrix_programs(name)[::every]:
            found[f"{name}-{title.replace(' ', '-')}"] = source
    return found


# A generator of generated_tests/flow.
def flow_module(name: str):
    """It imports loopfuzz.py from its folder."""
    sys.path.insert(0, str(ROOT / "generated_tests" / "flow"))
    return importlib.import_module(name)


# Programs of loopfuzz.py.
def loop_programs() -> dict[str, str]:
    """name → source"""
    loopfuzz = flow_module("loopfuzz")
    return {f"loops-{seed}": loopfuzz.Gen(seed * 100).program()[0] for seed in LOOP_SEEDS}


# Programs of loopmix.py.
def mix_programs() -> dict[str, str]:
    """name → source"""
    loopmix = flow_module("loopmix")
    loops, size = list(loopmix.loops()), loopmix.PER_PROGRAM
    return {f"loopmix-{n}": loopmix.program(loops[n * size:(n + 1) * size])[0]
            for n in range(0, -(-len(loops) // size), MIX_EVERY)}


# Write the files.
def main() -> int:
    """Old files are removed first, except the programs of the older tests."""
    for old in HERE.glob("*.zap"):
        if not old.name.startswith("older-"):
            old.unlink()
    kept = left = 0
    for name, source in {**matrix_programs(), **loop_programs(), **mix_programs()}.items():
        try:
            zapref.run(source, f"{name}.zap", zeroed=True, steps=check_reference.PROGRAM_STEPS)
        except (zapref.NotYet, zapref.Rejected, zapref.Undefined) as reason:
            left += 1
            print(f"left out {name}: {str(reason).splitlines()[0][:120]}")
            continue
        (HERE / f"{name}.zap").write_text(source, encoding="utf-8")
        kept += 1
    print(f"{kept} programs written, {left} left out")
    return 0


if __name__ == "__main__":
    sys.exit(main())
