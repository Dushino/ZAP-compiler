
# The author of this software stands in solidarity with 🇺🇦 Ukraine. 
# We believe in a world where international borders are respected and human rights are upheld. 
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


"""The files of a program: .include and .module, constructors, exported names."""

import codecs
import os
import re
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from typing import NoReturn
from parser import Parser
from ast_nodes import (
    Declaration, EnumDecl, ErrorDirective, IncbinDirective, InfoDirective, Program, RoutineDecl, StructDef, WarningDirective,
)
from preprocessor import Preprocessor, SourceLine
from errors import CompileError, SemanticError, print_error
from module_names import separate_private_names

# .module or .include at the beginning of a line; `.include = 5` is a field with this name
_DIRECTIVE = re.compile(r'\s*\.(module|include)\b(?!\s*=)(.*)', re.IGNORECASE)


# UTF-8 as a text whose lines end with LF.
def _decoded(data: bytes) -> str:
    """CR LF (Windows) and CR are line ends, too: what comes behind sees only LF, so places, messages and code do not depend on them."""
    return data.decode('utf-8').replace('\r\n', '\n').replace('\r', '\n')


# The text of a source file (PROG-9): UTF-8, with or without a byte order mark.
def read_source(filepath: str) -> str:
    """A byte that is not UTF-8 is an error at its place."""
    with open(filepath, 'rb') as f:
        data: bytes = f.read().removeprefix(codecs.BOM_UTF8)
    try:
        return _decoded(data)
    except UnicodeDecodeError as e:
        before: list[str] = _decoded(data[:e.start]).split('\n')
        raise SemanticError(f"The source is not a UTF-8 text: byte ${data[e.start]:02X}", line=len(before), col=len(before[-1]) + 1,
                            filename=filepath) from None

# Report an error at a place of a file.
def _error_at(message: str, filepath: str, line: int, col: int) -> NoReturn:
    """The first one ends the compilation."""
    raise SemanticError(message, line=line, col=col, filename=filepath)


@dataclass
class ModuleInfo:
    """One file of the program."""
    filepath: str
    module_name: str | None                                 # of its .module directive
    defined_symbols: set[str]                               # by .define, in this file or before it, and by -D
    program: Program = field(default_factory=lambda: Program([], []))
    exported_types: set[str] = field(default_factory=set)   # structs, unions and enums for the files that include it, in upper case

    # True for a file with .module.
    @property
    def is_module(self) -> bool:
        """Its names are hidden with #NOEXPORT."""
        return self.module_name is not None


class ModuleSystem:
    """Loads a file and all files that it includes."""

    # predefined_symbols: of -D; include_dirs: of -I, relative to the current directory (MOD-8).
    def __init__(self, predefined_symbols: Iterable[str], include_dirs: Iterable[str]) -> None:
        """One preprocessor for all files: a symbol is known in the files that follow."""
        self.preprocessor = Preprocessor(set(predefined_symbols))
        self.include_dirs: list[str] = [os.path.abspath(d) for d in include_dirs]
        self.loaded: dict[str, ModuleInfo] = {}             # every file once, in the order in which they are begun
        self.files: list[ModuleInfo] = []                   # in the order in which they are finished: included ones first

    # The path of a file that a directive names (MOD-8).
    def _find_file(self, name: str, directory: str) -> str:
        """directory: that of the file with the directive; then those of -I."""
        for path in (os.path.join(d, os.path.normpath(name)) for d in (directory, *self.include_dirs)):       # (an absolute name stays as it is)
            if os.path.isfile(path):
                return os.path.abspath(path)
        searched: str = "" if os.path.isabs(name) or name.startswith("/") else f" (searched in: current dir, and {len(self.include_dirs)} include directories)"
        raise SemanticError(f"File not found: {name}{searched}")

    # The name in double quotes behind a directive.
    @staticmethod
    def _quoted_name(line: SourceLine, found: re.Match[str], filepath: str) -> tuple[str, int]:
        """The name and the column of its first quote.  found: a match of _DIRECTIVE in the line without comments."""
        directive: str = f".{found[1].lower()}"
        before, quote, rest = found[2].partition('"')
        name, end, behind = rest.partition('"')
        col: int = found.start(2) + len(before) + 1
        if not end:
            what: str = "module name" if directive == ".module" else "file name"
            _error_at(f"Invalid {directive} directive: {what} must be enclosed in double quotes", filepath, line.number,
                  col if quote else found.start(1))
        if behind.strip():
            _error_at(f'Unexpected text behind {directive} "{name}"', filepath, line.number, col)
        return name, col

    # Load a file and the files that it includes.
    def load(self, filepath: str) -> ModuleInfo:
        """A file is loaded once.  The included files come first: the parser has to know their types."""
        if filepath in self.loaded:
            return self.loaded[filepath]
        source: str = read_source(filepath)
        try:
            lines: list[SourceLine] = self.preprocessor.process(source)
        except CompileError as e:
            e.filename = filepath
            raise
        directives = [(line, found) for line in lines if not line.in_asm and (found := _DIRECTIVE.match(line.code))]
        info = self.loaded[filepath] = ModuleInfo(filepath, None, set(self.preprocessor.defined_symbols))
        includes: list[tuple[str, int, int]] = []
        for line, found in directives:
            name, col = self._quoted_name(line, found, filepath)
            if found[1].lower() == "include":
                includes.append((name, line.number, col))
                continue
            if info.module_name is not None:
                _error_at(f"Second .module directive in this file, it is the module '{info.module_name}' already", filepath, line.number, col)
            other = next((m.filepath for m in self.loaded.values() if m.module_name == name), None)
            if other is not None:
                _error_at(f"Duplicate module name '{name}' already declared in {other}", filepath, line.number, col)
            info.module_name = name
        types: set[str] = set()                             # (a file that includes this one is not finished: MOD-10)
        for name, number, col in includes:
            try:
                path: str = self._find_file(name, os.path.dirname(filepath))
            except SemanticError as e:
                _error_at(f"Error loading include '{name}': {e.message}", filepath, number, col)
            types |= self.load(path).exported_types
        # (lines that the preprocessor has taken out stay as empty ones: the numbers are those of the file)
        text: dict[int, str] = {line.number: line.text for line in lines}
        try:
            info.program = Parser("\n".join(text.get(n, "") for n in range(1, source.count("\n") + 2)), filepath, types).parse_program()
        except CompileError as e:
            e.filename = filepath
            raise
        info.program.procs = [item for item in info.program.procs if self._keep_item(item, info)]
        info.program.procs = [self._completed(item, info) for item in info.program.procs]
        info.exported_types = types | {item.name for item in [*info.program.decls, *info.program.procs]
                                       if isinstance(item, (StructDef, EnumDecl)) and not (info.is_module and item.noexport)}
        self.files.append(info)
        return info

    # Carry out .error, .warning and .info outside of routines.
    @staticmethod
    def _keep_item(item: object, info: ModuleInfo) -> bool:
        """False: the item is not a part of the program."""
        if isinstance(item, ErrorDirective):
            raise SemanticError(item.message, node=item)
        if isinstance(item, (WarningDirective, InfoDirective)):
            print_error(item.line, item.col, item.message, filename=info.filepath,
                        severity="warning" if isinstance(item, WarningDirective) else "info")
            return False
        return True

    # A routine, type or .incbin with what depends on its file: name of a constructor, path of a file.
    def _completed(self, item, info: ModuleInfo):
        """Constructors and main() have their places: MOD-2, MOD-7."""
        if isinstance(item, IncbinDirective):
            try:
                return replace(item, filename=self._find_file(item.filename, os.path.dirname(info.filepath)))
            except SemanticError as e:
                _error_at(f"Error resolving .incbin '{item.filename}' in {info.filepath}: {e.message}", info.filepath, item.line, item.col)
        if isinstance(item, RoutineDecl) and item.name == "MAIN" and info.is_module:            # (also a function)
            raise SemanticError("Modules may not define 'main' procedure", node=item)
        if isinstance(item, RoutineDecl) and item.name == "CONSTRUCTOR" and item.ret_type is None:
            if info.module_name is None:
                raise SemanticError("Constructor procedure is only allowed in module files", node=item)
            # every module has one: its label names the module, and nothing in the program calls it by its name
            module: str = re.sub(r"\W", "_", info.module_name, flags=re.ASCII).upper()
            return replace(item, name=f"__CONSTRUCTOR__{module}", noexport=True)
        return item

    # The whole program: a file with all files that it includes.
    def build_program(self, main_file: str) -> tuple[Program, set[str]]:
        """The program and the symbols of .define and -D in all files."""
        self.load(os.path.abspath(main_file))
        separate_private_names(self.files)
        program = Program([d for info in self.files for d in info.program.decls], [p for info in self.files for p in info.program.procs])
        exports: set[str] = set()
        for info in self.files:
            for item in [*info.program.decls, *info.program.procs]:
                if isinstance(item, IncbinDirective):
                    continue
                if not (info.is_module and item.noexport):
                    exports |= {d.name for d in item.declarators} if isinstance(item, Declaration) else {item.name}
        program.exports = exports
        # in the order of the files: those of included modules run first (MOD-6)
        program.constructors = [p.name for p in program.procs if isinstance(p, RoutineDecl) and p.name.startswith("__CONSTRUCTOR__")]
        program.debug = {
            "lines": {info.filepath: info.program.debug["lines"][info.filepath] for info in self.files},
            "file_is_module": {info.filepath: info.is_module for info in self.files},
            "file_order": [info.filepath for info in self.files]}
        return program, set().union(*(info.defined_symbols for info in self.files))
