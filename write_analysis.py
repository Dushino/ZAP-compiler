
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
    an ASM block can call it (JMP (vector));
  * by an interrupt handler (a procedure with #INTERRUPT, or a routine that ends with RTI or jumps
    to the operating system, and what it calls): such a global variable is never considered
    unchanged.
"""

import re

from ast_nodes import AsmBlock, AssignStmt, FieldAccess, ForStmt, Identifier, ReturnStmt, SubscriptExpr
from ast_walker import (
    BUILTIN_CALLS, address_taken_names, asm_names, initializer_statements, stmt_bodies, stmts_may_write, walk_stmt,
)
from symbols import Symbol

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


class WriteAnalysis:
    """The whole program; enter() selects the routine whose statements are asked about."""

    def __init__(self, routines: list = [], global_symbols: list[Symbol] = []) -> None:
        self.recursive: set[str] = set()            # routines that may call themselves
        self.taken: set[str] = address_taken_names([], global_symbols)      # global variables
        self.unstable: set[str] = set()             # global variables changed by interrupt handlers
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
        self.called: set[str] = set()               # called by a statement or by JSR, not only mentioned
        self.called_from_anywhere: set[str] = set()     # routines whose address is used, and what they call
        calls, handlers = self.calls, self.handlers
        addressed: set[str] = set(self.taken)
        with_asm: set[str] = set()
        for r in routines:
            name = r.ast.name.upper()
            body = self._statements(r)
            local = {sym.name.upper() for sym in all_locals(r)}
            addressed |= address_taken_names(body, r.locals) - local
            self.writes[name] = self._direct_writes(body) - local
            calls[name] = self._calls(body)
            if getattr(r.ast, 'interrupt', False):
                handlers.append(name)
                self.declared.add(name)
            self.jsr[name] = set()
            mentioned: set[str] = set()
            for st in body:
                walk_stmt(st, on_call_stmt=lambda n: self.called.add(n.name.upper()),
                          on_call_expr=lambda n: self.called.add(n.name.upper()))
            for text in self._asm_texts(body):
                with_asm.add(name)
                mentioned |= asm_names(text)
                self.jsr[name].update(m.upper() for m in _JSR_RE.findall(text))
                if is_handler(text) and name not in handlers:
                    handlers.append(name)
            self.called |= self.jsr[name]
            self.taken |= mentioned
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
        anywhere: set[str] = set().union(*(direct[name] for name in self.called_from_anywhere))
        for name, reached in calls.items():
            if not with_asm.isdisjoint({name} | reached):
                self.writes[name] |= anywhere
        in_handlers = {callee for name in handlers for callee in {name} | calls[name]}
        for r in routines if handlers else ():
            name = r.ast.name.upper()
            local = {sym.name.upper() for sym in all_locals(r)}
            self.names[name] = self._names(self._statements(r)) - local
            if name in in_handlers:
                self.unstable |= self.writes[name]
                self.seen_by_handlers |= self.names[name]

    # Statements of a routine; one written completely in assembler is an ASM block.
    @staticmethod
    def _statements(routine) -> list:
        """The same for procedures and functions."""
        ast = routine.ast
        own = initializer_statements(ast.locals) + ast.body        # (the initializers of locals run in front of the body)
        return own + [AsmBlock(ast.asm_body)] if ast.pure_asm else own

    # Names of the routines called in statements, also from ASM blocks.
    @staticmethod
    def _calls(stmts: list) -> set[str]:
        """Upper case; other names from ASM blocks do no harm."""
        names: set[str] = set()
        for st in stmts:
            walk_stmt(st, on_call_stmt=lambda n: names.add(n.name.upper()), on_asm=names.update,
                      on_call_expr=lambda n: names.add(n.name.upper()))
        return names

    # Names of variables in statements, also in their ASM blocks.
    @staticmethod
    def _names(stmts: list) -> set[str]:
        """Upper case, read and written ones."""
        names: set[str] = set()
        for st in stmts:
            walk_stmt(st, on_asm=names.update, on_identifier=lambda e: names.add(e.name.upper().lstrip(':')))
        return names

    # True when a RETURN is among the statements.
    def _has_return(self, stmts: list) -> bool:
        """Nested statements, too."""
        return any(isinstance(st, ReturnStmt) or any(map(self._has_return, stmt_bodies(st))) for st in stmts)

    # Texts of the ASM blocks in statements.
    def _asm_texts(self, stmts: list) -> list[str]:
        """Nested statements, too."""
        texts = [st.text for st in stmts if isinstance(st, AsmBlock)]
        for st in stmts:
            for body in stmt_bodies(st):
                texts += self._asm_texts(body)
        return texts

    # Variables assigned in statements.
    def _direct_writes(self, stmts: list) -> set[str]:
        """Including elements and fields of static objects."""
        names: set[str] = set()
        for st in stmts:
            target = st.lhs if isinstance(st, AssignStmt) else st.var if isinstance(st, ForStmt) else None
            while isinstance(target, (SubscriptExpr, FieldAccess)):
                target = target.array if isinstance(target, SubscriptExpr) else target.object
            if isinstance(target, Identifier):
                names.add(target.name.upper().lstrip(':'))
            for body in stmt_bodies(st):
                names |= self._direct_writes(body)
        return names

    # Select the routine that the next questions are about.
    def enter(self, routine) -> None:
        """Its local variables whose address is used are reachable through pointers."""
        self.routine = routine.ast.name.upper()
        self.taken_locals = address_taken_names(routine.ast.body, routine.locals)

    # True when the statements may change a variable.
    def may_write(self, name: str, sym: Symbol, stmts: list, direct: bool = True, parts: bool = False) -> bool:
        """direct=False: not counting the assignments `name = …`.
        parts: elements of an array or fields of a struct, whose address is used without @."""
        key = name.upper()
        if sym.proc_name:
            taken = parts or key in self.taken_locals
            in_calls = taken or self.routine in self.recursive
            return stmts_may_write(name, stmts, taken, lambda _callee: in_calls, direct)
        if key in self.unstable and key not in self.one_context:
            return True
        taken = parts or key in self.taken
        return stmts_may_write(name, stmts, taken,
                               lambda callee: taken or key in self.writes[callee.upper()],
                               direct)

    # True when nobody except the statements themselves can read a variable before they are finished.
    def is_private(self, name: str, sym: Symbol, stmts: list) -> bool:
        """A global variable can be read by every routine that is called, by an interrupt handler and by the caller after
        RETURN; a static local only by its own routine, also after RETURN.  Asked only for a variable that the statements do
        not change otherwise (no ASM block: it changes everything, see stmts_may_write)."""
        key = name.upper().lstrip(':')
        if sym.proc_name and not sym.is_static:
            return key not in self.taken_locals
        if key in self.taken or key in self.seen_by_handlers - self.one_context:
            return False
        calls: list = []
        asm: list = []
        for st in stmts:
            walk_stmt(st, on_call_stmt=calls.append, on_call_expr=calls.append, on_asm=asm.append)
        assert not asm, "an ASM block changes the variable (may_write)"
        return not any(n.name.upper() not in BUILTIN_CALLS for n in calls) and not self._has_return(stmts)
