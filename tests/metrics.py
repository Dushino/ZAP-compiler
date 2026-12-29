# The author of this software stands in solidarity with 🇺🇦 Ukraine.
# We believe in a world where international borders are respected and human rights are upheld.
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.
"""Recorded size and speed of the programs of all tests (tests/metrics.lst).

A change that makes a program larger or slower is an error until it is accepted with --accept, so that a lost
optimisation is noticed and git shows which programs a change has made better or worse.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILE = ROOT / "tests" / "metrics.lst"
VARIANTS = ("default", "6502", "O1", "6502-O1")
HEADER = """; Size in bytes / cycles of the programs of all tests, in the variants default, 6502, O1 and 6502-O1.
; Written by `python3 tests/run_cases.py --accept` and `python3 tests/measure/measure.py metrics --accept`.
"""
# The programs of generated_tests/flow/asmfuzz.py in the measuring tools (`asmfuzz:SEED`, variant `asm`): a file of their own
ASM_FILE = ROOT / "tests" / "metrics-asmfuzz.lst"
ASM_PREFIX = "asmfuzz:"
ASM_HEADER = """; Instructions / executed instructions of the programs of generated_tests/flow/asmfuzz.py after regopt.py, by seed.
; Written by `python3 tests/measure/measure.py metrics --accept`.
"""

# size and cycles of one variant
Measured = tuple[int, int]


# Recorded values: test → variant → (size, cycles).
def load(path: Path = FILE) -> dict[str, dict[str, Measured]]:
    """An unknown value is written as `-`.  With the standard file also the programs of asmfuzz.py."""
    result: dict[str, dict[str, Measured]] = {}
    for file, prefix, variants in ((path, "", VARIANTS), *([(ASM_FILE, ASM_PREFIX, ("asm",))] * (path == FILE))):
        for line in file.read_text(encoding="utf-8").splitlines() if file.is_file() else ():
            if line and line[0] != ";":
                name, *values = line.split()
                result[prefix + name] = {variant: (int(value.split("/")[0]), int(value.split("/")[1]))
                                         for variant, value in zip(variants, values) if value != "-"}
    return result


# Write all values, sorted by the names of the tests.
def save(recorded: dict[str, dict[str, Measured]], path: Path = FILE) -> None:
    """One line for every test; the programs of asmfuzz.py into a file of their own, by seed."""
    lines = [f"{name:<60} " + " ".join("/".join(map(str, values[variant])) if variant in values else "-" for variant in VARIANTS)
             for name, values in sorted(recorded.items()) if not name.startswith(ASM_PREFIX)]
    path.write_text(HEADER + "\n".join(lines) + "\n", encoding="utf-8")
    seeds = sorted((int(name[len(ASM_PREFIX):]), values["asm"]) for name, values in recorded.items() if name.startswith(ASM_PREFIX))
    if path == FILE and seeds:
        ASM_FILE.write_text(ASM_HEADER + "".join(f"{seed} {size}/{steps}\n" for seed, (size, steps) in seeds), encoding="utf-8")


# What is worse than recorded.
def worse(old: Measured | None, new: Measured, cycles_count: bool = True, accept: str = "--accept") -> str:
    """Empty when the program is as good as before.  cycles_count is False for a simulator without exact cycles.  accept: how the new values are recorded."""
    parts = []
    if old and new[0] > old[0]:
        parts.append(f"size {old[0]} -> {new[0]} bytes")
    if old and cycles_count and new[1] > old[1]:
        parts.append(f"{old[1]} -> {new[1]} cycles")
    return f"worse than recorded: {', '.join(parts)} ({accept}, if it has to be)" if parts else ""


# Sums of all programs that were recorded and measured.
def totals(old: dict[str, dict[str, Measured]], new: dict[str, dict[str, Measured]]) -> list[str]:
    """One line for every variant, and the largest differences with -O1."""
    lines = []
    common = [name for name in new if name in old]
    for variant in (*VARIANTS, "asm"):
        pairs = [(old[name][variant], new[name][variant]) for name in common if variant in old[name] and variant in new[name]]
        sums = [sum(pair[k][i] for pair in pairs) for i in (0, 1) for k in (0, 1)]
        if pairs:
            units = ("instructions", "steps") if variant == "asm" else ("bytes", "cycles")
            lines.append(f"{variant:<8} {sums[0]:>8} -> {sums[1]:>8} {units[0]} ({100 * (sums[1] / sums[0] - 1):+.2f} %) "
                         f"{sums[2]:>10} -> {sums[3]:>10} {units[1]} ({100 * (sums[3] / sums[2] - 1):+.2f} %)")
    changes = [(new[name]["O1"][1] - old[name]["O1"][1], new[name]["O1"][0] - old[name]["O1"][0], name)
               for name in common if "O1" in old[name] and "O1" in new[name] and old[name]["O1"] != new[name]["O1"]]
    lines += [f"         {name}: {size:+d} bytes, {cycles:+d} cycles (O1)" for cycles, size, name in sorted(changes, key=lambda x: -abs(x[0]) - abs(x[1]))[:10]]
    return lines


# Does this simulator count the cycles of taken branches?
def exact_cycles(simulator) -> bool:
    """Versions before 2026-12-20 do not; their numbers cannot be compared."""
    cpu = simulator.CPU(simulator.Memory(), "6502")
    cpu.memory.write(0x1000, 0x90)          # BCC +5
    cpu.memory.write(0x1001, 0x05)
    cpu.reset(0x1000)
    cpu.execute_instruction()
    return cpu.cycles == 3
