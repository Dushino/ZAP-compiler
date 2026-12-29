#!/usr/bin/env python3
# The author of this software stands in solidarity with 🇺🇦 Ukraine.
# We believe in a world where international borders are respected and human rights are upheld.
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.
"""Runner of the test cases in tests/cases: many small programs in one file, each with its expectation.

    python3 tests/run_cases.py                        all cases
    python3 tests/run_cases.py loops                  the cases of tests/cases/loops.zap
    python3 tests/run_cases.py 'loops:step*'          only the cases with these names
    python3 tests/run_cases.py --keep DIR loops       keeps the programs and the generated code
    python3 tests/run_cases.py --rules [FOR ...]      rules of tests/RULES.md without a case, or the cases of some areas
    python3 tests/run_cases.py --accept               records size and speed of the programs (tests/metrics.lst)

The format is described in tests/README.md.  Every case is compiled in four variants.  Compiler and simulator run
inside of a process of their own for every variant, so that no case can influence another one.
"""
import argparse
import contextlib
import fnmatch
import importlib
import importlib.util
import io
import multiprocessing
import multiprocessing.connection
import os
import random
import re
import shlex
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterator

import metrics
import rules

ROOT = Path(__file__).resolve().parent.parent
CASES = ROOT / "tests" / "cases"
VARIANTS = {"default": [], "6502": ["-6502"], "O1": ["-O1"], "6502-O1": ["-6502", "-O1"]}
MAX_CYCLES = 1_000_000          # a program that needs more has `;; cycles N`
LINKER_CONFIG = ROOT / "cfg" / "my_atari.cfg"   # of all programs: the zero page begins at $82
TIME_LIMIT = 60                 # seconds for one variant, then it is stopped (--time-limit)
WIDTHS = {"byte": 1, "word": 2, "long": 4}


class CaseError(Exception):
    """A mistake in a case file."""


@dataclass
class Case:
    """One program with everything that is expected of it."""
    name: str
    path: Path                                          # the file with the case
    line: int                                           # line of `;; case`
    rules: list[str] = field(default_factory=list)
    files: dict[str, list[str]] = field(default_factory=dict)       # name: lines; the first one is compiled
    flags: list[str] = field(default_factory=list)
    variants: list[str] = field(default_factory=lambda: list(VARIANTS))
    values: list[tuple[str, str]] = field(default_factory=list)     # (variable, expected value)
    messages: list[str] = field(default_factory=list)               # complete lines, the error is the last one
    fails: bool = False
    code: list[tuple[str, str, int, str]] = field(default_factory=list)     # (routine, compare, count, regex)
    writes: list[tuple[int, int]] = field(default_factory=list)     # addresses outside of the variables
    interrupts: dict[str, list[int]] = field(default_factory=lambda: {"irq": [], "nmi": []})
    cycles: int = MAX_CYCLES
    eol: bool = True                                    # the files end with a line end (`;; noeol`: not)
    crlf: bool = False                                  # `;; crlf`: the lines end with CR LF, as on Windows
    compile_only: bool = False                          # `;; compile`: not linked and not run, for example a module

    # Text of one of its files.
    def text(self, lines: list[str]) -> str:
        """Without the blank lines at the end when the file ends without a line end."""
        text = "\n".join(lines) + "\n" if self.eol else "\n".join(lines).rstrip("\n")
        return text.replace("\n", "\r\n") if self.crlf else text

    # Write its files into a folder.
    def write(self, folder: Path, first: str | None = None) -> Path:
        """The path of the file that is compiled; `first`: another text for it.  The line ends do not depend on the system."""
        for k, (name, lines) in enumerate(self.files.items()):
            path = folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(self.text(lines) if k or first is None else first, encoding="utf-8", errors="surrogateescape", newline="\n")
        return folder / next(iter(self.files))

    @property
    def title(self) -> str:
        """As it is used on the command line."""
        return f"{self.path.stem}:{self.name}"


@dataclass
class Result:
    """Result of one variant: the problems, and how large and how fast the code is."""
    problems: list[str] = field(default_factory=list)
    size: int = 0
    cycles: int = 0


# ---------------------------------------------------------------------------
# Reading the cases
# ---------------------------------------------------------------------------

# Split a text at commas outside of brackets and quotes.
def split_list(text: str) -> list[str]:
    """`a = 1, b = {2, ','}` → two parts."""
    parts, depth, quote, start = [], 0, "", 0
    for i, ch in enumerate(text):
        if quote:
            quote = "" if ch == quote else quote
        elif ch in "\"'":
            quote = ch
        elif ch in "{[(":
            depth += 1
        elif ch in "}])":
            depth -= 1
        elif ch == "," and not depth:
            parts.append(text[start:i].strip())
            start = i + 1
    parts.append(text[start:].strip())
    if quote or depth:
        raise CaseError(f"unbalanced brackets or quotes in {text!r}")
    return parts


# A decimal or hexadecimal number.
def number(text: str) -> int:
    """-5, 1000, $FF"""
    match = re.fullmatch(r"(-?)(?:\$([0-9A-Fa-f]+)|(\d+))", text.strip())
    if not match:
        raise CaseError(f"not a number: {text!r}")
    value = int(match[2], 16) if match[2] else int(match[3])
    return -value if match[1] else value


# Expected bytes of a variable; None as the last one: the rest is not checked.
def expected_bytes(text: str, size: int | None) -> list[int | None]:
    """A number, 'c' or a list { … } of them; "text" is the list of its characters.  The width of the values comes from the
    size of the variable.  `byte`, `word` or `long` in front of a value sets the width for it and the following ones."""
    listed = text.startswith("{") and text.endswith("}")
    items: list[tuple[int | None, int | None]] = []             # (width, value); (None, None) is `...`
    width: int | None = None
    for part in split_list(text[1:-1] if listed else text):
        typed = re.match(r"(byte|word|long)\s+", part)
        if typed:
            width, part = WIDTHS[typed[1]], part[typed.end():]
        if part == "...":
            items.append((None, None))
        elif re.fullmatch(r'".*"', part):
            items += [(width, ord(ch)) for ch in part[1:-1]]
        elif re.fullmatch(r"'.'", part):
            items.append((width, ord(part[1])))
        else:
            items.append((width, number(part)))
    rest = bool(items) and items[-1] == (None, None)
    if rest:
        items.pop()
    if (None, None) in items:
        raise CaseError("... can only be the last value")
    if any(w is None for w, _ in items):
        if size is None or rest:
            raise CaseError("the size of the variable is not known: write byte, word or long in front of the values")
        if any(w is not None for w, _ in items) or not items or size % len(items) or size // len(items) not in (1, 2, 4):
            raise CaseError(f"{len(items)} value(s) for a variable with {size} bytes")
    result: list[int | None] = []
    for w, value in items:
        w = w or (size or 0) // len(items)
        assert value is not None
        if not -(1 << 8 * w - 1) <= value < 1 << 8 * w:
            raise CaseError(f"{value} does not fit in {w} byte(s)")
        result += [value >> 8 * k & 0xFF for k in range(w)]
    if size is not None and (len(result) > size or len(result) < size and not rest):
        raise CaseError(f"{len(result)} expected bytes for a variable with {size} bytes")
    return result + [None] * rest


# One line `;; word …` inside of a case.
def read_option(case: Case, word: str, text: str) -> None:
    """Everything except `case` and `file`."""
    if word == "expect":
        for part in split_list(text):
            name, equals, value = part.partition("=")
            if not equals or not re.fullmatch(r"[A-Za-z][\w.]*", name.strip()):
                raise CaseError(f"variable = value expected, not {part!r}")
            case.values.append((name.strip(), value.strip()))
    elif word in ("error", "warning", "info"):
        place = re.match(r"(?:([\w./-]+|<cli>):)?(\d+):(\d+): \S", text)
        if not place:
            raise CaseError(f"line:column: message expected, not {text!r}")
        name = place[1] or next(iter(case.files))
        case.messages.append(f"{name}:{text[len(place[1]) + 1 if place[1] else 0:]}".replace(": ", f": {word}: ", 1))
        case.fails |= word == "error"
    elif word == "flags":
        case.flags += shlex.split(text)
    elif word == "only":
        case.variants = text.replace(",", " ").split()
        if not case.variants or set(case.variants) - set(VARIANTS):
            raise CaseError(f"the variants are {', '.join(VARIANTS)}")
    elif word == "code":
        rule = re.fullmatch(r"(\S+)\s+(>=|<=|=)(\d+)\s+(.+)", text)
        if not rule:
            raise CaseError(f"routine =count regex expected, not {text!r}")
        case.code.append((rule[1], rule[2], int(rule[3]), rule[4]))
    elif word == "writes":
        for part in split_list(text):
            first, _, last = part.partition("-")
            case.writes.append((number(first), number(last or first)))
    elif word in ("irq", "nmi"):
        case.interrupts[word] += [number(part) for part in split_list(text)]
    elif word == "cycles":
        case.cycles = number(text)
    elif word == "noeol":
        case.eol = False
    elif word == "crlf":
        case.crlf = True
    elif word == "compile":
        case.compile_only = True
    else:
        raise CaseError(f"unknown option ';; {word}'")


# All cases of a file.
def read_cases(path: Path) -> list[Case]:
    """The lines of a case are numbered from the line behind `;; case`, the options count as lines."""
    cases: list[Case] = []
    source: list[str] = []
    place = 0
    try:
        for place, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            option = re.match(r";;\s*(\w+)\s*(.*?)\s*$", line)
            if option and option[1] == "case":
                head = re.fullmatch(r"([\w.-]+)(?:\s+rule:\s*(.+))?", option[2])
                if not head:
                    raise CaseError("';; case NAME  rule: R-1, R-2' expected")
                source = []
                cases.append(Case(head[1], path, place, split_list(head[2]) if head[2] else [], {f"{head[1]}.zap": source}))
                if len({case.name for case in cases}) < len(cases):
                    raise CaseError(f"there are two cases '{head[1]}'")
                continue
            if not cases:
                if line.strip() and not line.startswith(";"):
                    raise CaseError("only comments can stand in front of the first case")
                continue
            if option and option[1] == "file":
                source = cases[-1].files.setdefault(option[2], [])
                continue
            if option:
                read_option(cases[-1], option[1], option[2])
            source.append(line)
        for case in cases:
            place = case.line
            if not case.fails and not case.values and not case.code and not case.compile_only:
                raise CaseError(f"case '{case.name}' expects nothing")
            if case.fails and (case.values or case.code):
                raise CaseError(f"case '{case.name}' expects an error and results")
    except CaseError as error:
        raise CaseError(f"{path}:{place}: {error}") from None
    return cases


# ---------------------------------------------------------------------------
# One variant of a case, in a process of its own
# ---------------------------------------------------------------------------

# Import the simulator.
def load_simulator():
    """Installed with pip, or a checkout: the directory in ZAP_SIMULATOR or next to the compiler."""
    places = [os.environ.get("ZAP_SIMULATOR", ""), str(ROOT.parent / "6502_cmd_line_simulator")]
    if places[0]:
        sys.path.insert(0, places[0])
    try:
        return importlib.import_module("simulator")
    except ModuleNotFoundError:
        sys.path.append(places[1])
    try:
        return importlib.import_module("simulator")
    except ModuleNotFoundError:
        sys.exit("The simulator is missing: python3 -m pip install git+https://github.com/Dushino/6502_simulator.git")


# Import the compiler from a directory.
def load_compiler(directory: Path):
    """Not by its name only: --compiler can be a copy of it."""
    sys.path.insert(0, str(directory))
    spec = importlib.util.spec_from_file_location("zap_compiler_main", directory / "compiler.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# Run the compiler in this process.
def compile_case(compiler, arguments: list[str], code_page: str = "utf-8") -> tuple[int, str]:
    """Exit code and everything that it printed.  code_page: of the output, as Python finds it on Windows."""
    output = io.TextIOWrapper(io.BytesIO(), code_page, newline="\n")
    saved, sys.argv = sys.argv, ["compiler.py", *arguments]
    try:
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            try:
                compiler.main()
                code = 0
            except SystemExit as end:
                code = end.code if isinstance(end.code, int) else int(end.code is not None)
                if isinstance(end.code, str):
                    print(end.code)
    finally:
        sys.argv = saved
    output.seek(0)
    return code, output.buffer.read().decode("utf-8", "replace")


# Messages of the compiler with the names of the files as in the case.
def message_lines(output: str, folder: Path) -> list[str]:
    """Without the directory."""
    return [line.replace(f"{folder}{os.sep}", "") for line in output.splitlines() if line.strip() and not line.startswith("Usage: zapc ")]


# Differences between the expected and the printed messages.
def check_messages(case: Case, output: str, folder: Path) -> list[str]:
    """Every message is expected, also warnings; their order counts."""
    got = message_lines(output, folder)
    if got == case.messages:
        return []
    crash = [line for line in got if re.search(r": error: \w*(Error|Exception|Interrupt|Iteration|Exit): |^Traceback", line)]
    if crash:
        return [f"Python exception in the compiler: {crash[0]}"]
    missing = [f"missing message: {line}" for line in case.messages if line not in got]
    return missing + [f"unexpected message: {line}" for line in got if line not in case.messages] or ["the messages have another order"]


# Run a tool of cc65.
def run_tool(*command: str) -> str:
    """Its messages when it failed."""
    done = subprocess.run(command, cwd=ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=TIME_LIMIT)
    return f"{command[0]}: {done.stdout.decode('utf-8', 'replace').strip()}" if done.returncode else ""


# Addresses and sizes of the variables.
def read_variables(debug: Path) -> tuple[dict[str, int], dict[str, int]]:
    """Everything comes from the linker (--dbgfile).  Labels of the code have no size here."""
    addresses: dict[str, int] = {}
    sizes: dict[str, int] = {}
    segments: dict[str, str] = {}
    for kind, text in re.findall(r"^(seg|sym)\t(.*)$", debug.read_text(encoding="latin-1"), re.M):
        entry = dict(re.findall(r'(\w+)="?([^",]*)"?', text))
        if kind == "seg":
            segments[entry["id"]] = entry["name"]
        elif "val" in entry and not entry["name"].startswith("CPU_"):
            addresses[entry["name"]] = int(entry["val"], 16)
            if entry["type"] == "lab" and "size" in entry and segments.get(entry.get("seg", "")) in ("ZEROPAGE", "BSS"):
                sizes[entry["name"]] = int(entry["size"])
    return addresses, sizes


# Address and size of a variable.
def find_variable(name: str, addresses: dict[str, int], sizes: dict[str, int]) -> tuple[int, int | None]:
    """`n` is global, `main.n` belongs to a routine."""
    label = "_" + name.upper().replace(".", "$")
    if label not in addresses:
        raise CaseError(f"there is no variable '{name}' in the program")
    return addresses[label], sizes.get(label)


# Compare the expected values with the memory.
def check_values(case: Case, ram: bytearray, addresses: dict[str, int], sizes: dict[str, int]) -> list[str]:
    """One line for every wrong variable."""
    problems = []
    for name, text in case.values:
        try:
            address, size = find_variable(name, addresses, sizes)
            want = expected_bytes(text, size)
        except CaseError as error:
            problems.append(f"{name}: {error}")
            continue
        if want and want[-1] is None:
            want.pop()
        got = list(ram[address:address + len(want)])
        if got != want:
            first = next(i for i, (a, b) in enumerate(zip(got, want)) if a != b)
            shown = " ".join(f"{b:02X}" for b in got[:40])
            problems.append(f"{name} is {shown}{' …' if len(got) > 40 else ''}, expected {text}"
                            + (f" (first difference at byte {first})" if len(want) > 1 else ""))
    return problems


# Count lines of the generated code.
def check_code(case: Case, code: str) -> list[str]:
    """`;; code MAIN =1 regex`: lines of a routine without their comments; * is the whole program."""
    problems = []
    for routine, compare, count, pattern in case.code:
        body = code
        if routine != "*":
            parts = code.split(f"\n_{routine.upper()}:", 1)
            body = parts[1].split("\n; -- ", 1)[0] if len(parts) == 2 else ""
        found = sum(1 for line in body.splitlines() if re.search(pattern, line.split(";", 1)[0].rstrip()))
        if not {"=": found == count, ">=": found >= count, "<=": found <= count}[compare]:
            problems.append(f"code {routine} {compare}{count} {pattern}: found {found}")
    return problems


# Ranges of addresses that changed although no variable is there.
def check_writes(case: Case, before: bytes, ram: bytearray, addresses: dict[str, int], sizes: dict[str, int]) -> list[str]:
    """The stack, the variables and temporaries of the program and the addresses of `;; writes` may change."""
    allowed = bytearray(0x10000)
    places = [(0x100, 0x1FF), *case.writes]
    places += [(addresses[name], addresses[name] + size - 1) for name, size in sizes.items() if name in addresses]
    for first, last in places:
        allowed[first:last + 1] = b"\1" * (last + 1 - first)
    changed = [i for i in range(0x10000) if ram[i] != before[i] and not allowed[i]]
    return [f"the program changed {len(changed)} byte(s) outside of its variables, the first one at ${changed[0]:04X}"] if changed else []


# Memory that knows which bytes the program has written.
def watched_memory(simulator):
    """The set `unknown` collects the addresses that were read before."""
    class WatchedMemory(simulator.Memory):
        """Only `read` and `write` are used by the instructions."""
        def __init__(self) -> None:
            super().__init__()
            self.written, self.unknown = bytearray(0x10000), set()

        def read(self, address: int) -> int:
            address &= 0xFFFF
            if not self.written[address]:
                self.unknown.add(address)
            return self.ram[address]

        def write(self, address: int, value: int) -> None:
            address &= 0xFFFF
            self.written[address] = 1
            self.ram[address] = value & 0xFF

    return WatchedMemory()


# Variables and temporaries that the program read although nothing was written there.
def check_reads(unknown: set[int], addresses: dict[str, int], sizes: dict[str, int]) -> list[str]:
    """A variable without an initial value, or a mistake of the compiler.  Several names can share one place."""
    problems = []
    for name, size in sizes.items():
        place = range(addresses[name], addresses[name] + size)
        found = [address for address in place if address in unknown]
        if found:
            names = [name, *(other for other, address in addresses.items() if address in place and other != name and other not in sizes)]
            problems.append(f"{' / '.join(names)} is read before it has a value (byte {found[0] - addresses[name]})")
    return problems


# Execute the linked program.
def simulate(case: Case, simulator, cpu_type: str, program: bytes, seed: str, zeroed: bool = False):
    """The memory is filled with random bytes first: a program must not depend on zeros (zeroed: with zeros, as in the
    older tests).  Returns the CPU, the memory before the start and the problems."""
    start, end = int.from_bytes(program[2:4], "little"), int.from_bytes(program[4:6], "little")
    image = program[6:6 + end + 1 - start]
    memory = watched_memory(simulator)
    memory.ram[:] = bytes(0x10000) if zeroed else random.Random(seed).randbytes(0x10000)
    cpu = simulator.CPU(memory, cpu_type)
    memory.ram[start:start + len(image)] = image
    memory.written[start:start + len(image)] = b"\1" * len(image)
    cpu.reset(start)
    cpu.a, cpu.x, cpu.y = memory.ram[0x200:0x203]
    cpu.schedule_interrupts(list(case.interrupts["irq"]), list(case.interrupts["nmi"]))
    before, stack = bytes(memory.ram), cpu.sp
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        cpu.run(case.cycles)
    if cpu.error:
        return cpu, before, ["simulator: " + " ".join(output.getvalue().split())]
    if cpu.halt_reason[:5] != "JMP *":
        return cpu, before, [f"the program did not reach its end: {cpu.halt_reason}"]
    return cpu, before, [f"the stack pointer is ${cpu.sp:02X} at the end, ${stack:02X} at the start"] if cpu.sp != stack else []


# Compile one variant.
def compile_variant(case: Case, variant: str, compiler, folder: Path) -> tuple[list[str], Path | None]:
    """Problems and the generated code; None when the case expects an error or the compiler failed."""
    source, code_file = case.write(folder), folder / f"{variant}.s"
    code_file.unlink(missing_ok=True)
    status, output = compile_case(compiler, [*VARIANTS[variant], *case_flags(case, folder), str(source), "-o", str(code_file)])
    problems = check_messages(case, output, folder)
    if status and not case.fails and not problems:
        problems.append(f"the compiler ended with {status}")
    if case.fails and not status:
        problems.append("the program was accepted")
    if case.fails and code_file.exists():
        problems.append("the compiler wrote code in spite of the error")
    return problems, None if case.fails or status else code_file


# The options of a case; a file or folder of the case is given with its path.
def case_flags(case: Case, folder: Path) -> list[str]:
    """`;; flags -cfg small.cfg` with `;; file small.cfg`; the files are written already.  Without its own zero page a case gets
    the configuration that the programs are linked with: without it the compiler would use all 256 bytes.  The variables with
    an expected value are those that somebody looks at behind the end of the program; without one the compiler keeps all of them."""
    flags = [str(folder / flag) if not flag.startswith("-") and (folder / flag).exists() else flag for flag in case.flags]
    if not any(flag.startswith("--keep-globals") for flag in flags):
        flags.append("--keep-globals" + f"={','.join(dict.fromkeys(name for name, _ in case.values))}" * bool(case.values))
    return flags if "-cfg" in flags or "-ZPSTART" in flags else [*flags, "-cfg", str(LINKER_CONFIG)]


# The folders of the option -I of a case, as the compiler gets them.
def include_folders(case: Case, folder: Path) -> list[str]:
    """In the folder of the case when it is there (a `;; file`), otherwise in the working folder (lib)."""
    flags = case_flags(case, folder)
    return [flags[k + 1] for k, flag in enumerate(flags[:-1]) if flag == "-I"]


# Assemble and link a program of the compiler.
def link_program(code_file: Path, variant: str, headers: Path, *include: str) -> str:
    """Messages of the failed tool.  The results are next to the code: .com and .dbg."""
    target, base = "6502" if "6502" in variant else "65c02", code_file.with_suffix("")
    return (run_tool("ca65", "-I", "lib", *include, "-t", "none", "--cpu", target, "-g", str(code_file), "-o", f"{base}.o")
            or run_tool("ld65", "-C", str(LINKER_CONFIG), "--dbgfile", f"{base}.dbg", str(headers / f"exehdr_{target}.o"), f"{base}.o", "-o", f"{base}.com"))


# Assemble the header of the programs for both CPUs.
def make_headers(folder: Path) -> None:
    """Once for all programs."""
    for cpu in ("6502", "65c02"):
        failed = run_tool("ca65", "-I", "lib", "-t", "none", "--cpu", cpu, "-g", "lib/atari/exehdr.s", "-o", str(folder / f"exehdr_{cpu}.o"))
        if failed:
            sys.exit(failed)


# Run the generated code of one variant.
def execute_variant(case: Case, variant: str, code_file: Path, simulator, headers: Path) -> Result:
    """Everything in this process except the tools of cc65; a case that is only compiled has its code checked."""
    if case.compile_only:
        return Result(check_code(case, code_file.read_text(encoding="utf-8")))
    failed = link_program(code_file, variant, headers)
    if failed:
        return Result([failed])
    base, target = code_file.with_suffix(""), "6502" if "6502" in variant else "65C02"
    program = Path(f"{base}.com").read_bytes()
    addresses, sizes = read_variables(Path(f"{base}.dbg"))
    cpu, before, problems = simulate(case, simulator, target, program, f"{case.title} {variant}")
    result, ram = Result(check_code(case, code_file.read_text(encoding="utf-8")), len(program) - 6, cpu.cycles), cpu.memory.ram
    result.problems += problems or check_values(case, ram, addresses, sizes) + check_writes(case, before, ram, addresses, sizes)
    result.problems += check_reads(cpu.memory.unknown, addresses, sizes)
    return result


# Compile and run one variant.
def run_variant(case: Case, variant: str, folder: Path, headers: Path) -> Result:
    """The job of one process."""
    compiler, simulator = LOADED
    folder.mkdir(parents=True, exist_ok=True)
    problems, code_file = compile_variant(case, variant, compiler, folder)
    if code_file is None:
        return Result(problems)
    result = execute_variant(case, variant, code_file, simulator, headers)
    result.problems[:0] = problems
    return result


# Compiler and simulator, and the directory of the compiler.
LOADED: tuple = ()
DIRECTORY: Path | None = None


# Load both for this process and for all that run_jobs() starts.
def load(directory: Path) -> None:
    """A process that is forked has them already, one that is not (Windows) calls this function again."""
    global LOADED, DIRECTORY
    LOADED, DIRECTORY = (load_compiler(directory), load_simulator()), directory


# ---------------------------------------------------------------------------
# Processes
# ---------------------------------------------------------------------------

# Main function of the process of one job.
def child(pipe, function: Callable, arguments: tuple, limit: float, directory: Path | None) -> None:
    """Sends (result, problem).  A timer ends a job that does not end, and the processes that it has started."""
    if directory and not LOADED:
        load(directory)

    def stop() -> None:
        pipe.send((None, f"not finished after {limit:g} seconds"))
        for process in multiprocessing.active_children():
            process.kill()
        os._exit(1)

    timer = threading.Timer(limit, stop)
    timer.daemon = True
    timer.start()
    try:
        answer = function(*arguments), ""
    except CaseError as error:
        answer = None, str(error)
    except BaseException:                       # also RecursionError and KeyboardInterrupt
        answer = None, "Python exception: " + traceback.format_exc().strip().replace("\n", "\n        ")
    timer.cancel()
    pipe.send(answer)


# Call a function for every tuple of arguments, each time in a process of its own.
def run_jobs(function: Callable, arguments: list[tuple], jobs: int, limit: float) -> Iterator[tuple[int, Any, str]]:
    """Yields (index, result, problem) in the order in which they are finished; the result is None after a problem."""
    context: Any = multiprocessing.get_context("fork" if CAN_FORK else "spawn")
    running: dict = {}
    position = 0
    while running or position < len(arguments):
        while position < len(arguments) and len(running) < jobs:
            receiver, sender = context.Pipe(duplex=False)
            process = context.Process(target=child, args=(sender, function, arguments[position], limit, DIRECTORY))
            process.start()
            sender.close()
            running[receiver] = process, position
            position += 1
        ready: list[Any] = multiprocessing.connection.wait(list(running))
        for receiver in ready:
            process, index = running.pop(receiver)
            try:
                result, problem = receiver.recv()
            except EOFError:
                process.join()
                result, problem = None, f"the process ended with {process.exitcode} and without a result"
            receiver.close()
            process.join()
            yield index, result, problem


CAN_FORK = "fork" in multiprocessing.get_all_start_methods()


# ---------------------------------------------------------------------------
# All cases
# ---------------------------------------------------------------------------

# Run the variants of all cases, several at the same time.
def run_all(cases: list[Case], jobs: int, compiler_directory: Path, folder: Path, variants: list[str], limit: float = TIME_LIMIT) -> Iterator[tuple[Case, dict[str, Result]]]:
    """Yields every case with the results of its variants, in the order of the cases."""
    load(compiler_directory)
    make_headers(folder)
    todo = [(case, variant) for case in cases for variant in case.variants if variant in variants]
    place = {case.title: folder / case.path.stem / case.name for case in cases}
    results: dict[str, dict[str, Result]] = {case.title: {} for case in cases}
    missing = {case.title: sum(1 for other, _ in todo if other is case) for case in cases}
    waiting = list(cases)
    for index, result, problem in run_jobs(run_variant, [(case, variant, place[case.title] / variant, folder) for case, variant in todo], jobs, limit):
        case, variant = todo[index]
        results[case.title][variant] = result or Result([problem])
        missing[case.title] -= 1
        while waiting and not missing[waiting[0].title]:
            case = waiting.pop(0)
            yield case, {variant: results[case.title][variant] for variant in VARIANTS if variant in results[case.title]}
    yield from ((case, {}) for case in waiting)


# Problems of a case: the same one in several variants is printed once.
def describe(results: dict[str, Result]) -> list[str]:
    """`[default, O1] n is 02, expected 3`"""
    found: dict[str, list[str]] = {}
    for variant, result in results.items():
        for problem in result.problems:
            found.setdefault(problem, []).append(variant)
    return [f"[{'all' if len(names) == len(results) else ', '.join(names)}] {problem}" for problem, names in found.items()]


# Path of a file in a message.
def shown_path(path: Path) -> str:
    """From the current folder; on Windows there is no such path to another drive."""
    try:
        return os.path.relpath(path)
    except ValueError:
        return str(path)


# Cases that the user wants.
def select_cases(patterns: list[str], directory: Path) -> list[Case]:
    """`file`, `file:case`, both with * and ?."""
    cases = [case for path in sorted(directory.glob("**/*.zap")) for case in read_cases(path)]
    if not patterns:
        return cases
    for pattern in patterns:
        if not any(fnmatch.fnmatch(case.title, pattern) or fnmatch.fnmatch(case.path.stem, pattern) for case in cases):
            sys.exit(f"No case has the name {pattern}")
    return [case for case in cases if any(fnmatch.fnmatch(case.title, p) or fnmatch.fnmatch(case.path.stem, p) for p in patterns)]


# Command line.
def parse_arguments():
    parser = argparse.ArgumentParser(description="Run the test cases of tests/cases.")
    parser.add_argument("case", nargs="*", help="FILE or FILE:CASE without .zap, also with * and ?")
    parser.add_argument("--jobs", type=int, default=os.cpu_count() or 1, help="variants that run at the same time (default: number of CPUs)")
    parser.add_argument("--variant", choices=list(VARIANTS), action="append", help="only this variant")
    parser.add_argument("--keep", type=Path, metavar="DIR", help="keep sources, generated code and programs in this directory")
    parser.add_argument("--time-limit", type=int, default=TIME_LIMIT, metavar="N", help=f"seconds for one variant (default: {TIME_LIMIT})")
    parser.add_argument("--accept", action="store_true", help="record size and cycles of the programs")
    parser.add_argument("--rules", action="store_true", help="print the rules without a case; with the names of areas their rules and cases")
    parser.add_argument("--list", action="store_true", help="print the names and rules of the cases only")
    parser.add_argument("--compiler", type=Path, default=ROOT, metavar="DIR", help="directory of another compiler.py")
    parser.add_argument("--cases", type=Path, default=CASES, metavar="DIR", help="directory of other cases")
    return parser.parse_args()


# Compare a case with its recorded size and speed.
def check_metrics(case: Case, results: dict[str, Result], recorded: dict, exact: bool) -> dict[str, metrics.Measured]:
    """Adds problems to the results; returns what was measured."""
    measured = {variant: (result.size, result.cycles) for variant, result in results.items() if result.size and not result.problems}
    for variant, value in measured.items():
        problem = metrics.worse(recorded.get(case.title, {}).get(variant), value, exact)
        if problem:
            results[variant].problems.append(problem)
    return measured


# The whole run; the exit code is 1 when a case failed.
def main() -> int:
    options = parse_arguments()
    standard = options.cases.resolve() == CASES
    try:
        cases = select_cases([] if options.rules else options.case, options.cases.resolve())
        numbered = rules.load() if standard else {}
    except (CaseError, ValueError) as error:
        sys.exit(str(error))
    unknown = rules.assign(numbered, cases) if standard else []
    if unknown:
        sys.exit("\n".join(unknown))
    if options.rules:
        print(*rules.report(numbered, [area.upper() for area in options.case]), sep="\n")
        return 0
    if options.list:
        for case in cases:
            print(f"{case.title:<50} {', '.join(case.rules)}")
        return 0
    record = metrics.FILE if standard else options.cases / "metrics.lst"
    recorded, exact = metrics.load(record), metrics.exact_cycles(load_simulator())
    if options.accept and not exact:
        sys.exit("The cycles cannot be recorded: this simulator does not count those of taken branches, install the current version")
    started, failed, programs = time.time(), 0, 0
    measured: dict[str, dict[str, metrics.Measured]] = {}
    with contextlib.ExitStack() as stack:
        folder = options.keep.resolve() if options.keep else Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="zap_cases_")))
        folder.mkdir(parents=True, exist_ok=True)
        for case, results in run_all(cases, max(1, options.jobs), options.compiler.resolve(), folder, options.variant or list(VARIANTS), options.time_limit):
            programs += len(results)
            values = check_metrics(case, results, {} if options.accept else recorded, exact)
            if values:
                measured[case.title] = values
            problems = describe(results)
            if problems:
                failed += 1
                print(f"❌ {case.title}  ({shown_path(case.path)}:{case.line})")
                for problem in problems:
                    print(f"    {problem}", flush=True)
    print(f"{'❌' if failed else '✅'} {len(cases)} cases ({programs} variants) in {time.time() - started:.1f} s, {failed} failed")
    if options.accept:
        print(*metrics.totals(recorded, measured), sep="\n")
        names = {case.title for case in select_cases([], options.cases.resolve())}
        files = {path.stem for path in options.cases.resolve().glob("**/*.zap")}
        kept = {name: values for name, values in recorded.items() if name in names or name.split(":")[0] not in files}  # older tests, programs
        for name, values in measured.items():
            kept[name] = {**kept.get(name, {}), **values}
        metrics.save(kept, record)
    else:
        new = [name for name in measured if name not in recorded]
        better = [name for name, values in measured.items() if exact and any(values[v] != recorded[name].get(v, values[v]) for v in values if name in recorded)] if not failed else []
        if new or better:
            print(f"Size and speed: {len(new)} cases are not recorded yet, {len(better)} are better than recorded (--accept records them)")
    return int(failed > 0)


if __name__ == "__main__":
    sys.exit(main())
