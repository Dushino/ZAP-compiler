
# The author of this software stands in solidarity with 🇺🇦 Ukraine. 
# We believe in a world where international borders are respected and human rights are upheld. 
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


"""ZAP compiler CLI entry point.

Provides compile_file() for file-based compilation with module resolution.
Also contains the main() argument parser that drives the compiler from
the command line.
"""

from errors import print_exception, reset_warnings
from compiler_pipeline import compile_program
from module_system import ModuleSystem
from preprocessor import valid_symbol
import io
import os
import sys
from typing import Iterable, NoReturn
from version import __version__

def compile_file(filepath: str, *, target_6502: bool, predefined_symbols: set[str], command_line: str, include_dirs: Iterable[str], enable_peephole: bool, seg_zp: str, seg_bss: str, seg_code: str, module_mode: bool, zp_start: int, keep_globals: str = "") -> str:
    """Compile a source file with module resolution enabled."""
    reset_warnings()
    program, defined_symbols = ModuleSystem(predefined_symbols, include_dirs).build_program(filepath)
    return compile_program(program, target_6502=target_6502, command_line=command_line, defined_symbols=defined_symbols, enable_peephole=enable_peephole,
                           seg_zp=seg_zp, seg_bss=seg_bss, seg_code=seg_code, module_mode=module_mode, zp_start=zp_start, keep_globals=keep_globals)


USAGE = ("Usage: zapc [-6502] [-O1] [-D <symbol>] [-I <directory>] [-o <output.s>] [--module] "
         "[--keep-globals[=<name>,...]] [-cfg <ld65.cfg>] [-ZPSTART <addr>] [-SEGZ <name>] [-SEGB <name>] [-SEGC <name>] "
         "[--version] <source.zap>")


# Wrong command line: print the error and the usage, then stop.
def _cli_error(message: str) -> NoReturn:
    """Report an error in the command line and exit with status 1."""
    print(f"<cli>:1:1: error: {message}", file=sys.stderr)
    print(USAGE, file=sys.stderr)
    sys.exit(1)


# The code page of Windows does not have all characters of a comment, and editors read messages as UTF-8.
def _use_utf8() -> None:
    """For everything that is printed, like the file of -o."""
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")


# The compiler as a command.
def main() -> None:
    """Arguments are in sys.argv; ends with status 1 after an error."""
    _use_utf8()
    # Long sums and nested parentheses are followed by recursion, up to 12 calls for every level
    sys.setrecursionlimit(20000)
    src_file = ""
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
        keep_globals = ""
        cfg_file = None

        def value_or_error(index: int, message: str) -> str:
            """Value that follows the option args[index]; message: when it is missing."""
            value = args[index + 1] if index + 1 < len(args) else ""
            if not value or value.startswith("-") and args[index] != "-ZPSTART":
                _cli_error(message)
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
            elif a == "--keep-globals":
                keep_globals = "*"
            elif a.startswith("--keep-globals="):
                keep_globals = a.partition("=")[2]
            elif a == "--version":
                print(f"zapc {__version__}")
                sys.exit(0)
            elif a == "-o":
                out_file = value_or_error(i, "-o requires an output filename")
                i += 1
            elif a == "-D":
                symbol = value_or_error(i, "-D requires a symbol name")
                if not valid_symbol(symbol):
                    _cli_error(f"Invalid symbol '{symbol}' (letters, digits and _ only; a symbol has no value)")
                predefined_symbols.add(symbol.upper())
                i += 1
            elif a == "-I":
                include_dirs.append(value_or_error(i, "-I requires a directory path"))
                if not os.path.isdir(include_dirs[-1]):
                    print(f"<cli>:1:1: warning: Include directory '{include_dirs[-1]}' does not exist", file=sys.stderr)
                i += 1
            elif a == "-SEGZ":
                seg_zp = value_or_error(i, "-SEGZ requires a segment name")
                i += 1
            elif a == "-SEGB":
                seg_bss = value_or_error(i, "-SEGB requires a segment name")
                i += 1
            elif a == "-SEGC":
                seg_code = value_or_error(i, "-SEGC requires a segment name")
                i += 1
            elif a == "-ZPSTART":
                value = value_or_error(i, "-ZPSTART requires a start address (0-255)")
                try:
                    zp_start = int(value, 0)  # supports decimal, 0x hex, etc.
                except ValueError:
                    _cli_error(f"-ZPSTART value '{value}' is not a valid integer")
                if zp_start < 0 or zp_start > 255:
                    _cli_error(f"-ZPSTART value must be 0-255, got {zp_start}")
                i += 1
            elif a == "-cfg":
                cfg_file = value_or_error(i, "-cfg requires a path to ld65 linker config file")
                i += 1
            elif a.startswith("-"):
                hint = " (use -6502 to compile for the 6502; the default is the 65C02)" if a.startswith("--cpu") else ""
                _cli_error(f"Unknown option '{a}'{hint}")
            elif not src_file:
                src_file = a
            else:
                _cli_error(f"Unexpected argument '{a}': the source file is already '{src_file}'")
            i += 1

        if not src_file:
            print(USAGE)
            sys.exit(1)

        # If -cfg is given, parse the linker config to extract ZP start address
        if cfg_file is not None:
            from cfgparser import parse_ld65_cfg
            cfg_info = parse_ld65_cfg(cfg_file)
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
            keep_globals=keep_globals,
        )

        # Write to file if requested, else print to stdout
        if out_file:
            # Ensure parent directory exists (Makefile creates it; be safe here too)
            os.makedirs(os.path.dirname(os.path.abspath(out_file)), exist_ok=True)
            with open(out_file, "w", encoding="utf-8") as f:
                f.write(output)
        else:
            print(output)
    except Exception as e:
        print_exception(e, src_file)
        sys.exit(1)


if __name__ == "__main__":
    main()

