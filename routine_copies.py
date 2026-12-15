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
from dataclasses import fields, is_dataclass, replace
from typing import Any, Callable

from ast_nodes import AsmBlock, CallExpr, CallStmt, FuncDecl, Identifier, ProcDecl, UnaryExpr, UnOp
from ast_walker import asm_names, walk_expr, walk_stmt
from errors import SemanticError

# a label or an equate at the start of a line of an ASM block (cheap local labels @x are allowed)
_DEFINITION_RE = re.compile(r'^\s*([A-Za-z_]\w*)\s*(?::|=|\.set\b)', re.IGNORECASE)


# Make the copies and redirect the calls of the handlers; the program and its debug maps are changed.
def make_routine_copies(program) -> None:
    """Nothing happens without a routine with #COPY and an interrupt handler."""
    routines = [p for p in program.procs if isinstance(p, (ProcDecl, FuncDecl))]
    if not any(r.copy for r in routines) or not any(getattr(r, 'interrupt', False) for r in routines):
        return
    debug: dict = getattr(program, 'debug', None) or {}
    made: dict[tuple[str, str], str] = {}              # (routine, handler) → name of the copy
    while True:
        by_name = {r.name.upper(): r for r in program.procs if isinstance(r, (ProcDecl, FuncDecl))}
        addressed: set[str] = set()
        calls = {name: _called(r, addressed) & by_name.keys() for name, r in by_name.items()}
        handlers = [name for name, r in by_name.items() if getattr(r, 'interrupt', False)]
        reach = {h: _reach({h}, calls) for h in handlers}
        main = _reach(_main_roots(by_name, calls, handlers, program) | (addressed & by_name.keys()) - set(handlers), calls)
        changed = False
        for h in handlers:
            others = main.union(*(reach[o] for o in handlers if o != h))
            # code that runs only for h: what only h reaches, and the copies made for it
            mine = {n for n in reach[h] if n not in others} | {made[k].upper() for k in made if k[1] == h}
            renames: dict[str, str] = {}
            for name in sorted(set().union(*(calls[x] for x in mine)) & others):
                original = by_name[name]
                if not original.copy or _owner(name, main, handlers, reach) == h:
                    continue
                if (name, h) not in made:
                    made[(name, h)] = _new_name(f"{original.name}__{by_name[h].name}", by_name)
                    program.procs.append(_copy_routine(original, made[(name, h)], by_name[h].name, debug))
                    by_name[made[(name, h)].upper()] = program.procs[-1]
                renames[name] = made[(name, h)]
            for i, p in enumerate(program.procs):
                if renames and isinstance(p, (ProcDecl, FuncDecl)) and p.name.upper() in mine:
                    new = _rename_calls(p, renames, debug)
                    if new is not p:
                        program.procs[i] = new
                        changed = True
        if not changed:
            return


# Names of the routines that a routine calls (upper case); addressed collects those whose address it uses.
def _called(r, addressed: set[str] | None = None) -> set[str]:
    """ASM blocks count with every name they mention."""
    names: set[str] = set()
    on_asm: Callable = names.update
    if r.pure_asm:
        on_asm(asm_names(r.asm_body))

    def on_unary(e) -> None:
        """@routine: called from wherever its address goes (an interrupt vector: by the processor)."""
        if e.op == UnOp.ADDROF and isinstance(e.expr, Identifier) and addressed is not None:
            addressed.add(e.expr.name.upper())
    for st in r.body:
        walk_stmt(st, on_call_stmt=lambda n: names.add(n.name.upper()), on_call_expr=lambda n: names.add(n.name.upper()),
                  on_unary_expr=on_unary, on_asm=on_asm)
    for d in r.locals:
        for decl in getattr(d, 'declarators', []):
            init = getattr(decl, 'init', None)
            if init is not None and hasattr(init, 'expr'):
                walk_expr(init.expr, on_call_expr=lambda n: names.add(n.name.upper()))
    return names


# Routines that the main program starts from: MAIN, constructors and every routine that nobody calls.
def _main_roots(by_name: dict, calls: dict, handlers: list[str], program) -> set[str]:
    """A routine that no routine calls can be called from outside (a module, an address)."""
    called = set().union(*calls.values()) if calls else set()
    roots = {n for n in by_name if n not in called and n not in handlers}
    roots |= {"MAIN"} | {str(c).upper() for c in getattr(program, 'constructors', None) or []}
    return roots & by_name.keys()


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


# A name that no routine has yet.
def _new_name(wanted: str, by_name: dict) -> str:
    """Numbered when it is taken."""
    name, n = wanted, 1
    while name.upper() in by_name:
        n += 1
        name = f"{wanted}{n}"
    return name


# The copy of a routine under a new name; ASM blocks refer to its own variables.
def _copy_routine(r, name: str, handler: str, debug: dict):
    """An ASM block that defines a label or an equate is an error."""
    texts = ([r.asm_body] if r.pure_asm else []) + [b.text for b in _asm_blocks(r.body)]
    for text in texts:
        for line in text.splitlines():
            m = _DEFINITION_RE.match(line.split(';', 1)[0])
            if m:
                raise SemanticError(f"'{r.name}' cannot be copied for the interrupt handler '{handler}' (#COPY): "
                                    f"its ASM block defines '{m.group(1)}'", node=r)
    memo: dict[int, Any] = {}
    body, locals_, params = (copy.deepcopy(part, memo) for part in (r.body, r.locals, r.params))
    old, new = re.escape(f"_{r.name.upper()}$"), f"_{name.upper()}$"

    def own_names(node):
        """ASM blocks: `_NAME$x` → `_COPY$x`."""
        if isinstance(node, AsmBlock):
            return replace(node, text=re.sub(old, lambda m: new, node.text, flags=re.IGNORECASE))
        return None
    body = _transform(body, own_names, [])
    asm_body = re.sub(old, lambda m: new, r.asm_body, flags=re.IGNORECASE) if r.pure_asm else r.asm_body
    stmt_src: dict = debug.get('stmt_src') or {}
    for key, value in list(stmt_src.items()):
        if key in memo:
            stmt_src[id(memo[key])] = value
    proc_src: dict = debug.get('proc_src') or {}
    if r.name in proc_src:
        proc_src[name] = proc_src[r.name]
    return replace(r, name=name, body=body, locals=locals_, params=params, asm_body=asm_body, copy=False,
                   keep=False, export=False, noexport=True)


# ASM blocks among the statements, nested ones, too.
def _asm_blocks(stmts: list) -> list[AsmBlock]:
    """In the order of the source."""
    found: list[AsmBlock] = []
    _transform(stmts, lambda n: found.append(n) if isinstance(n, AsmBlock) else None, [])
    return found


# A routine whose calls go to other routines: name → new name.
def _rename_calls(r, renames: dict[str, str], debug: dict):
    """The same object when nothing changes; the source lines of changed statements move with them."""
    def call(node):
        """CallStmt and CallExpr."""
        if isinstance(node, (CallStmt, CallExpr)) and node.name.upper() in renames:
            return replace(node, name=renames[node.name.upper()])
        return None
    moved: list[tuple[Any, Any]] = []
    body = _transform(r.body, call, moved)
    locals_ = _transform(r.locals, call, moved)
    if body is r.body and locals_ is r.locals:
        return r
    stmt_src: dict = debug.get('stmt_src') or {}
    for old, new in moved:
        if id(old) in stmt_src:
            stmt_src[id(new)] = stmt_src[id(old)]
    return replace(r, body=body, locals=locals_)


# Rebuild a tree of dataclasses and lists from the bottom: fn(node) gives a replacement or None.
def _transform(node, fn: Callable, moved: list):
    """Unchanged parts stay the same objects; moved collects (old, new) of the rebuilt nodes."""
    if isinstance(node, list):
        new_list = [_transform(x, fn, moved) for x in node]
        return node if all(a is b for a, b in zip(new_list, node)) else new_list
    if isinstance(node, tuple):
        new_tuple = tuple(_transform(x, fn, moved) for x in node)
        return node if all(a is b for a, b in zip(new_tuple, node)) else new_tuple
    if not is_dataclass(node) or isinstance(node, type):
        return node
    changes = {}
    for f in fields(node):
        if not f.init:
            continue
        value = getattr(node, f.name)
        new_value = _transform(value, fn, moved)
        if new_value is not value:
            changes[f.name] = new_value
    new = replace(node, **changes) if changes else node
    result = fn(new)
    if result is not None:
        new = result
    if new is not node:
        moved.append((node, new))
    return new
