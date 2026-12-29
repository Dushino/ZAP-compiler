#!/usr/bin/env python3
"""The model of the instructions in asm_model.py against the simulator of the processor.

usage: check_model.py [--rounds N] [--compiler DIR]

The optimiser believes what use_def() and mem_rw() say about an instruction.  ca65 encodes every instruction in every addressing mode
that it accepts (6502 and 65C02), the simulator runs it with random registers, flags and memory, and again with one of them changed:

  * read:    another value of the register gives another result somewhere (also a branch that goes another way);
  * set:     the register or flag does not keep its value, and the new one does not depend on the old one if the model says so;
  * memory:  the byte at the address of the operand is read or written.

Both directions are checked: what the model leaves out makes wrong code, what it adds to it hinders the optimiser.
Exit status 1 when the model and the processor do not agree."""

from __future__ import annotations

import argparse
import importlib
import random
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_cases  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
# Operands of all kinds, in more than one spelling; $80 is in the zero page, the vector of (…) stands there, too
OPERANDS = ["", "A", "a", "#$41", "# $41", "$80", "$2000", "$80,X", "$2000,x", "$80 , X", "$80,Y", "$2000,Y", "$2000 , y",
            "($80)", "( $80 )", "($2000)", "($80,X)", "( $80 , x )", "($80),Y", "( $80 ) , y"]
# What these need or leave is known from the place where they go (asm_flow), not from the table: JSR and BRK read everything, an
# interrupt handler gives the registers back with RTI, RTS nothing.
CONVENTION = {"JSR", "BRK", "RTS", "RTI"}
JUMPS = {"JMP", "BRA", "BEQ", "BNE", "BCC", "BCS", "BMI", "BPL", "BVC", "BVS"}
PLACE = 0x1000                          # where the instruction stands
FLAGS = {"C": 0x01, "Z": 0x02, "V": 0x40, "N": 0x80}
DECIMAL = 0x08


# The instructions that the assembler accepts: (mnemonic, operand, bytes).
def encodings(cpu: str, mnemonics: list[str], folder: Path) -> list[tuple[str, str, bytes]]:
    """Every line stands at the same distance, so its bytes are found without a listing.  The lines with an error are left out."""
    lines = [(op, operand) for op in mnemonics for operand in ([f"${PLACE + 0x20:04X}"] if op in JUMPS - {"JMP"} else OPERANDS)]
    source, image, config = folder / "all.s", folder / "all.bin", folder / "all.cfg"
    config.write_text("MEMORY { M: start = 0, size = $20000, file = %O; }\nSEGMENTS { CODE: load = M, type = rw; }\n")
    for _ in range(3):
        # (.org: a branch has the same distance everywhere)
        source.write_text(f'.setcpu "{cpu}"\n' + "".join(
            f".org ${PLACE:04X}\n {op} {operand}\n.res ${PLACE + 8:04X} - *\n" for op, operand in lines))
        run = subprocess.run(["ca65", str(source), "-o", str(folder / "all.o")], capture_output=True, text=True)
        # (older versions of ca65 write `all.s(36): Error`, others `all.s:36: Error`; the path in front of it can have a `:` or a `(`)
        wrong = {(int(line) - 3) // 3 for line in re.findall(r"all\.s[:(](\d+)\)?: Error", run.stderr)}
        if not wrong:
            break
        lines = [line for i, line in enumerate(lines) if i not in wrong]
    subprocess.run(["ld65", "-C", str(config), str(folder / "all.o"), "-o", str(image)], check=True)
    code = image.read_bytes()
    return [(op, operand, code[8 * i:8 * i + 8]) for i, (op, operand) in enumerate(lines)]


# One instruction in the simulator.
class Processor:
    """The state is {A, X, Y, C, Z, V, N, D, S} and the memory."""

    def __init__(self, simulator, cpu: str) -> None:
        self.memory = simulator.Memory()
        self.cpu = simulator.CPU(self.memory, cpu)

    def run(self, code: bytes, state: dict[str, int], ram: bytes | bytearray) -> dict:
        """The state behind the instruction, the next address and the bytes that changed."""
        cpu, memory = self.cpu, self.memory.ram
        memory[:] = ram
        memory[PLACE:PLACE + len(code)] = code
        before = bytes(memory)
        cpu.a, cpu.x, cpu.y, cpu.sp, cpu.pc = state["A"], state["X"], state["Y"], state["S"], PLACE
        cpu.p = 0x20 | sum(bit for name, bit in FLAGS.items() if state[name]) | DECIMAL * state["D"]
        cpu.running, cpu.error = True, False
        cpu.execute_instruction()
        assert not cpu.error, "the simulator does not know the instruction"
        return {"A": cpu.a, "X": cpu.x, "Y": cpu.y, "S": cpu.sp, "PC": cpu.pc, "M": () if memory == before else tuple(
                    (i, memory[i]) for page in range(0, 0x10000, 256) if memory[page:page + 256] != before[page:page + 256]
                    for i in range(page, page + 256) if memory[i] != before[i]),
                **{name: int(bool(cpu.p & bit)) for name, bit in FLAGS.items()}}


# Address of the byte that an operand names, None without one.
def address(operand: str, state: dict[str, int], ram: bytes | bytearray) -> int | None:
    """Computed here, not by the simulator."""
    text = operand.upper().replace(" ", "")
    if text in ("", "A") or text[0] == "#":
        return None
    number = int(text.strip("()").split(",")[0].strip("()$"), 16)
    wrap = 0x100 if number < 0x100 else 0x10000
    if text[0] != "(":
        return (number + (state[text[-1]] if "," in text else 0)) % wrap
    pointer = (number + (state["X"] if text.endswith(",X)") else 0)) % wrap
    return (ram[pointer] | ram[(pointer + 1) % wrap] << 8) + (state["Y"] if text.endswith(",Y") else 0) & 0xFFFF


# What an instruction reads and sets, observed with random values.
def observe(processor: Processor, operand: str, code: bytes, rounds: int, rng: random.Random) -> tuple[set[str], set[str], set[str], bool, bool]:
    """(read, changed, results that depend on their own old value, reads the memory, writes it)"""
    reads: set[str] = set()
    changed: set[str] = set()
    kept: set[str] = set()
    from_memory = into_memory = False
    names = ["A", "X", "Y", *FLAGS]
    ram = bytearray(rng.randbytes(0x10000))
    for _ in range(rounds):
        state = {name: rng.choice([0, 1, 0x7F, 0x80, 0xFF, rng.randrange(256)]) for name in "AXY"}
        state |= {name: rng.randrange(2) for name in FLAGS} | {"D": rng.randrange(4) == 0, "S": rng.randrange(0x40, 0xC0)}
        ram[0x80:0x182] = rng.randbytes(0x102)              # (the pointers of the zero page; an index wraps around in it)
        ram[0x81:0x181:2] = bytes(0x30 + b % 0x40 for b in ram[0x81:0x181:2])                   # they do not point into the code
        ram[0x80:0x180:2] = bytes(b | 1 for b in ram[0x80:0x180:2])
        place = address(operand, state, ram)
        if place is not None and PLACE - 0x100 <= place < PLACE + 0x100:
            continue
        if place is not None:
            ram[place] = rng.choice([0, 1, 0x7F, 0x80, 0xFF, rng.randrange(256)])
        result = processor.run(code, state, ram)
        changed |= {name for name in names if result[name] != state[name]}
        into_memory |= place is not None and any(at == place for at, _ in result["M"])
        for name in names:
            other = state | {name: 1 - state[name] if name in FLAGS else state[name] ^ rng.randrange(1, 256)}
            if (at := address(operand, other, ram)) is not None and PLACE - 0x100 <= at < PLACE + 0x100:
                continue
            again = processor.run(code, other, ram)
            if any(again[key] != result[key] for key in result if key != name):
                reads.add(name)
            if again[name] != result[name]:
                kept.add(name)
                if (result[name], again[name]) != (state[name], other[name]):
                    reads.add(name)
        if place is not None:
            copy = bytearray(ram)
            copy[place] ^= rng.randrange(1, 256)
            again = processor.run(code, state, copy)
            from_memory |= any(again[key] != result[key] for key in result if key != "M") or bool(result["M"]) and again["M"] != result["M"]
            # a store may write the value that is there already
            into_memory |= any(at == place for at, _ in again["M"])
    return reads, changed, kept, from_memory, into_memory


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--rounds", type=int, default=24, help="random states for every instruction (default: %(default)s)")
    parser.add_argument("--compiler", type=Path, default=ROOT, help="directory of another asm_model.py")
    options = parser.parse_args()
    sys.path.insert(0, str(options.compiler))
    model, simulator = importlib.import_module("asm_model"), run_cases.load_simulator()
    problems, count = [], 0
    with tempfile.TemporaryDirectory() as folder:
        for cpu in ("6502", "65C02"):
            processor, rng = Processor(simulator, cpu), random.Random(1)
            seen = set()
            for op, operand, code in encodings(cpu, sorted(model.KNOWN_OPS - CONVENTION), Path(folder)):
                ins = model.Ins(0, op, operand or None)
                reads, changed, kept, from_memory, into_memory = observe(processor, operand if op not in JUMPS else "", code, options.rounds, rng)
                use, sets = model.use_def(ins)
                name = f"{cpu}: {op} {operand}".rstrip()
                if use != reads:
                    problems.append(f"{name}: reads {sorted(reads)}, the model says {sorted(use)}")
                if sets != changed:
                    problems.append(f"{name}: changes {sorted(changed)}, the model says {sorted(sets)}")
                if kept & sets - use:
                    problems.append(f"{name}: {sorted(kept & sets - use)} can keep the old value")
                if op not in JUMPS and model.mem_rw(ins) != (from_memory, into_memory):
                    problems.append(f"{name}: reads, writes memory {(from_memory, into_memory)}, the model says {model.mem_rw(ins)}")
                seen.add(op)
                count += 1
            missing = model.KNOWN_OPS - CONVENTION - seen
            if cpu == "65C02" and missing:
                problems.append(f"ca65 does not know {sorted(missing)}")
    print("\n".join(problems[:40]), end="\n" if problems else "")
    print(f"{'❌' if problems else '✅'} {count} instructions of the 6502 and the 65C02 against the simulator, {len(problems)} differences")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
