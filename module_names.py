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

from ast_nodes import (AsmBlock, CallExpr, CallStmt, Declaration, EnumDecl, Identifier, Program, RoutineDecl,
                       StructDef, TypeNode)
from ast_walker import all_names, transform_tree
from errors import SemanticError, internal_names



# Global identifiers of a program or of one file.
def _global_names(program: Program) -> Iterator[tuple[str, str, Any, bool]]:
    """(name in upper case, kind, node with the position, marked #NOEXPORT)."""
    for d in list(program.decls) + list(program.procs):
        if isinstance(d, Declaration):
            for x in d.declarators:
                yield x.name, 'variable', x, d.noexport
        elif isinstance(d, StructDef):
            yield d.name, 'union' if d.is_union else 'struct', d, d.noexport
        elif isinstance(d, (EnumDecl, RoutineDecl)):
            yield d.name, 'enum' if isinstance(d, EnumDecl) else d.kind, d, d.noexport


# A name must not be declared twice in the whole program.
def check_global_names(program: Program) -> None:
    """The error is reported at the later declaration; files are ordered as they are included."""
    files: list[str] = program.debug['file_order']
    order = {name: i for i, name in enumerate(files)}
    found = [(order.get(node.filename, len(order)), node.line, node.col, name, kind, node)
             for name, kind, node, _ in _global_names(program)]
    first: dict[str, str] = {}
    for *_, name, kind, node in sorted(found, key=lambda x: x[:3]):
        if name not in first:
            first[name] = kind
        else:
            raise SemanticError(f"{kind.capitalize()} '{node.name}' already defined" if first[name] == kind
                                else f"{kind.capitalize()} '{node.name}' conflicts with existing {first[name]}", node=node)


# A name that nobody uses, like the wanted one.
def new_name(wanted: str, taken: set[str]) -> str:
    """Numbered when it is taken; it is taken then."""
    name, n = wanted, 1
    while name in taken:
        n += 1
        name = f"{wanted}{n}"
    taken.add(name)
    return name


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
        taken |= all_names(m.program.decls, m.program.procs) | set(m.defined_symbols)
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
            names[name] = new_name(f"{name}__{module}", taken)
            internal_names[names[name]] = name
        if names:
            _rename_globals(m, names)


# Parameters and local variables of a routine.
def _local_nodes(routine) -> list:
    """Nodes with a name."""
    return list(routine.params) + [x for d in routine.locals for x in d.declarators]


# Change the names of global identifiers and every use of them in one file.
def _rename_globals(m, names: dict[str, str]) -> None:
    """names: upper case → internal name."""
    program = m.program
    label = re.compile(r'"[^"\n]*"|(?<![\w$@.])_(' + '|'.join(map(re.escape, names)) + r')(?!\w)', re.IGNORECASE)

    def asm(text: str) -> str:
        """Labels _NAME and _NAME$LOCAL in assembly; strings stay."""
        return label.sub(lambda x: '_' + names[x[1].upper()] if x[1] else x[0], text)

    def renamed(node, hidden: set[str]):
        """A tree with the new names; hidden: names that mean a parameter or a local variable there."""
        def fn(n):
            if isinstance(n, AsmBlock):
                text = asm(n.text)
                return replace(n, text=text) if text != n.text else None
            if isinstance(n, TypeNode):
                return replace(n, base=names[n.base]) if n.base in names else None
            if isinstance(n, (CallExpr, CallStmt)) or isinstance(n, Identifier) and n.name not in hidden:
                return replace(n, name=names[n.name]) if n.name in names else None
            return None
        return transform_tree(node, fn)

    def top(node):
        """One declaration or routine of the file."""
        if isinstance(node, RoutineDecl):
            hidden = {x.name for x in _local_nodes(node)}
            parts = {part: renamed(getattr(node, part), hidden) for part in ('locals', 'body')}
            parts |= {part: renamed(getattr(node, part), set()) for part in ('params', 'ret_type')}       # default values: global names
            node = replace(node, asm_body=asm(node.asm_body), **parts)
        else:
            node = renamed(node, set())
        if isinstance(node, Declaration):
            return replace(node, declarators=[replace(x, name=names.get(x.name, x.name)) for x in node.declarators])
        name: str = getattr(node, 'name', '')
        return replace(cast(Any, node), name=names[name]) if name in names else node

    program.decls = [top(d) for d in program.decls]
    program.procs = [top(p) for p in program.procs]
