
# The author of this software stands in solidarity with 🇺🇦 Ukraine. 
# We believe in a world where international borders are respected and human rights are upheld. 
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


"""interrupts.py — code that runs in interrupts has its own memory.

An interrupt can come between any two instructions of the main program.  What the handler calls
must therefore not write into the local variables and temporaries of the interrupted code.

The program is divided into contexts: 0 is the main program, n the n-th interrupt handler with
everything that it calls (a handler can interrupt another one: NMI during IRQ).  A handler is a
procedure with #INTERRUPT, or a routine that ends with RTI or jumps to the operating system and
that nobody calls.

    * local variables of different contexts never share a slot (compiler_pipeline);
    * context n has its own temporaries __IRQn_TMP0, __IRQn_MATH0 … and its own copies of the
      runtime routines that work with them.  The code is generated with the usual names, which
      are then replaced (`rename`); ASM blocks stay as they are;
    * a routine that two contexts call exists only once.  It belongs to the handler, and the
      compiler warns, because an interrupt during such a call overwrites its variables.
"""

import re
from typing import Iterable

from asm_flow import Code, Routines
from asm_model import Resolver, use_def
from write_analysis import WriteAnalysis, all_locals

# Temporaries of the generated code: name → bytes.  A program gets only those that it uses, and only as
# much of MATH_STACK as it needs (CodeGen._detect_temp_usage).
TEMPS: dict[str, int] = {"MATH_STACK": 32, "MATH0": 4, "MATH1": 4, "TMP0": 2, "TMP1": 2, "TMP2": 2, "TMP3": 2, "TMP4": 2, "TMP5": 2}
_TEMP_RE = re.compile(r"(?<![\w$])__((?:TMP\d+|MATH_STACK|MATH\d)(?![\w$]))")
_JSR_RE = re.compile(r"^(\s*JSR\s+)([A-Za-z_]\w*)")
_LABEL_RE = re.compile(r"^(?!__ZAP_)([A-Za-z_]\w*):")
# Comments behind the instructions that save and restore registers in a procedure with #INTERRUPT
_SAVE, _RESTORE = "; save registers", "; restore registers"


# Registers that a handler has to save: those changed by its generated body.
def changed_registers(body: list[str], routines: Routines | None = None) -> set[str]:
    """A subset of A, X, Y; 'D' when the body needs the binary mode (ADC, SBC, calls).  Everything
    when it contains what is not an instruction (a macro, data) or calls an unknown routine.
    routines: what the routines of the finished program do."""
    lines: list[str | None] = [part for element in body for part in element.split("\n")]
    changed: set[str] = set()
    for kind, ins in Code(lines, Resolver([line or "" for line in lines], set())).full:
        if kind == "barrier":
            return set("AXYD")
        if kind != "ins":
            continue
        if ins.op == "JSR":
            callee = routines.by_name.get(ins.target) if routines else None
            changed |= {"D"} | (set("AXY") - callee.keeps if callee else set("AXY"))
        else:
            changed |= use_def(ins)[1] & set("AXY") | ({"D"} if ins.op in ("ADC", "SBC") else set())
    return changed


# Code that saves and restores registers in an interrupt handler.
def save_and_restore(changed: set[str], is_65c02: bool) -> tuple[list[str], list[str]]:
    """changed: see changed_registers().  The 65C02 clears the decimal mode itself, the 6502 does
    not.  The flags are saved by the processor and restored by RTI."""
    saved = [r for r in "AXY" if r in changed]
    if is_65c02:
        save, restore = [f"PH{r}" for r in saved], [f"PL{r}" for r in reversed(saved)]
    else:
        if saved and saved[0] != "A":
            saved.insert(0, "A")            # X and Y go through A
        save, restore = [], []
        for r in saved:
            save += ["PHA"] if r == "A" else [f"T{r}A", "PHA"]
            restore = (["PLA"] if r == "A" else ["PLA", f"TA{r}"]) + restore
        save += ["CLD"] * ("D" in changed)
    return [f"\t{op}\t{_SAVE}" for op in save], [f"\t{op}\t{_RESTORE}" for op in restore]


# After the optimisation: save only the registers that the finished handlers still change.
def save_fewer_registers(code: list[str], handlers: set[str], is_65c02: bool) -> list[str]:
    """handlers: labels of the procedures with #INTERRUPT.  An instruction of save_and_restore() is
    recognised by its comment."""
    lines: list[str] = [part for element in code for part in element.split("\n")]
    routines = Routines(Code([*lines], Resolver(lines, set())))
    for label in handlers:
        start = lines.index(f"{label}:") if f"{label}:" in lines else len(lines)
        end = next((i for i in range(start, len(lines)) if lines[i].strip().upper() == "RTI"), start)
        saves = [i for i in range(start, end) if lines[i].endswith(_SAVE)]
        restores = [i for i in range(start, end) if lines[i].endswith(_RESTORE)]
        if not saves or not restores:
            continue
        marked = {*saves, *restores}
        body = [lines[i] for i in range(start, end) if i not in marked]
        save, restore = save_and_restore(changed_registers(body, routines), is_65c02)
        lines[start:end] = [line for i in range(start, end) for line in
                            (save if i == saves[0] else restore if i == restores[0] else [] if i in marked else [lines[i]])]
    return lines


# Name of a temporary or runtime routine in a context.
def context_name(n: int, name: str) -> str:
    """name: as in the main program."""
    return f"__IRQ{n}_{name.lstrip('_')}" if n else name


class InterruptContexts:
    """Which routine belongs to which context; names are in upper case."""

    def __init__(self, writes: WriteAnalysis, roots: set[str]) -> None:
        """roots: routines called from outside of all routines (MAIN, constructors, initializers).
        A handler is never called; a routine that installs it only mentions its name."""
        self.handlers: list[str] = [h for h in writes.handlers if h in writes.declared or h not in roots | writes.called]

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
        # global variables that only one context mentions: for its code they are like any other variable
        users: dict[str, set[int]] = {}
        for routine, names in writes.names.items():
            for name in names:
                users.setdefault(name, set()).update({self.number(routine), self.shared.get(routine, self.number(routine))})
        writes.one_context = {name for name, contexts in users.items() if len(contexts) == 1}

    # Labels of the variables that only one context uses: global ones, local ones and temporaries.
    def private_labels(self, writes: WriteAnalysis, routines: list, global_symbols: Iterable) -> tuple[set[str], set[str]]:
        """(all of them, those that lose their value at the end of the routine).  routines: analyzed
        procedures and functions.  A local variable can share its place with others."""
        mentioned: set[str] = set().union(*writes.names.values())
        own, common = [], set()
        for r in routines:
            name = r.ast.name.upper()
            for sym in all_locals(r):
                if name in self.shared or f"{name}${sym.name.upper()}" in mentioned:
                    common.add(sym.shared_slot)
                else:
                    own.append(sym)
        own = [sym for sym in own if sym.shared_slot is None or sym.shared_slot not in common]
        kept = {sym.asm_name() for sym in own if sym.is_static}
        kept |= {sym.asm_name() for sym in global_symbols if sym.name.upper() in writes.one_context}
        alone = set(self.numbers()) - {self.of[name] for name in self.shared}
        lost = {sym.asm_name() for sym in own if not sym.is_static} | {context_name(n, name) for n in alone for name in TEMPS}
        return kept | lost, lost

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
