
# The author of this software stands in solidarity with 🇺🇦 Ukraine. 
# We believe in a world where international borders are respected and human rights are upheld. 
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


"""interrupts.py — code that runs in interrupts has its own memory.

An interrupt can come between any two instructions of the main program.  What the handler calls
must therefore not write into the local variables and temporaries of the interrupted code.

The program is divided into contexts: 0 is the main program, n the n-th interrupt handler with
everything that it calls (a handler can interrupt another one: NMI during IRQ).

    * local variables of different contexts never share a slot (compiler_pipeline);
    * context n has its own temporaries __IRQn_TMP0, __IRQn_MATH0 … and its own copies of the
      runtime routines that work with them.  The code is generated with the usual names, which
      are then replaced (`rename`); ASM blocks stay as they are;
    * a routine that two contexts call exists only once.  It belongs to the handler, and the
      compiler warns, because an interrupt during such a call overwrites its variables.
"""

import re

from write_analysis import WriteAnalysis

TEMPS: tuple[str, ...] = ("MATH_STACK", "MATH0", "MATH1", "TMP0", "TMP1", "TMP2", "TMP3", "TMP4", "TMP5")
_TEMP_RE = re.compile(r"(?<![\w$])__((?:TMP\d+|MATH_STACK|MATH\d)(?![\w$]))")
_JSR_RE = re.compile(r"^(\s*JSR\s+)([A-Za-z_]\w*)")
_LABEL_RE = re.compile(r"^(?!__ZAP_)([A-Za-z_]\w*):")


# Name of a temporary or runtime routine in a context.
def context_name(n: int, name: str) -> str:
    """name: as in the main program."""
    return f"__IRQ{n}_{name.lstrip('_')}" if n else name


class InterruptContexts:
    """Which routine belongs to which context; names are in upper case."""

    def __init__(self, writes: WriteAnalysis, roots: set[str]) -> None:
        """roots: routines called from outside of all routines (MAIN, constructors, initializers).
        A handler is never called; a routine that installs it only mentions its name."""
        self.handlers: list[str] = [h for h in writes.handlers if h not in roots | writes.called]

        def reached(start: set[str]) -> set[str]:
            """The routines themselves and what they call, without handlers."""
            found, work = set(start), list(start)
            while work:
                for callee in writes.direct_calls.get(work.pop(), set()) - found - set(self.handlers):
                    found.add(callee)
                    work.append(callee)
            return found

        reach: list[set[str]] = [reached({h}) for h in self.handlers]
        self.of: dict[str, int] = {}                # routine → context
        for n, names in enumerate(reach, 1):
            for name in names:
                self.of.setdefault(name, n)
        main = reached({r for r in writes.direct_calls if r not in self.of} | roots)
        # routine → the other callers: 0 or the number of another handler
        self.shared: dict[str, int] = {}
        for name, n in self.of.items():
            others = [0] * (name in main) + [m for m, names in enumerate(reach, 1) if m != n and name in names]
            if others:
                self.shared[name] = others[0]

    # Context of a routine.
    def number(self, routine: str) -> int:
        """0 when there are no interrupt handlers."""
        return self.of.get(routine.upper(), 0)

    # Numbers of the contexts of all handlers.
    def numbers(self) -> range:
        """In the order of the handlers in the program."""
        return range(1, len(self.handlers) + 1)


# Replace the temporaries and the runtime routines in generated lines by those of a context.
def rename(lines: list[str], n: int, routines: set[str]) -> list[str]:
    """routines: labels of the routines of the program, everything else behind JSR belongs to the
    runtime.  ASM blocks of the user are not changed."""
    if not n:
        return lines
    result: list[str] = []
    in_asm = False
    for line in lines:
        stripped = line.strip()
        if stripped in ("; ASM_BLOCK_BEGIN", "; ASM_BLOCK_END"):
            in_asm = stripped.endswith("BEGIN")
        if not in_asm:
            line = _TEMP_RE.sub(lambda m: context_name(n, m.group(1)), line)
            call = _JSR_RE.match(line)
            if call and call.group(2).upper() not in routines:
                line = call.group(1) + context_name(n, call.group(2)) + line[call.end():]
        result.append(line)
    return result


# Labels of runtime routines defined in generated lines.
def defined_labels(lines: list[str]) -> set[str]:
    """Without the numbered labels, which are always unique."""
    return {m.group(1) for m in map(_LABEL_RE.match, lines) if m}


# Runtime routines of a context: every label gets the name of the context.
def rename_runtime(lines: list[str], n: int) -> list[str]:
    """lines: the code of complete routines."""
    labels = defined_labels(lines)
    if not n or not labels:
        return lines
    names = re.compile(rf"(?<![\w$])({'|'.join(map(re.escape, sorted(labels, key=len, reverse=True)))})(?![\w$])")
    return [line if line.lstrip().startswith(";") else
            names.sub(lambda m: context_name(n, m.group(1)), _TEMP_RE.sub(lambda m: context_name(n, m.group(1)), line))
            for line in lines]
