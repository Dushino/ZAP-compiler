
# The author of this software stands in solidarity with 🇺🇦 Ukraine. 
# We believe in a world where international borders are respected and human rights are upheld. 
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


"""asm_blocks.py — keeps user ASM…END blocks out of reach of the text passes.

The passes that rewrite the generated assembly as text (jumps.py) see one opaque line instead of every ASM block:

    .ASMBLOCK <number>,<size in bytes, upper bound>

It is neither a comment nor an instruction they know, so nothing is moved or removed
across it; the size keeps the branch distance estimates correct.
"""

import sys

from asm_model import BRANCH_FLAG, EQU_RE, KNOWN_OPS, LABEL_RE, operand_mode, split_instruction

ASM_BEGIN = "; ASM_BLOCK_BEGIN"
ASM_END = "; ASM_BLOCK_END"
OPAQUE = ".ASMBLOCK"
_FAR = sys.maxsize              # out of reach of every branch
_ANY_SIZE = {".RES", ".TAG", ".INCBIN", ".INCLUDE", ".ALIGN", ".REPEAT", ".REPT", ".MACRO", ".MAC"}
_NO_BYTES = (".IF", ".ELSE", ".END", ".SEGMENT")


# Upper bound for the bytes of a line.
def size_of(line: str) -> int:
    """An absolute address counts also where zero page is possible.  Two characters of a data directive (`,1` of a .dword)
    make at most four bytes; the size of a macro is not known."""
    code = line.partition(";")[0].strip()
    label = LABEL_RE.match(code)
    if label:
        code = code[label.end():].strip()
    if not code or EQU_RE.match(code):
        return 0
    op, operand = split_instruction(code)
    if op == OPAQUE:
        return int(code.split(",")[1])
    if op.startswith("."):
        return _FAR if op in _ANY_SIZE else 0 if op.startswith(_NO_BYTES) else 2 * len(line)
    if op not in KNOWN_OPS:
        return _FAR
    mode = operand_mode(operand)
    if mode in ("imp", "acc"):
        return 1
    return 2 if mode == "imm" or op in BRANCH_FLAG or mode.startswith("ind") and op != "JMP" else 3


# Replace every ASM block by one opaque line.
def hide_asm_blocks(code: list[str]) -> tuple[list[str], list[list[str]]]:
    """Returns the new code and the removed blocks (including their marker lines)."""
    out: list[str] = []
    blocks: list[list[str]] = []
    block: list[str] | None = None
    for line in code:
        mark: str = line.strip()
        if block is not None:
            block.append(line)
            if mark == ASM_END:
                out.append(f"\t{OPAQUE} {len(blocks)},{sum(map(size_of, block))}")
                blocks.append(block)
                block = None
        elif mark == ASM_BEGIN:
            block = [line]
        else:
            out.append(line)
    assert block is None, "the code generator ends every ASM block"
    return out, blocks


# Put the ASM blocks back.
def restore_asm_blocks(code: list[str], blocks: list[list[str]]) -> list[str]:
    """Counterpart of hide_asm_blocks."""
    out: list[str] = []
    for line in code:
        if line.strip().startswith(OPAQUE):
            out.extend(blocks[int(line.split()[1].split(",")[0])])
        else:
            out.append(line)
    return out
