
# The author of this software stands in solidarity with 🇺🇦 Ukraine. 
# We believe in a world where international borders are respected and human rights are upheld. 
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


"""
Module system for handling .module and .include directives
"""
import os
import re
from dataclasses import dataclass, field, replace
from typing import Iterable, cast
from parser import Parser
from ast_nodes import Program, Declaration, ProcDecl, FuncDecl, StructDef, EnumDecl
from preprocessor import Preprocessor
from errors import CompileError, SemanticError
from module_names import separate_private_names



# The text of a source file (PROG-9): UTF-8, with or without a byte order mark.
def read_source(filepath: str) -> str:
    """A byte that is not UTF-8 is an error at its place."""
    with open(filepath, 'rb') as f:
        data: bytes = f.read()
    try:
        return data.decode('utf-8-sig')
    except UnicodeDecodeError as e:
        line_start: int = data.rfind(b'\n', 0, e.start) + 1
        err = SemanticError(f"The source is not a UTF-8 text: byte ${data[e.start]:02X}", line=data.count(b'\n', 0, e.start) + 1,
                            col=e.start - line_start + 1)
        err.filename = filepath
        raise err from None

@dataclass
class ModuleInfo:
    """Information about a parsed module"""
    filepath: str
    is_module: bool  # Has .module directive
    module_name: str | None
    declarations: list[Declaration]
    procedures: list[ProcDecl]
    functions: list[FuncDecl]
    # Preserve original top-level items order (procs, funcs, directives)
    top_level_items: list
    includes: list[str]  # List of included module names
    defined_symbols: set[str] = field(default_factory=set)  # Preprocessor .define symbols
    program: Program | None = None
    # Exported type names (STRUCT/ENUM), uppercase. Includes transitive exports from dependencies.
    exported_types: set[str] = field(default_factory=set)


class ModuleSystem:
    """
    Manages module loading and dependency resolution
    """
    
    def __init__(self, base_path: str = ".", predefined_symbols: set[str] | None = None, include_dirs: Iterable[str] = ()) -> None:
        """Initialize module resolution with base path and include dirs."""
        self.base_path: str = os.path.abspath(base_path)
        self.loaded_modules: dict[str, ModuleInfo] = {}
        self.include_stack: list[str] = []  # For circular dependency detection
        self.preprocessor = Preprocessor(predefined_symbols)  # Shared preprocessor for all modules
        # Include directories of -I, relative to the current working directory, not base_path (MOD-8)
        self.include_dirs: list[str] = [os.path.abspath(d) for d in include_dirs]
        # Map module names to their defining file path to detect duplicates
        self.module_name_to_path: dict[str, str] = {}
    
    def parse_file(self, filepath: str, initial_struct_names: set[str] | None = None):
        """Parse a single file and extract module directives"""
        raw_source: str = read_source(filepath)
        # Apply preprocessor (handles .ifdef, .ifndef, .else, .endif, .define, .undef)
        processed_source, defined_symbols = self.preprocessor.process(raw_source)
        
        orig_lines: list[str] = raw_source.split('\n')
        module_name, module_directive_info, include_lines, kept = self._split_directives(raw_source, filepath)
        is_module: bool = module_name is not None
        includes: list[str] = [name for name, _ln, _col, _text in include_lines]
        include_directives: dict[str, tuple[int, int, str]] = {name: (ln, col, text) for name, ln, col, text in include_lines}
        # Removed lines stay as empty ones, so line numbers are those of the original file
        kept_text: dict[int, str] = dict(kept)
        cleaned_lines: list[str] = [kept_text.get(ln, "") for ln in range(1, len(orig_lines) + 1)]

        # Parse the cleaned source
        cleaned_source: str = '\n'.join(cleaned_lines)
        try:
            parser = Parser(cleaned_source, filename=filepath, initial_struct_names=initial_struct_names)
            program: Program = parser.parse_program()
        except CompileError as e:
            e.filename = filepath
            raise
        if program.debug is None:
            program.debug = {}
        # Save include directive positions (include name -> (line, col, text)) if any
        program.debug['include_directives'] = include_directives

        # Process compile-time diagnostics directives (.error/.warning/.info)
        from ast_nodes import ErrorDirective, WarningDirective, InfoDirective
        from errors import print_error
        new_procs = []
        for item in program.procs:
            if isinstance(item, ErrorDirective):
                err = SemanticError(item.message, line=item.line, col=item.col)
                err.filename = filepath
                raise err
            if isinstance(item, (WarningDirective, InfoDirective)):
                # Diagnostic directives are compile-time only; do not keep them as top-level items
                print_error(None, item.line, item.col, item.message, filename=filepath,
                            severity='warning' if isinstance(item, WarningDirective) else 'info')
                continue
            new_procs.append(item)
        program.procs = new_procs

        # Handle module CONSTRUCTOR procs:
        # - Forbidden in non-module files
        # - In module files, treat them as if they had #KEEP and #NOEXPORT and
        #   rename them to a unique internal name to avoid label collisions.
        new_procs = []
        debug = program.debug
        proc_src = debug['proc_src']                # name -> (file, line, column, text) of every routine
        for p in program.procs:
            if isinstance(p, ProcDecl) and p.name.lower() == 'constructor':
                fname, line_no, col_no, _text = proc_src[p.name]
                if not is_module:
                    err = SemanticError("Constructor procedure is only allowed in module files", line=line_no, col=col_no)
                    err.filename = fname
                    raise err
                # The label of the constructor names its module; #KEEP and #NOEXPORT
                safe_mod: str = re.sub(r'\W', '_', cast(str, module_name), flags=re.ASCII)       # (a module has a name)
                new_name: str = f"__CONSTRUCTOR__{safe_mod}"
                proc_src[new_name] = proc_src.pop(p.name)
                new_procs.append(replace(p, name=new_name, keep=True, noexport=True))
            else:
                new_procs.append(p)
        program.procs = new_procs
        
        # If this file is declared as a module, sanity-check it doesn't define PROC MAIN()
        if is_module:
            # Look for any top-level procedure named 'main' (case-insensitive)
            for item in program.procs:
                if isinstance(item, (ProcDecl, FuncDecl)) and item.name.lower() == 'main':        # (MOD-2: also a function)
                    fname, line_no, col_no, _ = debug['proc_src'][item.name]
                    err = SemanticError("Modules may not define 'main' procedure", line=line_no, col=col_no)
                    err.filename = fname
                    raise err

        # Resolve .incbin file paths
        self._resolve_incbin_paths(program, filepath)
        
        return program, is_module, module_name, includes, defined_symbols, module_directive_info
    
    def _resolve_incbin_paths(self, program: Program, filepath: str) -> None:
        """
        Resolve .incbin file paths in the program using the include search algorithm.
        Updates IncbinDirective objects with resolved paths.
        """
        from ast_nodes import IncbinDirective
        
        file_dir: str = os.path.dirname(filepath)
        
        # Process all top-level items
        for i, item in enumerate(program.procs):
            if isinstance(item, IncbinDirective):
                try:
                    resolved_path: str = self._find_file(item.filename, file_dir)
                    program.procs[i] = replace(item, filename=resolved_path)
                except SemanticError as e:
                    err = SemanticError(f"Error resolving .incbin '{item.filename}' in {filepath}: {e.message}", line=item.line, col=item.col)
                    err.filename = filepath
                    raise err
    
    def _find_file(self, filename: str, relative_to_dir: str) -> str:
        """
        Search for a file using the include path search algorithm.
        
        1. If filename is an absolute path, use it directly (no -I directories considered)
        2. If filename is relative, search in order:
           - Relative to the directory of the file being compiled (relative_to_dir)
           - Each -I directory (in order)
        
        Returns the absolute path if found, raises FileNotFoundError if not found.
        """
        # Normalize the filename to remove leading ./
        filename = os.path.normpath(filename)
        
        # If filename is absolute, use it directly
        if os.path.isabs(filename):
            if os.path.isfile(filename):
                return os.path.abspath(filename)
            # Report as a SemanticError to unify user-facing error reporting
            err = SemanticError(f"File not found: {filename}")
            err.filename = filename
            raise err
        
        # Try relative to the current file's directory
        current_relative_path: str = os.path.join(relative_to_dir, filename)
        if os.path.isfile(current_relative_path):
            return os.path.abspath(current_relative_path)
        
        # Try each include directory in order
        for inc_dir in self.include_dirs:
            inc_path: str = os.path.join(inc_dir, filename)
            if os.path.isfile(inc_path):
                return os.path.abspath(inc_path)
        
        # File not found - raise SemanticError for consistent user error reporting
        err = SemanticError(f"File not found: {filename} (searched in: current dir, and {len(self.include_dirs)} include directories)")
        err.filename = relative_to_dir
        raise err

    # .module / .include lines of a file that the preprocessor has just processed.
    def _split_directives(self, raw_source: str, filepath: str) -> tuple[str | None, tuple[int, int, str] | None, list[tuple[str, int, int, str]], list[tuple[int, str]]]:
        """Returns (module name, (line, col, text) of .module, includes (name, line, col, text),
        other lines (number, text)).  Line numbers are those of the original file.  Directive
        names are case-insensitive; the contents of ASM blocks are left alone."""
        module_name: str | None = None
        module_info: tuple[int, int, str] | None = None
        includes: list[tuple[str, int, int, str]] = []
        kept: list[tuple[int, str]] = []

        def quoted(ln: int, code: str, directive: str, what: str) -> tuple[str, int]:
            """Text in double quotes and the column of the opening quote."""
            first: int = code.find('"')
            second: int = code.find('"', first + 1) if first != -1 else -1
            message: str = ""
            if second == -1:
                message = f"Invalid {directive} directive: {what} must be enclosed in double quotes"
            elif code[second + 1:].strip():
                message = f"Unexpected text behind {directive} {code[first:second + 1]}"
            if message:
                err = SemanticError(message, line=ln, col=first + 1 if first != -1 else code.find('.') + 1)
                err.filename = filepath
                raise err
            return code[first + 1:second], first + 1

        for ln, line, code, in_asm, rest in self.preprocessor.kept:
            match = None if in_asm else re.match(r'\s*(\.module|\.include)\b(?!\s*=)', code, re.IGNORECASE)
            if not match:
                kept.append((ln, line))
                continue
            if match[1].lower() == '.module':
                module_name, col = quoted(ln, code, '.module', 'module name')
                module_info = (ln, col, line)
            else:
                name, col = quoted(ln, code, '.include', 'file name')
                includes.append((name, ln, col, line))
                kept.append((ln, line))             # for the parser, which rejects it inside of a routine
                continue
            if rest:
                kept.append((ln, rest))
        return module_name, module_info, includes, kept

    def _scan_file_directives(self, filepath: str) -> tuple[str | None, list[tuple[str, int, int]], set[str], tuple[int, int, str] | None]:
        """Scan .module/.include directives without parsing declarations/statements."""
        raw_source: str = read_source(filepath)
        processed_source, defined_symbols = self.preprocessor.process(raw_source)

        module_name, module_directive_info, include_lines, _kept = self._split_directives(raw_source, filepath)
        includes = [(name, ln, col) for name, ln, col, _text in include_lines]
        return module_name, includes, defined_symbols, module_directive_info
    
    def load_module(self, module_path: str) -> ModuleInfo:
        """Load a module and its dependencies"""
        
        # Resolve full path
        full_path: str = os.path.abspath(module_path)
        
        # Check if already loaded
        if full_path in self.loaded_modules:
            return self.loaded_modules[full_path]
        
        # Check for circular dependencies
        if full_path in self.include_stack:
            msg: str = f"Circular dependency detected: {' -> '.join(self.include_stack + [full_path])}"
            err = SemanticError(msg)
            err.filename = full_path
            raise err
        
        self.include_stack.append(full_path)
        
        try:
            # Snapshot symbols at module entry; parsing this same file later must start from
            # this state to avoid processing its .define/.undef directives twice.
            entry_symbols: set[str] = set(self.preprocessor.defined_symbols)

            # First scan directives so includes can be loaded before parsing.
            module_name, includes, defined_symbols, module_directive_info = self._scan_file_directives(full_path)

            # If this file declares a module name, check for duplicate module names globally
            if module_name:
                prev: str | None = self.module_name_to_path.get(module_name)
                if prev:                            # (a file is loaded once: another file has the name)
                    # Duplicate module name found
                    line_no, col_no, text = module_directive_info if module_directive_info else (None, None, None)
                    err = SemanticError(f"Duplicate module name '{module_name}' already declared in {prev}", line=line_no, col=col_no)
                    err.filename = full_path
                    raise err
                else:
                    # Register module name -> file path
                    self.module_name_to_path[module_name] = full_path

            # Create placeholder entry early so recursive graphs can reference this module.
            module_info = ModuleInfo(
                filepath=full_path,
                is_module=module_name is not None,
                module_name=module_name,
                declarations=[],
                procedures=[],
                functions=[],
                top_level_items=[],
                includes=[],
                defined_symbols=defined_symbols,
                program=None,
                exported_types=set(),
            )
            self.loaded_modules[full_path] = module_info

            # Load and resolve dependencies, store absolute paths
            resolved_includes: list[str] = []
            for inc_name, inc_line, inc_col in includes:
                # Resolve include path relative to current file's directory
                inc_dir: str = os.path.dirname(full_path)
                try:
                    inc_path: str = self._find_file(inc_name, inc_dir)
                except SemanticError as e:
                    err = SemanticError(f"Error loading include '{inc_name}': {e.message}", line=inc_line, col=inc_col)
                    err.filename = full_path
                    raise err
                # Ensure dependency is loaded
                self.load_module(inc_path)
                resolved_includes.append(inc_path)

            # Replace includes with resolved absolute paths in module info
            module_info.includes = resolved_includes

            # Gather visible type names exported by dependencies (transitively).
            dep_struct_names: set[str] = set()
            for inc_path in resolved_includes:
                dep_info = self.loaded_modules.get(inc_path)
                if dep_info:
                    dep_struct_names.update(dep_info.exported_types)

            # Parse this module with dependency-exported type names available.
            symbols_after_scan_and_deps: set[str] = set(self.preprocessor.defined_symbols)
            try:
                self.preprocessor.defined_symbols = set(entry_symbols)
                program, parsed_is_module, parsed_module_name, _parsed_includes, parsed_defined_symbols, _mdi = self.parse_file(
                    full_path,
                    initial_struct_names=dep_struct_names,
                )
            finally:
                # Keep global symbol flow from directive-scan/include loading.
                self.preprocessor.defined_symbols = symbols_after_scan_and_deps

            # Keep canonical values from directive scan but refresh symbols from parse pass.
            module_info.is_module = parsed_is_module
            module_info.module_name = parsed_module_name
            module_info.defined_symbols = parsed_defined_symbols
            module_info.program = program

            # Separate declarations, and preserve original top-level items.
            module_info.declarations = program.decls
            module_info.procedures = [p for p in program.procs if isinstance(p, ProcDecl)]
            module_info.functions = [p for p in program.procs if isinstance(p, FuncDecl)]
            module_info.top_level_items = list(program.procs)

            # Exported type names: transitive dependency exports + this module's own exported types.
            # (structs and unions are top-level items, enums declarations; a private one of a module is not exported, MOD-11)
            own_exported_types: set[str] = {item.name.upper() for item in [*module_info.declarations, *module_info.top_level_items]
                                             if isinstance(item, (StructDef, EnumDecl)) and not (module_info.is_module and item.noexport)}
            module_info.exported_types = dep_struct_names | own_exported_types
            
            return module_info
            
        finally:
            self.include_stack.pop()
    
    def build_program(self, main_file: str) -> tuple[Program, set[str]]:
        """
        Build a complete program by loading main file and all its dependencies.
        Returns (program, defined_symbols) where defined_symbols is the union of all .define symbols.
        """
        # Reset state
        self.loaded_modules.clear()
        self.include_stack.clear()
        
        # Load main file and dependencies
        main_info: ModuleInfo = self.load_module(main_file)
        
        # Files in dependency order (includes first, then main)
        modules: list[ModuleInfo] = []

        def add_module(module_path: str) -> None:
            """Every file once, behind the files that it includes."""
            if module_path in visited:
                return
            module_info: ModuleInfo = self.loaded_modules[module_path]
            visited.add(module_path)
            for inc_path in module_info.includes:
                add_module(os.path.abspath(os.path.join(os.path.dirname(module_path), inc_path)))
            modules.append(module_info)

        visited: set[str] = set()
        add_module(os.path.abspath(main_file))
        separate_private_names(modules)

        all_decls = []
        all_procs = []
        all_defined_symbols = set()     # all .define symbols
        all_exports: set[str] = set()
        constructors: list[str] = []    # in the order of the files (deps first)
        for module_info in modules:
            all_defined_symbols.update(module_info.defined_symbols)
            all_decls += module_info.declarations
            all_procs += module_info.top_level_items
            for item in module_info.declarations + module_info.top_level_items:
                # - .module file: everything is exported except #NOEXPORT
                # - other files: procedures and functions, the rest only with #EXPORT
                if isinstance(item, (ProcDecl, FuncDecl)):
                    visible: bool = not (module_info.is_module and item.noexport)
                elif isinstance(item, (Declaration, StructDef, EnumDecl)):
                    visible = not item.noexport if module_info.is_module else item.export
                else:
                    continue
                if visible:
                    all_exports.update(d.name for d in item.declarators) if isinstance(item, Declaration) else all_exports.add(item.name)
                if isinstance(item, ProcDecl) and item.name.startswith("__CONSTRUCTOR__"):
                    constructors.append(item.name)

        final_program = Program(all_decls, all_procs)
        # Attach computed exports set for later stages (codegen/cleanup)
        final_program.exports = all_exports
        # Attach constructor call order (from most deeply included to top-level)
        final_program.constructors = constructors

        # Aggregate debug maps from all modules
        agg_stmt = {}
        agg_local = {}
        agg_global = {}
        agg_proc = {}
        for module_path, module_info in self.loaded_modules.items():
            prog: Program | None = module_info.program
            if prog and prog.debug:
                dbg = prog.debug
                # Merge maps
                agg_stmt.update(dbg.get("stmt_src", {}))
                for k, v in dbg.get("local_decl_src", {}).items():
                    agg_local[k] = v
                for k, v in dbg.get("global_decl_src", {}).items():
                    agg_global[k] = v
                for k, v in dbg.get("proc_src", {}).items():
                    agg_proc[k] = v

        # Map filename -> is_module flag for consumer passes that need to know which
        # source files were declared as .module
        file_is_module: dict[str, bool] = { path: info.is_module for path, info in self.loaded_modules.items() }

        final_program.debug = {
            "stmt_src": agg_stmt,
            "local_decl_src": agg_local,
            "global_decl_src": agg_global,
            "proc_src": agg_proc,
            "file_is_module": file_is_module,
            "file_order": [info.filepath for info in modules],
        }

        return final_program, all_defined_symbols
