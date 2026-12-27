# The author of this software stands in solidarity with 🇺🇦 Ukraine.
# We believe in a world where international borders are respected and human rights are upheld.
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


"""routine_copies.py — #COPY: own copies of a routine for interrupt handlers.

A routine with #COPY that an interrupt handler calls and that the main program (or another handler)
calls, too, gets a copy for the handler: NAME__HANDLER, with its own parameters, local variables and
(as code of the handler) temporaries.  The calls are redirected in the code that runs only for that
handler: the handler itself, routines that only it reaches, and the copies.  A call through a shared
routine without #COPY keeps the original, and the warning about it stays.

The pass works on the merged program before the semantic analysis; everything behind it sees the
copies as ordinary routines.  In ASM blocks of a copy `_NAME$` (its variables) becomes `_COPY$`; a
label or an equate defined there would exist twice, so such a routine cannot be copied.
"""

import copy
import re
from dataclasses import replace
from typing import Any, Callable

from ast_nodes import AsmBlock, CallExpr, CallStmt, Identifier, RoutineDecl, UnaryExpr, UnOp
from ast_walker import address_taken_names, all_names, asm_names, called_names, initializer_statements, nodes, transform_tree
from errors import SemanticError
from module_names import new_name

# a label or an equate at the start of a line of an ASM block (cheap local labels @x are allowed)
_DEFINITION_RE = re.compile(r'^\s*([A-Za-z_]\w*)\s*(?::|=|\.set\b)', re.IGNORECASE)


# Make the copies and redirect the calls of the handlers; the program is changed.
def make_routine_copies(program) -> None:
    """The copies come behind all routines."""
    routines: dict[str, RoutineDecl] = {p.name: p for p in program.procs if isinstance(p, RoutineDecl)}
    handlers = [name for name, r in routines.items() if r.interrupt]
    made: dict[tuple[str, str], str] = {}              # (routine, handler) → name of the copy
    taken: set[str] = all_names(program.decls, program.procs)
    changed = True
    while changed:
        changed = False
        addressed: set[str] = set()
        calls = {name: _called(r, addressed) & routines.keys() for name, r in routines.items()}
        reach = {h: _reach({h}, calls) for h in handlers}
        main = _reach(_main_roots(calls, handlers, program) | (addressed & routines.keys()) - set(handlers), calls)
        for h in handlers:
            others = main.union(*(reach[o] for o in handlers if o != h))
            mine = reach[h] - others                    # code that runs only for h, also the copies made for it
            renames: dict[str, str] = {}
            for name in sorted(set().union(*(calls[x] for x in mine)) & others):
                if not routines[name].copy or _owner(name, main, handlers, reach) == h:
                    continue
                if (name, h) not in made:
                    made[name, h] = new_name(f"{name}__{h}", taken)
                    routines[made[name, h]] = _copy_routine(routines[name], made[name, h], h)
                renames[name] = made[name, h]
            for name in mine:
                new = _rename_calls(routines[name], renames)
                changed |= new is not routines[name]    # (a call in an ASM block goes to the original)
                routines[name] = new
    program.procs = [routines.pop(p.name) if isinstance(p, RoutineDecl) else p for p in program.procs] + [*routines.values()]


# Names of the routines that a routine calls (upper case); addressed collects those whose address it uses.
def _called(r, addressed: set[str] | None = None) -> set[str]:
    """ASM blocks count with every name they mention."""
    trees = initializer_statements(r.locals) + r.body           # (the initializers of locals run at every call)
    if addressed is not None:
        addressed |= address_taken_names(trees)                 # called from wherever the address goes (a vector: by the processor)
    return called_names(trees) | (asm_names(r.asm_body) if r.pure_asm else set())


# Routines that the main program starts from: MAIN, constructors and every routine that nobody calls.
def _main_roots(calls: dict[str, set[str]], handlers: list[str], program) -> set[str]:
    """A routine that no routine calls can be called from outside (a module, an address)."""
    called = set(handlers).union(*calls.values())
    return {n for n in calls if n not in called or n in ("MAIN", *program.constructors)}


# Routines reachable from the given ones (including them).
def _reach(start: set[str], calls: dict[str, set[str]]) -> set[str]:
    """Through the calls."""
    seen, work = set(start), list(start)
    while work:
        for n in calls.get(work.pop(), ()):
            if n not in seen:
                seen.add(n)
                work.append(n)
    return seen


# The context that keeps the original routine: the main program, else the first handler.
def _owner(name: str, main: set[str], handlers: list[str], reach: dict[str, set[str]]) -> str:
    """'' for the main program."""
    if name in main:
        return ''
    return next(h for h in handlers if name in reach[h])


# The copy of a routine under a new name; ASM blocks refer to its own variables.
def _copy_routine(r, name: str, handler: str):
    """An ASM block that defines a label or an equate is an error."""
    for text in [r.asm_body, *(b.text for b in _asm_blocks(r.body))]:
        for line in text.splitlines():
            m = _DEFINITION_RE.match(line.partition(';')[0])
            if m:
                raise SemanticError(f"'{r.name}' cannot be copied for the interrupt handler '{handler}' (#COPY): "
                                    f"its ASM block defines '{m.group(1)}'", node=r)
    body, locals_, params = copy.deepcopy((r.body, r.locals, r.params))
    old, new = re.escape(f"_{r.name}$"), f"_{name}$"

    def own_names(node):
        """ASM blocks: `_NAME$x` → `_COPY$x`."""
        if isinstance(node, AsmBlock):
            return replace(node, text=re.sub(old, lambda m: new, node.text, flags=re.IGNORECASE))
        return None
    body = transform_tree(body, own_names)
    asm_body = re.sub(old, lambda m: new, r.asm_body, flags=re.IGNORECASE)
    return replace(r, name=name, body=body, locals=locals_, params=params, asm_body=asm_body, keep=False, export=False)


# ASM blocks among the statements, nested ones, too.
def _asm_blocks(stmts: list) -> list[AsmBlock]:
    """In the order of the source."""
    return [node for node in nodes(stmts) if isinstance(node, AsmBlock)]


# A routine whose calls go to other routines: name → new name.
def _rename_calls(r, renames: dict[str, str]):
    """The same object when nothing changes."""
    def call(node):
        """CallStmt and CallExpr."""
        if isinstance(node, (CallStmt, CallExpr)) and node.name in renames:
            return replace(node, name=renames[node.name])
        return None
    body = transform_tree(r.body, call)
    locals_ = transform_tree(r.locals, call)
    if body is r.body and locals_ is r.locals:
        return r
    return replace(r, body=body, locals=locals_)
