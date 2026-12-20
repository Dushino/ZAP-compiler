# Measuring the test suite (analysis of 2026-12-20, see TEST_PLAN.md)

Raw tools of the analysis; step 4 of the plan turns them into `tests/measure/`. They worked on a copy of the repository
(`base/` next to the scripts) and contain absolute paths, which have to be adapted first.

- `covzap.py` — the compiler with coverage, one context per test: `run_tests.py --zc "python covzap.py"`
- `mutate.py COUNT SEED JOBS OUT.json` — planted faults; COUNT 0 is the control run without a fault and has to come first
- `mutants_2026_12_20.json` — the 300 faults and what happened to them (n = -1: run without a fault)
- `probe.py p1.py` … `p5.py` — small programs with the expected behaviour
