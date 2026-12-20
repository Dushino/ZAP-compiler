
# The author of this software stands in solidarity with 🇺🇦 Ukraine. 
# We believe in a world where international borders are respected and human rights are upheld. 
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


"""ZAP compiler CLI entry point.

Provides compile_source() for in-memory compilation and compile_file()
for file-based compilation with module resolution.  Also contains the
main() argument parser that drives the compiler from the command line.
"""

from errors import CompileError, print_error, print_exception
from parser import Parser
from compiler_pipeline import compile_program
from module_system import ModuleSystem
from preprocessor import Preprocessor, valid_symbol
import os
import sys
from typing import NoReturn
from version import __version__

def compile_source(src: str, *, target_6502: bool = False, predefined_symbols: set[str] | None = None, command_line: str | None = None, enable_peephole: bool = False, seg_zp: str = "ZEROPAGE", seg_bss: str = "BSS", seg_code: str = "CODE", zp_start: int = 0) -> str:
    """Compile ZAP source text to assembly output."""
    # Strip UTF-8 BOM if present
    if src.startswith('\ufeff'):
        src = src[1:]

    # Ensure parser filename is defined even if exceptions occur before parser construction
    parser_filename = None

    try:
        # Apply preprocessor
        preprocessor = Preprocessor(predefined_symbols)
        src, defined_symbols = preprocessor.process(src)
        
        parser = Parser(src, filename="<input.zap>")
        parser_filename = getattr(parser, "filename", None)
        program = parser.parse_program()
        return compile_program(program, target_6502=target_6502, command_line=command_line, defined_symbols=defined_symbols, enable_peephole=enable_peephole, seg_zp=seg_zp, seg_bss=seg_bss, seg_code=seg_code, zp_start=zp_start)

    except CompileError as e:
        if e.line is not None:
            # Prefer attached source text if provided
            src_text = e.source_text or src
            # Prefer filename attached to the error; otherwise fall back to the parser if available
            fname = getattr(e, "filename", None) or parser_filename
            print_error(src_text, e.line, e.col, e.message, filename=fname, severity="error")
        else:
            print_exception(e, filename=parser_filename)
        sys.exit(1)


def compile_file(filepath: str, *, target_6502: bool = False, predefined_symbols: set[str] | None = None, command_line: str | None = None, include_dirs: list[str] | None = None, enable_peephole: bool = False, seg_zp: str = "ZEROPAGE", seg_bss: str = "BSS", seg_code: str = "CODE", module_mode: bool = False, zp_start: int = 0) -> str:
    """Compile a source file with module resolution enabled."""
    try:
        # Get base directory for resolving includes
        base_dir = os.path.dirname(os.path.abspath(filepath))
        
        # Create module system with include directories
        module_sys = ModuleSystem(base_dir, predefined_symbols=predefined_symbols, include_dirs=include_dirs or [])
        
        # Build program with all dependencies
        program, defined_symbols = module_sys.build_program(filepath)
        
        # Compile the complete program
        return compile_program(program, target_6502=target_6502, command_line=command_line, defined_symbols=defined_symbols, enable_peephole=enable_peephole, seg_zp=seg_zp, seg_bss=seg_bss, seg_code=seg_code, module_mode=module_mode, zp_start=zp_start)
    
    except CompileError as e:
        # If we have the parsed/linked program available, attempt to remap the
        # error (which carries cleaned-source line numbers) back to the original
        # source file/line using per-file mappings collected by ModuleSystem.
        try:
            program_local = locals().get("program")
            dbg = program_local.debug if program_local and getattr(program_local, 'debug', None) else {}
            file_lines = dbg.get('file_lines', {}) or {}
            per_file_stmt_pos = dbg.get('per_file_stmt_pos', {}) or {}
            orig_map_per_file = dbg.get('orig_line_map_per_file', {}) or {}
            orig_src_per_file = dbg.get('orig_source_lines_per_file', {}) or {}

            mapped = False
            # If error already names a file and mapping exists, remap
            if getattr(e, 'filename', None) and getattr(e, 'line', None) and e.filename in orig_map_per_file and not getattr(e, '_line_mapped', False):
                omap = orig_map_per_file.get(e.filename)
                ln = getattr(e, 'line', None)
                # Ensure ln and omap are valid before indexing
                if ln is not None and omap is not None and 1 <= ln <= len(omap):
                    e.line = omap[ln - 1]
                    e.source_text = "\n".join(orig_src_per_file.get(e.filename, []))
                    mapped = True

                # Try to find a file whose cleaned source contains a matching stmt position
                if not mapped and (getattr(e, 'line', None) is not None):
                    clen = getattr(e, 'line', None)
                    ccol = getattr(e, 'col', None)
                    for fname, positions in per_file_stmt_pos.items():
                        for (pln, pcol, _text) in positions:
                            # Ensure cleaned line is valid before comparing
                            if clen is not None and pln == clen and (ccol is None or pcol == ccol):
                                omap = orig_map_per_file.get(fname)
                                # Ensure we have an original-map to index into
                                if omap is not None and clen is not None and 1 <= clen <= len(omap):
                                    e.line = omap[clen - 1]
                                    e.filename = fname
                                    e.source_text = "\n".join(orig_src_per_file.get(fname, []))
                                else:
                                    e.filename = fname
                                    e.source_text = "\n".join(file_lines.get(fname, []) or [])
                                mapped = True
                                break
                        if mapped:
                            break

                # Fallback: guess by inclusion (cleaned-line <= file length)
                if not mapped and (getattr(e, 'line', None) is not None):
                    clen = getattr(e, 'line', None)
                    for fname, lines in file_lines.items():
                        if clen is not None and clen <= len(lines or []):
                            omap = orig_map_per_file.get(fname)
                            if omap is not None and clen is not None and 1 <= clen <= len(omap):
                                e.line = omap[clen - 1]
                                e.filename = fname
                                e.source_text = "\n".join(orig_src_per_file.get(fname, []))
                            else:
                                e.filename = fname
                                e.source_text = "\n".join(lines or [])
                            mapped = True
                            break
        except (KeyError, IndexError, AttributeError, TypeError, ValueError):
            # Remapping is best-effort — if it fails, keep the original error
            pass

        # Prefer attached source text (e.g., preprocessed/cleaned) if available
        src = getattr(e, "source_text", None)
        if src is None:
            # Fallback: read original file
            try:
                with open(filepath, encoding='utf-8-sig') as f:
                    src = f.read()
            except (OSError, UnicodeDecodeError):
                src = None
        if e.line is not None and src is not None:
            fname = getattr(e, "filename", None) or filepath
            print_error(src, e.line, e.col, e.message, filename=fname, severity="error")
        else:
            print_exception(e, filename=filepath)
        sys.exit(1)


USAGE = ("Usage: zapc [-6502] [-O1] [-D <symbol>] [-I <directory>] [-o <output.s>] [--module] "
         "[-cfg <ld65.cfg>] [-ZPSTART <addr>] [-SEGZ <name>] [-SEGB <name>] [-SEGC <name>] "
         "[--version] <source.zap>")


# Wrong command line: print the error and the usage, then stop.
def _cli_error(message: str) -> NoReturn:
    """Report an error in the command line and exit with status 1."""
    print(f"<cli>:1:1: error: {message}", file=sys.stderr)
    print(USAGE, file=sys.stderr)
    sys.exit(1)


# Error in the program whose place is not known.
def _cli_error_in_source(filename: str | None, message: str) -> NoReturn:
    """Only the file can be named."""
    print(f"{filename or '<input>'}:1:1: error: {message}", file=sys.stderr)
    sys.exit(1)


# The compiler as a command.
def main() -> None:
    """Arguments are in sys.argv; ends with status 1 after an error."""
    # Long sums and nested parentheses are followed by recursion, up to 12 calls for every level
    sys.setrecursionlimit(20000)
    src_file: str | None = None
    try:
        command_line = " ".join([sys.executable] + sys.argv)
        args = sys.argv[1:]
        target_6502 = False
        out_file = None
        predefined_symbols = set()
        include_dirs = []
        enable_peephole = False
        module_mode = False
        seg_zp = "ZEROPAGE"
        seg_bss = "BSS"
        seg_code = "CODE"
        zp_start = 0
        cfg_file = None

        def option_value(index: int, requirement: str) -> str:
            """Value that follows the option args[index]; an error when it is missing."""
            value = args[index + 1] if index + 1 < len(args) else ""
            if not value or value.startswith("-") and args[index] != "-ZPSTART":
                _cli_error(f"{args[index]} requires {requirement}")
            return value

        i = 0
        while i < len(args):
            a = args[i]
            if a == "-6502":
                target_6502 = True
            elif a == "-O1":
                enable_peephole = True
            elif a == "--module":
                module_mode = True
            elif a == "--version":
                print(f"zapc {__version__}")
                sys.exit(0)
            elif a == "-o":
                out_file = option_value(i, "an output filename")
                i += 1
            elif a == "-D":
                symbol = option_value(i, "a symbol name")
                if not valid_symbol(symbol):
                    _cli_error(f"Invalid symbol '{symbol}' (letters, digits and _ only; a symbol has no value)")
                predefined_symbols.add(symbol.upper())
                i += 1
            elif a == "-I":
                include_dirs.append(option_value(i, "a directory path"))
                if not os.path.isdir(include_dirs[-1]):
                    print(f"<cli>:1:1: warning: Include directory '{include_dirs[-1]}' does not exist", file=sys.stderr)
                i += 1
            elif a == "-SEGZ":
                seg_zp = option_value(i, "a segment name")
                i += 1
            elif a == "-SEGB":
                seg_bss = option_value(i, "a segment name")
                i += 1
            elif a == "-SEGC":
                seg_code = option_value(i, "a segment name")
                i += 1
            elif a == "-ZPSTART":
                value = option_value(i, "a start address (0-255)")
                try:
                    zp_start = int(value, 0)  # supports decimal, 0x hex, etc.
                except ValueError:
                    _cli_error(f"-ZPSTART value '{value}' is not a valid integer")
                if zp_start < 0 or zp_start > 255:
                    _cli_error(f"-ZPSTART value must be 0-255, got {zp_start}")
                i += 1
            elif a == "-cfg":
                cfg_file = option_value(i, "a path to ld65 linker config file")
                i += 1
            elif a.startswith("-"):
                hint = " (use -6502 to compile for the 6502; the default is the 65C02)" if a.startswith("--cpu") else ""
                _cli_error(f"Unknown option '{a}'{hint}")
            elif src_file is None:
                src_file = a
            else:
                _cli_error(f"Unexpected argument '{a}': the source file is already '{src_file}'")
            i += 1

        if src_file is None:
            print(USAGE)
            sys.exit(1)

        # If -cfg is given, parse the linker config to extract ZP start address
        if cfg_file is not None:
            from cfgparser import parse_ld65_cfg, CfgParseError
            try:
                cfg_info = parse_ld65_cfg(cfg_file)
            except CfgParseError as e:
                print(f"<cli>:1:1: error: {e}", file=sys.stderr)
                sys.exit(1)
            cfg_zp_start = cfg_info.get("zp_start")
            if cfg_zp_start is None:
                print(f"<cli>:1:1: error: Cannot resolve ZEROPAGE start address from '{cfg_file}'. "
                      f"Ensure MEMORY and SEGMENTS blocks define a ZEROPAGE segment with a literal start address.",
                      file=sys.stderr)
                sys.exit(1)
            # -ZPSTART explicitly overrides -cfg (warn if both given)
            if zp_start > 0:
                print(f"<cli>:1:1: warning: Both -cfg and -ZPSTART given; using -ZPSTART={zp_start} (overrides cfg zp_start={cfg_zp_start})", file=sys.stderr)
            else:
                zp_start = cfg_zp_start

        if target_6502:
            predefined_symbols.add("6502")
        else:
            predefined_symbols.add("65C02")

        # Compile program
        output = compile_file(
            src_file,
            target_6502=target_6502,
            predefined_symbols=predefined_symbols,
            command_line=command_line,
            include_dirs=include_dirs,
            enable_peephole=enable_peephole,
            seg_zp=seg_zp,
            seg_bss=seg_bss,
            seg_code=seg_code,
            module_mode=module_mode,
            zp_start=zp_start,
        )

        # Write to file if requested, else print to stdout
        if out_file:
            # Ensure parent directory exists (Makefile creates it; be safe here too)
            out_dir = os.path.dirname(os.path.abspath(out_file))
            if out_dir and not os.path.isdir(out_dir):
                os.makedirs(out_dir, exist_ok=True)
            with open(out_file, "w", encoding="utf-8") as f:
                f.write(output)
        else:
            print(output)
    except RecursionError:
        _cli_error_in_source(src_file, "Expression too long or nested too deeply: store a part of it in a variable")
    except Exception as e:
        # Catch unexpected exceptions and print a single-line error without traceback
        print_exception(e, filename=src_file)
        sys.exit(1)


if __name__ == "__main__":
    main()

