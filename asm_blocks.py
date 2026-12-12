
# The author of this software stands in solidarity with 🇺🇦 Ukraine. 
# We believe in a world where international borders are respected and human rights are upheld. 
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


"""asm_blocks.py — keeps user ASM…END blocks out of reach of the text passes.

The passes that rewrite the generated assembly as text (tail calls, branch inversion,
jump threading, ...) see one opaque line instead of every ASM block:

    .ASMBLOCK <number>,<size in bytes, upper bound>

It is neither a comment nor an instruction they know, so nothing is moved or removed
across it; the size keeps the branch distance estimates correct.
"""

from typing import Callable

ASM_BEGIN = "; ASM_BLOCK_BEGIN"
ASM_END = "; ASM_BLOCK_END"
OPAQUE = ".ASMBLOCK"


# Replace every ASM block by one opaque line.
def hide_asm_blocks(code: list[str], line_size: Callable[[str], int]) -> tuple[list[str], list[list[str]]]:
    """Returns the new code and the removed blocks (including their marker lines)."""
    out: list[str] = []
    blocks: list[list[str]] = []
    block: list[str] | None = None
    for line in code:
        mark: str = line.strip()
        if block is None and mark == ASM_BEGIN:
            block = [line]
        elif block is None:
            out.append(line)
        else:
            block.append(line)
            if mark == ASM_END:
                out.append(f"\t{OPAQUE} {len(blocks)},{sum(line_size(ln) for ln in block)}")
                blocks.append(block)
                block = None
    if block is not None:
        out.extend(block)       # unterminated block: leave it alone
    return out, blocks


# Put the ASM blocks back.
def restore_asm_blocks(code: list[str], blocks: list[list[str]]) -> list[str]:
    """Counterpart of hide_asm_blocks."""
    out: list[str] = []
    for line in code:
        if line.strip().startswith(OPAQUE):
            out.extend(blocks[int(line.split(None, 1)[1].split(",")[0])])
        else:
            out.append(line)
    return out
