
# The author of this software stands in solidarity with 🇺🇦 Ukraine.
# We believe in a world where international borders are respected and human rights are upheld.
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


"""label_cleanup.py — Unused compiler-internal label removal pass for ZAP compiler output.

Scans the generated assembly for ``__ZAP_*`` labels that are never mentioned
(``label_references()``: jumps, branches, ``#<label``, ``.word label`` …) and removes them.

Only ``__ZAP_*`` prefixed labels are compiler-generated internal labels (loop
boundaries, if/else branch targets, etc.).  All other labels — procedure/function
entry points, user ASM labels, math routines, variable declarations — are kept
unconditionally.  Labels inside ``; ASM_BLOCK_BEGIN`` … ``; ASM_BLOCK_END``
regions are never touched regardless of prefix.

Usage in the pipeline (compiler_pipeline.py)
---------------------------------------------
    from jump_threading import jump_threading
    from label_cleanup import cleanup_labels
    cg.code = jump_threading(cg.code)   # thread redundant jump chains first
    cg.code = cleanup_labels(cg.code)   # then remove labels made unreferenced
"""

import re

from collections import Counter

LABEL_RE: re.Pattern[str] = re.compile(r'^(\w+):')
NAME_RE: re.Pattern[str] = re.compile(r'[A-Za-z_@.]\w*')


# How often every name is used in the lines: jumps, branches, JMP (table,X), #<label, .word label, equates.
def label_references(lines: list[str]) -> Counter[str]:
    """Every name outside of comments and of label definitions counts (also mnemonics, which do no harm);
    the only rule for the passes that remove unreferenced labels."""
    refs: Counter[str] = Counter()
    for line in lines:
        code: str = line.partition(';')[0].strip()
        m: re.Match[str] | None = LABEL_RE.match(code)
        if m:
            code = code[m.end():]
        refs.update(NAME_RE.findall(code))
    return refs


def cleanup_labels(lines: list[str]) -> list[str]:
    """Strip unreferenced compiler-internal (``__ZAP_*``) labels.

    Only ``__ZAP_*`` labels are candidates for removal.  All other labels
    (user-defined proc/func entry points, ASM block labels, math routines,
    variable/constant declarations) are kept unconditionally.

    Two-pass algorithm:
      Pass 1 — collect every referenced ``__ZAP_*`` label name into ``used``.
      Pass 2 — emit lines, silently dropping ``__ZAP_*`` label-only lines
               whose name is not in ``used``.  Labels inside ASM blocks are
               never dropped.
    """
    # Pass 1: collect all referenced labels.
    used: Counter[str] = label_references(lines)

    # Pass 2: emit lines, dropping unreferenced __ZAP_* label-only lines.
    out: list[str] = []
    in_asm_block: bool = False
    for line in lines:
        stripped: str = line.strip()

        if stripped == "; ASM_BLOCK_BEGIN":
            in_asm_block = True
        elif stripped == "; ASM_BLOCK_END":
            in_asm_block = False

        if not in_asm_block:
            m: re.Match[str] | None = LABEL_RE.match(stripped)
            if m:
                label: str = m.group(1)
                # Only remove unreferenced __ZAP_* internal labels.
                if label.startswith("__ZAP_") and label not in used:
                    continue

        out.append(line)

    return out
