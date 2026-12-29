
# The author of this software stands in solidarity with 🇺🇦 Ukraine. 
# We believe in a world where international borders are respected and human rights are upheld. 
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


"""write_analysis.py — which variables can statements change?

A loop may keep a value (the end of a FOR loop, the base of an address) only when nothing in the
loop changes it.  A variable is changed

  * by an assignment or as the variable of a FOR loop;
  * in a called routine: a global variable when the routine, or a routine that it calls, assigns
    it; a local variable only when the routine can call itself;
  * through a pointer or by POKE: only when the program uses the address of the variable (@name);
  * in an ASM block: every variable when the block is among the statements; in a called routine the
    variables that it mentions, and what a routine changes whose address the program uses (@name):
    an ASM block can call it (JMP (vector)); with a macro in the program that is every routine;
  * by an interrupt handler (a procedure with #INTERRUPT, or a routine that ends with RTI or jumps
    to the operating system, and what it calls): such a global variable is never considered
    unchanged.
"""

import re

from asm_flow import has_macro
from ast_nodes import AsmBlock, AssignStmt, CallExpr, CallStmt, ForStmt, Identifier, ReturnStmt
from ast_walker import (
    BUILTIN_CALLS, address_taken_names, asm_names, called_names, nodes, root_name, stmts_may_write, variable_names,
)
from symbols import GLOBAL_SCOPE, Symbol

_RTI_RE = re.compile(r"^\s*(?:@?\w+:)?\s*RTI\b", re.IGNORECASE | re.MULTILINE)
_JSR_RE = re.compile(r"^\s*(?:@?\w+:)?\s*JSR\s+_(\w+)", re.IGNORECASE | re.MULTILINE)
_JMP_RE = re.compile(r"^\s*(?:@?\w+:)?\s*(JMP)\s+([^\s;]+)", re.IGNORECASE | re.MULTILINE)      # (the instruction, its target)
_RTS_RE = re.compile(r"^\s*(?:@?\w+:)?\s*RTS\b", re.IGNORECASE | re.MULTILINE)
_LOCAL_JSR_RE = re.compile(r"^\s*(?:@?\w+:)?\s*JSR\s+(@?\w+|:[+-]+)", re.IGNORECASE | re.MULTILINE)


# Position of the first RTI in assembler text, or None.
def find_rti(text: str) -> int | None:
    """Comments do not count."""
    found = _RTI_RE.search(text)
    return found.end() - 3 if found else None


# Labels defined in assembler text.
def _asm_labels(text: str) -> set[str]:
    """Upper case."""
    return set(re.findall(r"^\s*(@?\w+):", text.upper(), re.MULTILINE))


# Places where the ASM blocks of one procedure leave it: (block, position, instruction).
def find_exits(blocks: list[str]) -> list[tuple[int, int, str]]:
    """JMP to something that is not a label in the blocks, and RTS when no block calls a subroutine
    inside of them (then the RTS can belong to the subroutine)."""
    labels: set[str] = set().union(*map(_asm_labels, blocks))
    subroutines = any(t[0] == ':' or t.upper() in labels for text in blocks for t in _LOCAL_JSR_RE.findall(text))
    found: list[tuple[int, int, str]] = []
    for n, text in enumerate(blocks):
        for m in _JMP_RE.finditer(text):
            if m[2][0] not in ':*' and m[2].upper() not in labels:
                found.append((n, m.start(1), f'JMP {m[2]}'))
        if not subroutines:
            found += [(n, m.end() - 3, 'RTS') for m in _RTS_RE.finditer(text)]
    return sorted(found)


# True when assembler text can be (a part of) an interrupt handler.
def is_handler(text: str) -> bool:
    """RTI, or JMP to something that is neither a routine (_NAME) nor a label in the text.  A reset
    routine that jumps to the start of the program is not one."""
    if find_rti(text) is not None:
        return True
    labels = {"GLOBAL_START"} | _asm_labels(text)
    return any(not m[2].startswith('_') and m[2].upper() not in labels for m in _JMP_RE.finditer(text))


# Local variables of a routine, also those added by the compiler (hidden loop pointers).
def all_locals(routine) -> list[Symbol]:
    """routine: an analyzed procedure or function; some symbols are there twice."""
    return [*routine.locals, *routine.symtab.local]


# The initial values of the local variables as assignments, in their order: they run in front of the body at every call.
def initial_assignments(routine) -> list[AssignStmt]:
    """Those that are not left out.  A static variable gets its value once, at the start of the program."""
    return [AssignStmt(Identifier(sym.name), sym.init) for sym in routine.locals if sym.init is not None and not sym.is_static]


class WriteAnalysis:
    """The whole program; enter() selects the routine whose statements are asked about."""

    def __init__(self, routines: list = [], global_symbols: list[Symbol] = []) -> None:
        self.recursive: set[str] = set()            # routines that may call themselves
        self.taken: set[str] = address_taken_names([sym.init for sym in global_symbols])      # global variables
        self.named_elsewhere: set[str] = set()      # ROUTINE$NAME: its local variables in ASM blocks of other routines
        self.unstable: set[str] = set()             # variables changed by interrupt handlers
        self.seen_by_handlers: set[str] = set()     # names that interrupt handlers mention
        self.names: dict[str, set[str]] = {}        # routine → global names that it mentions (with handlers)
        self.one_context: set[str] = set()          # global variables of one context, see interrupts.py
        self.writes: dict[str, set[str]] = {}       # routine → global variables it may change
        self.routine = ''
        self.taken_locals: set[str] = set()
        self.calls: dict[str, set[str]] = {}        # routine → all routines reached from it
        self.direct_calls: dict[str, set[str]] = {}
        self.handlers: list[str] = []               # routines that end like an interrupt handler, or have #INTERRUPT
        self.declared: set[str] = set()             # those with #INTERRUPT
        self.jsr: dict[str, set[str]] = {}          # routine → what its ASM blocks call with JSR
        self.with_asm: set[str] = set()             # routines that run an ASM block: it can call anything (a macro, a vector)
        self.called: set[str] = set()               # called by a statement or by JSR, not only mentioned
        self.called_from_anywhere: set[str] = set()     # routines whose address is used, and what they call
        calls, handlers = self.calls, self.handlers
        addressed: set[str] = set(self.taken)
        macro = False
        for r in routines:
            name = r.ast.name
            body = self._statements(r)
            addressed |= self._globals(address_taken_names(body, [sym.init for sym in r.locals]), r)
            self.writes[name] = self._globals(self._direct_writes(body), r)
            calls[name] = called_names(body)
            if r.ast.interrupt:
                handlers.append(name)
                self.declared.add(name)
            self.jsr[name] = set()
            mentioned: set[str] = set()
            for node in nodes(body):
                if isinstance(node, (CallExpr, CallStmt)):
                    self.called.add(node.name)
                elif isinstance(node, AsmBlock):
                    self.with_asm.add(name)
                    macro = macro or has_macro(node.text)
                    mentioned |= asm_names(node.text)
                    self.jsr[name].update(m.upper() for m in _JSR_RE.findall(node.text))
                    if is_handler(node.text) and name not in handlers:
                        handlers.append(name)
            self.called |= self.jsr[name]
            self.taken |= mentioned
            self.named_elsewhere |= {other for other in mentioned if not other.startswith(f"{name}$")}
            self.writes[name] |= mentioned
        self.taken |= addressed
        self.direct_calls = {name: {c for c in called if c in calls} for name, called in calls.items()}
        for name in calls:
            reached: set[str] = set()
            work = list(calls[name])
            while work:
                callee = work.pop()
                if callee in calls and callee not in reached:
                    reached.add(callee)
                    work += calls[callee]
            if name in reached:
                self.recursive.add(name)
            calls[name] = reached
        direct = {name: set(names) for name, names in self.writes.items()}
        for name, reached in calls.items():
            for callee in reached:
                self.writes[name] |= direct[callee]
        # (a handler with #INTERRUPT has its own context)
        self.called_from_anywhere = {c for name in addressed & set(calls) - self.declared for c in {name} | calls[name]}
        anywhere: set[str] = set().union(*(direct[name] for name in (direct if macro else self.called_from_anywhere)))
        self.with_asm |= {name for name, reached in calls.items() if not self.with_asm.isdisjoint(reached)}
        for name in self.with_asm:
            self.writes[name] |= anywhere
        in_handlers = {callee for name in handlers for callee in {name} | calls[name]}
        for r in routines if handlers else ():
            name = r.ast.name
            body = self._statements(r)
            self.names[name] = self._globals(variable_names(body), r).union(*map(asm_names, self._asm_texts(body)))
            if name in in_handlers:
                self.unstable |= self.writes[name]
                self.seen_by_handlers |= self.names[name]

    # Statements of a routine; one written completely in assembler is an ASM block.
    @staticmethod
    def _statements(routine) -> list:
        """The same for procedures and functions."""
        ast = routine.ast
        own = initial_assignments(routine) + ast.body        # (the initializers of locals run in front of the body)
        return own + [AsmBlock(ast.asm_body)] if ast.pure_asm else own

    # The names in a routine that mean something global.
    @staticmethod
    def _globals(names: set[str], routine) -> set[str]:
        """A local variable hides the global one of its name, except behind `::`."""
        return {name.removeprefix(GLOBAL_SCOPE) for name in names - {sym.name for sym in all_locals(routine)}}

    # Texts of the ASM blocks in statements.
    @staticmethod
    def _asm_texts(stmts: list) -> list[str]:
        """Nested statements, too."""
        return [node.text for node in nodes(stmts) if isinstance(node, AsmBlock)]

    # Variables assigned in statements.
    @staticmethod
    def _direct_writes(stmts: list) -> set[str]:
        """Including elements and fields of static objects."""
        targets = [node.lhs if isinstance(node, AssignStmt) else node.var for node in nodes(stmts) if isinstance(node, (AssignStmt, ForStmt))]
        return {name for target in targets if (name := root_name(target))}

    # Select the routine that the next questions are about.
    def enter(self, routine) -> None:
        """Its local variables whose address is used are reachable through pointers, those with #KEEP for unknown code, others by their name."""
        self.routine = routine.ast.name
        self.taken_locals = address_taken_names(routine.ast.body, [sym.init for sym in routine.locals])
        self.taken_locals |= {sym.name for sym in all_locals(routine) if sym.is_keep or f"{self.routine}${sym.name}" in self.named_elsewhere}

    # True when the statements may change a variable.
    def may_write(self, name: str, sym: Symbol, stmts: list, direct: bool = True) -> bool:
        """direct=False: not counting the assignments `name = …`.  The address of an array is used without @."""
        key = name.removeprefix(GLOBAL_SCOPE)
        if sym.proc_name:
            if f"{self.routine}${key}" in self.unstable & self.named_elsewhere:
                return True
            taken = sym.is_array or key in self.taken_locals
            in_calls = taken or self.routine in self.recursive
            return stmts_may_write(name, stmts, taken, lambda _callee: in_calls, direct)
        if key in self.unstable and key not in self.one_context:
            return True
        taken = sym.is_array or key in self.taken
        return stmts_may_write(name, stmts, taken,
                               lambda callee: taken or key in self.writes[callee],
                               direct)

    # True when nobody except the statements themselves can read a variable before they are finished.
    def is_private(self, name: str, sym: Symbol, stmts: list) -> bool:
        """A global variable can be read by every routine that is called, by an interrupt handler and by the caller after
        RETURN; a static local only by its own routine, also after RETURN; each also through its address.  A transient variable is like
        a local one.  Asked only for a variable
        that the statements do not change otherwise (no ASM block: it changes everything, see stmts_may_write)."""
        key = name.removeprefix(GLOBAL_SCOPE)
        by_others = key in self.taken_locals if sym.proc_name else key in self.taken or key in self.seen_by_handlers - self.one_context
        if by_others or sym.proc_name and not sym.is_static or sym.is_transient:
            return not by_others
        assert not self._asm_texts(stmts), "an ASM block changes the variable (may_write)"
        return not called_names(stmts) - BUILTIN_CALLS and not any(isinstance(node, ReturnStmt) for node in nodes(stmts))
