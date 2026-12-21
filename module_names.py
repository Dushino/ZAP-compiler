# The author of this software stands in solidarity with 🇺🇦 Ukraine.
# We believe in a world where international borders are respected and human rights are upheld.
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


"""module_names.py — global names: one name = one identifier, private names of modules.

A global name belongs to one enum, struct, union, variable, constant, procedure or function
(`check_global_names`).  A name marked #NOEXPORT in a .module file belongs to its module, so the same name
may mean something else in another file: `separate_private_names` gives it an internal name of its own
(STATE__DISK) in the module, in declarations, expressions, types, calls and ASM blocks (`_STATE`,
`_STATE$X`).  It works on the parsed files before they are merged; everything behind it sees different names.
Only names that exist more than once are changed.  Messages show the name of the source (errors.shown_names).
"""

import re
from dataclasses import replace
from typing import Any, Iterator, cast

from ast_nodes import (AsmBlock, CallExpr, CallStmt, Declaration, EnumDecl, FuncDecl, Identifier, Program, ProcDecl,
                       StructDef, TypeNode)
from ast_walker import transform_tree
from errors import SemanticError, internal_names

_KINDS = {EnumDecl: 'enum', ProcDecl: 'procedure', FuncDecl: 'function'}


# Global identifiers of a program or of one file.
def _global_names(program: Program) -> Iterator[tuple[str, str, Any, bool]]:
    """(name in upper case, kind, node with the position, marked #NOEXPORT)."""
    for d in list(program.decls) + list(program.procs):
        if isinstance(d, Declaration):
            for x in d.declarators:
                yield x.name.upper(), 'variable', x, d.noexport
        elif isinstance(d, StructDef):
            yield d.name.upper(), 'union' if d.is_union else 'struct', d, d.noexport
        elif type(d) in _KINDS:
            yield d.name.upper(), _KINDS[type(d)], d, d.noexport


# A name must not be declared twice in the whole program.
def check_global_names(program: Program) -> None:
    """The error is reported at the later declaration; files are ordered as they are included."""
    assert program.debug is not None                # (made by build_program())
    files: list[str] = program.debug['file_order']
    order = {name: i for i, name in enumerate(files)}
    found = [(order.get(node.filename, len(order)), node.line, node.col, name, kind, node)
             for name, kind, node, _ in _global_names(program)]
    first: dict[str, str] = {}
    for *_, name, kind, node in sorted(found, key=lambda x: x[:3]):
        if name not in first:
            first[name] = kind
        elif first[name] == kind and kind not in ('struct', 'union'):
            raise SemanticError(f"{kind.capitalize()} '{node.name}' already defined", node=node)
        elif not {first[name], kind} <= {'struct', 'union'}:        # two of these: StructRegistry.define()
            raise SemanticError(f"{kind.capitalize()} '{node.name}' conflicts with existing {first[name]}", node=node)


# Internal names for private names that exist in another file, too.
def separate_private_names(modules: list) -> None:
    """modules: ModuleInfo of every file in the order of the includes; their programs are changed.

    A public name is kept.  Without one the first module keeps its name, so the use of a hidden name in a
    third file is reported as before."""
    internal_names.clear()
    owners: dict[str, dict[str, bool]] = {}         # name → file: private?
    taken: set[str] = set()
    for m in modules:
        for name, _, _, noexport in _global_names(m.program):
            private = m.is_module and noexport and owners.get(name, {}).get(m.filepath, True)
            owners.setdefault(name, {})[m.filepath] = private
        taken |= {d.name.upper() for r in m.program.procs if isinstance(r, (ProcDecl, FuncDecl)) for d in _local_nodes(r)}
        taken |= {s.upper() for s in m.defined_symbols}
    taken |= owners.keys()
    renames: dict[str, dict[str, str]] = {}         # file → name: internal name
    for name, files in owners.items():
        private = [f for f, p in files.items() if p]
        # (a file that is alone with its name, or the first of only private ones, keeps it)
        for f in private if len(private) < len(files) else private[1:]:
            renames.setdefault(f, {})[name] = ''
    for m in modules:
        names = renames.get(m.filepath, {})
        module = re.sub(r'\W', '_', m.module_name or '', flags=re.ASCII).upper()
        for name in names:
            new, n = f"{name}__{module}", 1
            while new in taken:
                n += 1
                new = f"{name}__{module}{n}"
            taken.add(new)
            names[name] = new
            internal_names[new] = name
        if names:
            _rename_globals(m, names)


# Parameters and local variables of a routine.
def _local_nodes(routine) -> list:
    """Nodes with a name."""
    return list(routine.params) + [x for d in routine.locals for x in d.declarators]


# Change the names of global identifiers and every use of them in one file.
def _rename_globals(m, names: dict[str, str]) -> None:
    """names: upper case → internal name.  The debug maps of the file follow."""
    program, debug = m.program, m.program.debug
    label = re.compile(r'"[^"\n]*"|(?<![\w$@.])_(' + '|'.join(map(re.escape, names)) + r')(?!\w)', re.IGNORECASE)

    def asm(text: str) -> str:
        """Labels _NAME and _NAME$LOCAL in assembly; strings stay."""
        return label.sub(lambda x: '_' + names[x[1].upper()] if x[1] else x[0], text)

    def renamed(node, hidden: set[str], moved: list):
        """A tree with the new names; hidden: names that mean a parameter or a local variable there."""
        def fn(n):
            if isinstance(n, AsmBlock):
                text = asm(n.text)
                return replace(n, text=text) if text != n.text else None
            if isinstance(n, TypeNode):
                return replace(n, base=names[n.base.upper()]) if n.base.upper() in names else None
            if isinstance(n, (CallExpr, CallStmt)) or isinstance(n, Identifier) and n.name.upper() not in hidden:
                return replace(n, name=names[n.name.upper()]) if n.name.upper() in names else None
            return None
        return transform_tree(node, fn, moved)

    def top(node, moved: list):
        """One declaration or routine of the file."""
        if isinstance(node, (ProcDecl, FuncDecl)):
            hidden = {x.name.upper() for x in _local_nodes(node)}
            parts = {part: renamed(getattr(node, part), hidden, moved) for part in ('locals', 'body')}
            parts['params'] = renamed(node.params, set(), moved)        # default values: global names
            if isinstance(node, FuncDecl):
                parts['ret_type'] = renamed(node.ret_type, set(), moved)
            node = replace(node, asm_body=asm(node.asm_body), **parts)
        else:
            node = renamed(node, set(), moved)
        if isinstance(node, Declaration):
            return replace(node, declarators=[replace(x, name=names.get(x.name.upper(), x.name)) for x in node.declarators])
        name: str = getattr(node, 'name', '').upper()
        return replace(cast(Any, node), name=names[name]) if name in names else node

    moved: list[tuple[Any, Any]] = []
    program.decls = [top(d, moved) for d in program.decls]
    program.procs = [top(p, moved) for p in program.procs]
    m.declarations, m.top_level_items = program.decls, list(program.procs)
    m.procedures = [p for p in program.procs if isinstance(p, ProcDecl)]
    m.functions = [p for p in program.procs if isinstance(p, FuncDecl)]

    stmt_src: dict = debug['stmt_src']
    for new, info in [(new, stmt_src.pop(id(old))) for old, new in moved if id(old) in stmt_src]:
        stmt_src[id(new)] = info
    for key in ('global_decl_src', 'proc_src', 'local_decl_src'):
        debug[key] = {_renamed_key(k, names): v for k, v in debug[key].items()}


# Key of a debug map: a global name, or (routine, local variable).
def _renamed_key(key, names: dict[str, str]):
    """The same key when its global name does not change."""
    if isinstance(key, tuple):
        return (names.get(key[0].upper(), key[0]), *key[1:])
    return names.get(key.upper(), key)
