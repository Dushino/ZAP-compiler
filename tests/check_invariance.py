#!/usr/bin/env python3
# The author of this software stands in solidarity with 🇺🇦 Ukraine.
# We believe in a world where international borders are respected and human rights are upheld.
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.
"""Changes of a program that must not change its result (step 17 of TEST_PLAN.md).

    python3 tests/check_invariance.py                       every change of every case that runs
    python3 tests/check_invariance.py --change rename loops every case of loops.zap with other names
    python3 tests/check_invariance.py --keep DIR …          keeps the changed programs and their code

Every case of tests/cases that is executed and expects values is changed in ways that must not change these values; the changed
program has to give them in all four variants, without reading a variable before it has a value and without writing outside of
its variables:

    zero-page      another start of the zero page (-ZPSTART, --zpstart 0x82,180,…): fewer variables there, other addresses
    dead-code      variables and a routine with #keep in front of the program: other addresses and other numbers of the labels
    rename         every name of the program gets another one, also names that the compiler or the assembler use (for_end_1, tmp0,
                   a, lda); the labels in assembler follow (`_N`, `_MAIN$N`), its strings stay
    long-names     every name gets 100 characters
    main-in-a-procedure    the body of main() goes into a procedure that main() calls
    include, module        everything except main() goes into a file that the program includes, or into a module
    reverse-order  the declarations in the reverse order: things are used before they are declared
    unconst, literals      constants and numbers in routines become variables, as far as the interpreter computes the same values

The interpreter (tests/zapref) checks every change first: a change that it rejects, or after which it computes other values, is
not used and is listed with --verbose (a constant that cannot become a variable, a name that the language does not allow)."""
import argparse
import contextlib
import dataclasses
import multiprocessing
import os
import re
import sys
import tempfile
import time
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import run_cases as runner
import zapref
from zapref import tree
from zapref.checker import BUILTIN
from zapref.lexer import Lexer, Token, WORDS
from zapref.memory import AddressByte
from zapref.parser import Parser

SPECIAL = frozenset(("MAIN", "CONSTRUCTOR"))            # names with a meaning of their own (CALL-1, MOD-5)
ZPSTARTS = ["0xE0"]                                     # starts of the zero page (--zpstart); 0xE0: 32 bytes instead of 126
LONG = 100                                              # length of the names of long-names
DEAD = """; dead code in front of the program (tests/check_invariance.py)
byte zzdead_b = 1 #keep
word zzdead_w[101] #keep
long zzdead_l = 70000 #keep
func byte zzdead_f(byte a) #keep
    byte t
    word s = 0
    for t = 0 to a + zzdead_b
        s += zzdead_w[t]
        if s > 1000
            break
        end
    end
    switch a
        case 1
            zzdead_l += s
            break
        default
            zzdead_l = 0
    end
    return t
end
""".splitlines()
# Names for `rename`: names of the compiler (hidden variables, temporaries, runtime routines), of the assembler (registers,
# instructions, segments) and words that are no keywords of the language.
POOL = """for_end_1 for_step_1 for_ptr_1 for_ofs_1 for_end_2 for_step_2 once_1 tmp0 tmp1 tmp2 math0 math1 math_stack lvslot_1
    global_start a x y s p sp result ret ptr1 add32 sub32 mul16 div16 mod32 lda sta ldx jmp jsr rts rti brk nop inc dec bit
    and or not xor mod div org res zp bss rd wr irq nmi reset data code rodata zeropage startup exehdr copy keep export noexport
    interrupt irq1_tmp0 f__irq1 main_ main1 constructor_ init exit""".split()
Values = dict[str, list[Any] | None]                    # bytes of the expected variables by the interpreter, None: no such variable


@dataclass
class Source:
    """A case with what the changes need to know about it."""
    case: runner.Case
    tokens: dict[str, list[Token]]                      # file → its tokens for both processors
    asm: dict[str, set[int]]                            # file → lines of assembler, which use the labels of variables
    words: set[str]                                     # every word of the files in upper case: a new name is none of them
    fixed: set[str]                                     # the words of the files that it includes from outside (lib): they stay


@dataclass
class Changed:
    """A changed program."""
    files: dict[str, list[str]]
    flags: list[str]
    names: dict[str, str]                               # old → new name, in upper case


class NotUsed(Exception):
    """The change is not possible in this case, or the interpreter does not accept it."""


# ---------------------------------------------------------------------------
# Reading and changing sources
# ---------------------------------------------------------------------------

# Symbols of the option -D of a case.
def defined(case: runner.Case) -> list[str]:
    """Without the processor."""
    return [case.flags[k + 1] for k, flag in enumerate(case.flags[:-1]) if flag == "-D"]


# Texts of the files that a case includes from outside of it, through -I (the library).
def outside_files(case: runner.Case) -> dict[str, str]:
    """Name → text, also the files that they include."""
    folders = [Path(case.flags[k + 1]) for k, flag in enumerate(case.flags[:-1]) if flag == "-I"]
    texts: dict[str, str] = {}
    waiting = [case.text(lines) for lines in case.files.values()]
    while waiting:
        for name in re.findall(r'^\s*\.include\s+"([^"]+)"', waiting.pop(), re.M | re.I):
            path = next((folder / name for folder in folders if (folder / name).is_file()), None)
            if name not in case.files and name not in texts and path:
                texts[name] = path.read_text(encoding="utf-8", errors="replace")
                waiting.append(texts[name])
    return texts


# Tokens and words of a case.
def read_source(case: runner.Case) -> Source:
    """The tokens of both processors: `.ifdef 6502` can hide parts from one of them."""
    tokens: dict[str, list[Token]] = {}
    words: set[str] = set()
    asm: dict[str, set[int]] = {}
    for name, lines in case.files.items():
        text = case.text(lines)
        found: dict[tuple[int, int], Token] = {}
        for cpu in ("65C02", "6502"):
            try:
                for token in Lexer(text, name, {cpu, *(s.upper() for s in defined(case))}).read():
                    found.setdefault((token.place.line, token.place.col), token)
            except zapref.Rejected as error:
                raise NotUsed(f"the interpreter cannot read it: {error}") from None
        tokens[name] = [found[place] for place in sorted(found)]
        words |= {word.upper() for word in re.findall(r"\w+", text)}
        asm[name] = {line for k, t in enumerate(tokens[name][:-1]) if t.kind == "asm" for line in range(t.place.line, tokens[name][k + 1].place.line)}
    fixed = {word.upper() for text in outside_files(case).values() for word in re.findall(r"\w+", text)}
    return Source(case, tokens, asm, words | fixed, fixed)


# Labels of variables and routines in assembler: `_N`, `_MAIN$N`.
ASM_LABEL = re.compile(r"(?<![\w$@.])_([A-Za-z]\w*)(?:\$([A-Za-z]\w*))?")


# The labels of renamed names in the lines of assembler.
def rename_labels(lines: list[str], asm: set[int], names: dict[str, str]) -> list[str]:
    """Labels are in upper case; comments stay."""
    def label(match: re.Match) -> str:
        """Each part separately: the routine and its local."""
        routine, local = match[1].upper(), (match[2] or "").upper()
        text = "_" + names[routine].upper() if routine in names else match[0].split("$")[0]
        if local:
            text += "$" + (names[local].upper() if local in names else match[2])
        return text

    result = list(lines)
    for line in asm:
        parts = re.split(r"""("[^"]*"|'[^']*'|;.*)""", result[line - 1])       # strings and the comment stay
        result[line - 1] = "".join(part if k % 2 else ASM_LABEL.sub(label, part) for k, part in enumerate(parts))
    return result


# Replace parts of lines.
def substitute(lines: list[str], parts: dict[tuple[int, int], tuple[str, str]]) -> list[str]:
    """parts: (line, column) counted from 1 → (old text, new text); the old text has to be there (in any case)."""
    result = list(lines)
    for (line, col), (old, new) in sorted(parts.items(), reverse=True):
        row = result[line - 1]
        at = col - 1 + (line == 1 and row.startswith("\ufeff"))     # the lexer counts without the byte order mark
        if row[at:at + len(old)].upper() != old.upper():
            raise NotUsed(f"line {line} column {col} is not {old!r}: {row!r}")
        result[line - 1] = row[:at] + new + row[at + len(old):]
    return result


# The renamed name of a variable of `;; expect`.
def renamed(name: str, names: dict[str, str]) -> str:
    """`main.n` → `main.q`: every part separately."""
    return ".".join(names.get(part.upper(), part) for part in name.split("."))


# An option with the new names.
def renamed_option(flag: str, names: dict[str, str]) -> str:
    """Only `--keep-globals=NAME,ROUTINE.NAME` names variables."""
    option, equals, variables = flag.partition("=")
    return f"{option}={','.join(renamed(name, names) for name in variables.split(','))}" if equals and option == "--keep-globals" else flag


# The changed program as a case.
def as_case(case: runner.Case, change: str, changed: Changed) -> runner.Case:
    """Without the checks of the code, which counts instructions that a change may move."""
    return dataclasses.replace(case, name=f"{case.name}~{change}", files=changed.files, flags=[renamed_option(flag, changed.names) for flag in changed.flags],
                               code=[], values=[(renamed(name, changed.names), value) for name, value in case.values])


# ---------------------------------------------------------------------------
# The changes
# ---------------------------------------------------------------------------

# Another start of the zero page.
def zero_page(source: Source, start: str = "0xE0") -> Changed:
    """Fewer variables in the zero page, all of them at other addresses."""
    flags = source.case.flags
    if "-ZPSTART" in flags or "-cfg" in flags:
        raise NotUsed("the case has its own zero page")
    return Changed(dict(source.case.files), [*flags, "-ZPSTART", start], {})


# Unused variables and an unused routine with #keep in front of the program.
def dead_code(source: Source) -> Changed:
    """All variables move, the labels and hidden variables of the compiler have other numbers."""
    if any(word.startswith("ZZDEAD") for word in source.words):
        raise NotUsed("the case uses the names of the dead code")
    files = dict(source.case.files)
    first = next(iter(files))
    lines = list(files[first])
    bom = "\ufeff" if lines and lines[0].startswith("\ufeff") else ""
    if bom:
        lines[0] = lines[0][1:]
    files[first] = [bom + DEAD[0], *DEAD[1:], *lines]
    return Changed(files, list(source.case.flags), {})


# Names of a program that can be changed.
def program_names(source: Source) -> list[str]:
    """Variables, constants, routines, parameters, structs, fields, enums and their members; not main(), not the built-in functions."""
    return sorted({t.value for file in source.tokens.values() for t in file if t.kind == "name" and t.value not in BUILTIN | SPECIAL | source.fixed})


# Change every name with a function that gives the new one.
def rename_with(source: Source, new_name: Callable[[str, int, set[str]], str]) -> Changed:
    """new_name(old, number, taken): a name that is not taken yet."""
    if any(".IDENT" in lines[line - 1].upper() for file, lines in source.case.files.items() for line in source.asm[file]):
        raise NotUsed("the assembler makes a name of a string (.ident)")
    taken = set(source.words) | WORDS | BUILTIN | SPECIAL
    names: dict[str, str] = {}
    for k, old in enumerate(program_names(source)):
        names[old] = new_name(old, k, taken)
        taken.add(names[old].upper())
    files = {}
    for file, lines in source.case.files.items():
        parts = {(t.place.line, t.place.col): (t.value, names[t.value]) for t in source.tokens[file] if t.kind == "name" and t.value in names}
        files[file] = rename_labels(substitute(lines, parts), source.asm[file], names)
    return Changed(files, list(source.case.flags), names)


# Other names, also those of the compiler and the assembler.
def rename(source: Source) -> Changed:
    """The pool begins at another name in every case, so that all of them are used."""
    start = zlib.crc32(source.case.title.encode())

    def new_name(old: str, k: int, taken: set[str]) -> str:
        """A name of the pool, else the old one with a suffix."""
        for name in POOL[(start + k) % len(POOL):] + POOL[:(start + k) % len(POOL)]:
            if name.upper() not in taken:
                return name
        return next(f"{old.lower()}_r{n}" for n in range(1000) if f"{old}_R{n}" not in taken)

    return rename_with(source, new_name)


# Names of 100 characters.
def long_names(source: Source) -> Changed:
    """The old name, then x up to the length."""
    def new_name(old: str, k: int, taken: set[str]) -> str:
        """Unique also when two names differ only in their end."""
        return next(name for n in range(1000) for name in [f"{old.lower()}_{n}".ljust(LONG, "x")] if name.upper() not in taken)

    return rename_with(source, new_name)


# The body of main() in a procedure that main() calls.
def main_in_a_procedure(source: Source) -> Changed:
    """Its locals are no longer those of main(): `main.n` is `zzmain.n`, also in assembler."""
    if "ZZMAIN" in source.words:
        raise NotUsed("the case uses the name zzmain")
    for file, tokens in source.tokens.items():
        for k, token in enumerate(tokens[:-1]):
            if token.kind == "word" and token.value == "PROC" and tokens[k + 1].value == "MAIN":
                names = {"MAIN": "zzmain"}
                files = {name: rename_labels(lines, source.asm[name], names) for name, lines in source.case.files.items()}
                place = tokens[k + 1].place
                files[file] = [*substitute(files[file], {(place.line, place.col): ("main", "zzmain")}), "", "proc main()", "    zzmain()", "end"]
                return Changed(files, list(source.case.flags), names)
    raise NotUsed("no main()")


# The top-level declarations of a case in whole lines.
def declaration_lines(source: Source) -> tuple[str, list[str], list[tuple[int, int, list[tree.Declaration]]]]:
    """(file, lines, [(first line, last line, declarations)]) counted from 1: the lines up to the next declaration belong to one,
    those in front of the first one to it."""
    case = source.case
    if len(case.files) > 1:
        raise NotUsed("the case has several files")
    first, lines = next(iter(case.files.items()))
    if any(re.match(r"\s*\.\w", line) for line in lines):
        raise NotUsed("the case has directives")
    if lines and lines[0].startswith("\ufeff"):
        raise NotUsed("the case begins with a byte order mark")
    try:
        declarations = Parser(Lexer(case.text(lines), first, {"65C02"}).read()).program()
    except zapref.Rejected as error:
        raise NotUsed(f"the interpreter cannot read it: {error}") from None
    starts = sorted({d.place.line for d in declarations})
    return first, lines, [(1 if k == 0 else start, starts[k + 1] - 1 if k + 1 < len(starts) else len(lines),
                           [d for d in declarations if d.place.line == start]) for k, start in enumerate(starts)]


# Everything except main() in a file that the program includes.
def include(source: Source, module: bool = False) -> Changed:
    """The structs, unions and enums of the included file are types in the file that includes it (MOD-11).  module: that file is a
    module (MOD-1)."""
    first, lines, spans = declaration_lines(source)
    main = [(start, end) for start, end, found in spans if any(isinstance(d, tree.Routine) and d.name.upper() == "MAIN" for d in found)]
    if not main:
        raise NotUsed("no main()")
    start, end = main[0]
    files = {first: ['.include "part.zap"', "", *lines[start - 1:end]], "part.zap": [*(['.module "zzpart"'] if module else []), *lines[:start - 1], *lines[end:]]}
    return Changed(files, list(source.case.flags), {})


# The top-level declarations in the reverse order.
def reverse_order(source: Source) -> Changed:
    """Variables, routines and types are used before their declaration; other addresses and another order of the routines."""
    first, lines, spans = declaration_lines(source)
    if len(spans) < 2:
        raise NotUsed("one declaration")
    return Changed({first: [line for start, end, _ in reversed(spans) for line in lines[start - 1:end]]}, list(source.case.flags), {})


# Everything except main() in a module.
def module(source: Source) -> Changed:
    """As `include`, with `.module` in the included file."""
    if "ZZPART" in source.words:
        raise NotUsed("the case uses the name zzpart")
    if any(t.kind == "modifier" and t.value == "NOEXPORT" for file in source.tokens.values() for t in file):
        raise NotUsed("#NOEXPORT names of a module are not visible in main()")
    return include(source, True)


CHANGES: dict[str, Callable[[Source], Changed]] = {
    "zero-page": zero_page, "dead-code": dead_code, "rename": rename, "long-names": long_names,
    "main-in-a-procedure": main_in_a_procedure, "include": include, "module": module, "reverse-order": reverse_order,
}
INTERPRETED = {"dead-code", "rename", "long-names", "main-in-a-procedure", "include", "module", "reverse-order", "unconst", "literals"}   # (zero-page: the same source)
ALL = [*CHANGES, "unconst", "literals"]


# ---------------------------------------------------------------------------
# The interpreter
# ---------------------------------------------------------------------------

# A byte of the interpreter that can be compared after a change of names.
def plain(cell: Any) -> Any:
    """Addresses without the names of their blocks."""
    return ("address", cell.part, cell.address.offset) if isinstance(cell, AddressByte) else cell


# Values of the expected variables, by the interpreter.
def interpret(case: runner.Case, folder: Path) -> Values | str | None:
    """A text when it rejects the program, None when it cannot tell (assembler, interrupts, a limit)."""
    folder.mkdir(parents=True, exist_ok=True)
    for name, lines in case.files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(case.text(lines), encoding="utf-8", errors="surrogateescape")
    first = next(iter(case.files))
    folders = runner.include_folders(case, folder)
    try:
        machine = zapref.run(case.text(case.files[first]), str(folder / first), ["65C02", *defined(case)], False, folders)
    except zapref.NotYet:
        return None
    except (zapref.Rejected, zapref.Undefined) as answer:
        return str(answer)
    except (RecursionError, MemoryError):
        return None
    results = {name.upper(): [plain(cell) for cell in cells] for name, cells in machine.results().items()}
    return {name.upper(): results.get(name.upper()) for name, _ in case.values}


# The same values before and after a change.
def same_values(before: Values, after: Values | str | None, case: runner.Case, changed: runner.Case) -> str:
    """Empty when they are the same, else what is different."""
    if after is None:
        return "the interpreter cannot tell"
    if isinstance(after, str):
        return f"the interpreter rejects it: {after}"
    for (old, _), (new, _) in zip(case.values, changed.values):
        if before.get(old.upper()) != after.get(new.upper()):
            return f"the interpreter computes another value of {new}"
    return ""


Edit = tuple[str, int, int, str, str]                   # file, line, column, old text, new text
NUMBER = re.compile(r"\$[0-9A-Fa-f]+|0[xX][0-9A-Fa-f]+|%[01]+|0[bB][01]+|\d+")
OPENERS = frozenset("IF WHILE FOR SWITCH PROC FUNC STRUCT UNION ENUM ASM REPEAT".split())    # blocks that END or UNTIL close
TRIALS = 40                                             # edits that are tried one by one at most


# Files with some edits.
def apply(files: dict[str, list[str]], edits: list[Edit]) -> dict[str, list[str]]:
    """In any order."""
    result = dict(files)
    for file in {edit[0] for edit in edits}:
        result[file] = substitute(result[file], {(line, col): (old, new) for f, line, col, old, new in edits if f == file})
    return result


# The edits that do not change the values, by the interpreter.
def keep_same(case: runner.Case, change: str, files: dict[str, list[str]], edits: list[Edit], before: Values, folder: Path, slow: bool) -> runner.Case:
    """All of them at once, else one after the other on top of those that were kept; slow: the case needs much time in the
    interpreter, only all at once is tried."""
    def program(kept: list[Edit]) -> runner.Case:
        """The case with these edits."""
        return as_case(case, change, Changed(apply(files, kept), list(case.flags), {}))

    def same(kept: list[Edit]) -> bool:
        """The interpreter accepts it and computes the same values."""
        changed = program(kept)
        return not same_values(before, interpret(changed, folder / change), case, changed)

    if not edits:
        raise NotUsed("nothing to change")
    if same(edits):
        return program(edits)
    kept: list[Edit] = []
    for edit in [] if slow else edits[:TRIALS]:
        if same([*kept, edit]):
            kept.append(edit)
    if not kept:
        raise NotUsed("the interpreter accepts no edit with the same values")
    return program(kept)


# Constants that become variables.
def unconst(source: Source, before: Values, folder: Path, slow: bool) -> runner.Case:
    """The constants that cannot become variables (array sizes, case labels, initializers of globals) stay constants."""
    edits = [(file, t.place.line, t.place.col, "const", "") for file, tokens in source.tokens.items() for t in tokens if t.kind == "word" and t.value == "CONST"]
    return keep_same(source.case, "unconst", dict(source.case.files), edits, before, folder, slow)


# Tokens inside of routines.
def in_routines(tokens: list[Token]) -> list[Token]:
    """Behind the head of a procedure or function up to its END."""
    found, blocks = [], []
    for token in tokens:
        if token.kind == "word" and token.value in OPENERS:
            blocks.append(token.value)
        elif token.kind == "word" and token.value in ("END", "UNTIL") and blocks:
            blocks.pop()
        elif blocks and blocks[0] in ("PROC", "FUNC"):
            found.append(token)
    return found


# Numbers in the code that become global variables with the same value.
def literals(source: Source, before: Values, folder: Path, slow: bool) -> runner.Case:
    """`x = a + 5` → `x = a + zzlit3` with `byte zzlit3 = 5` in front of the program, the narrowest of byte, word and long."""
    case = source.case
    first, lines = next(iter(case.files.items()))
    if any(word.startswith("ZZLIT") for word in source.words):
        raise NotUsed("the case uses the names zzlit…")
    if lines and lines[0].startswith("\ufeff"):
        raise NotUsed("the case begins with a byte order mark")
    declarations: list[str] = []
    edits: list[Edit] = []
    for token in in_routines(source.tokens[first]):
        text = NUMBER.match(lines[token.place.line - 1], token.place.col - 1) if token.kind == "number" else None
        if text:
            kind = "byte" if token.value < 256 else "word" if token.value < 65536 else "long"
            declarations.append(f"{kind} zzlit{len(declarations)} = {text[0]}")
            edits.append((first, token.place.line, token.place.col, text[0], f"zzlit{len(edits)}"))
    files = dict(case.files)
    files[first] = [*declarations, *lines]
    edits = [(file, line + len(declarations), col, old, new) for file, line, col, old, new in edits]
    return keep_same(case, "literals", files, edits, before, folder, slow)


GREEDY: dict[str, Callable[[Source, Values, Path, bool], runner.Case]] = {"unconst": unconst, "literals": literals}
SLOW = 1.0                                              # seconds of the interpreter for one case, above them a case is slow


# All changes of a case that can be used.
def prepare(job: tuple[runner.Case, list[str], Path]) -> list[tuple[str, runner.Case | None, str]]:
    """(change, changed case or None, why it is not used)."""
    case, changes, folder = job
    try:
        source = read_source(case)
    except NotUsed as reason:
        return [(change, None, str(reason)) for change in changes]
    started = time.time()
    before = interpret(case, folder / "original") if INTERPRETED & set(changes) else None
    slow = time.time() - started > SLOW
    if isinstance(before, str):
        return [(change, None, f"the interpreter rejects the case: {before}") for change in changes]
    prepared: list[tuple[str, runner.Case | None, str]] = []
    for change in changes:
        try:
            if change in GREEDY:
                if before is None:
                    raise NotUsed("the interpreter cannot tell the values")
                prepared.append((change, GREEDY[change](source, before, folder, slow), ""))
                continue
            if change == "zero-page":                   # one program for every start of the zero page
                for start in ZPSTARTS:
                    name = change if len(ZPSTARTS) == 1 else f"{change}-{start}"
                    prepared.append((change, as_case(case, name, zero_page(source, start)), ""))
                continue
            changed = as_case(case, change, CHANGES[change](source))
            if change in INTERPRETED and before is not None:
                problem = same_values(before, interpret(changed, folder / change), case, changed)
                if problem:
                    raise NotUsed(problem)
            prepared.append((change, changed, ""))
        except NotUsed as reason:
            prepared.append((change, None, str(reason)))
    return prepared


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

# Command line.
def parse_arguments():
    parser = argparse.ArgumentParser(description="Changes of the cases that must not change their results.")
    parser.add_argument("case", nargs="*", help="FILE or FILE:CASE of tests/cases without .zap, also with * and ?")
    parser.add_argument("--change", choices=ALL, action="append", help="only this change (several are possible)")
    parser.add_argument("--jobs", type=int, default=os.cpu_count() or 1, help="programs at the same time (default: number of CPUs)")
    parser.add_argument("--keep", type=Path, metavar="DIR", help="keep the changed programs and their code in this directory")
    parser.add_argument("--verbose", action="store_true", help="list the changes that are not used, with the reason")
    parser.add_argument("--zpstart", default="0xE0", help="starts of the zero page for zero-page, with commas (default: 0xE0)")
    return parser.parse_args()


def main() -> int:
    options = parse_arguments()
    ZPSTARTS[:] = [start.strip() for start in options.zpstart.split(",") if start.strip()]
    changes = options.change or ALL
    started = time.time()
    try:
        cases = [case for case in runner.select_cases(options.case, runner.CASES)
                 if case.values and not case.fails and not case.compile_only and not case.messages]
    except runner.CaseError as error:
        sys.exit(str(error))
    failed: dict[str, int] = dict.fromkeys(changes, 0)
    used: dict[str, int] = dict.fromkeys(changes, 0)
    unused: dict[str, dict[str, int]] = {change: {} for change in changes}
    with contextlib.ExitStack() as stack:
        folder = options.keep.resolve() if options.keep else Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="zap_invariance_")))
        folder.mkdir(parents=True, exist_ok=True)
        jobs = [(case, changes, folder / "interpreter" / case.path.stem / case.name) for case in cases]
        changed: list[runner.Case] = []
        context = multiprocessing.get_context("fork" if runner.CAN_FORK else "spawn")
        with context.Pool(max(1, options.jobs)) as pool:
            for (case, _, _), prepared in zip(jobs, pool.imap(prepare, jobs)):
                for change, program, reason in prepared:
                    if program is not None:
                        changed.append(program)
                        continue
                    short = re.sub(r"\S+\.zap:\d+:\d+: |'[^']*'|\d+", "…", reason)
                    unused[change][short] = unused[change].get(short, 0) + 1
                    if options.verbose:
                        print(f"   {case.title}~{change}: {reason}")
        for program, results in runner.run_all(changed, max(1, options.jobs), runner.ROOT, folder, list(runner.VARIANTS)):
            change = program.name.rsplit("~", 1)[1]
            change = "zero-page" if change.startswith("zero-page") else change
            problems = runner.describe(results)
            if change in ("zero-page", "dead-code", "literals") and any("ero page" in problem for problem in problems):
                unused[change]["the zero page is too small"] = unused[change].get("the zero page is too small", 0) + 1
                continue
            used[change] += 1
            if problems:
                failed[change] += 1
                print(f"❌ {program.title}  ({runner.shown_path(program.path)}:{program.line})")
                for problem in problems:
                    print(f"    {problem}", flush=True)
    print(f"\n{'change':<22}{'programs':>9}{'failed':>8}{'not used':>10}")
    for change in changes:
        print(f"{change:<22}{used[change]:>9}{failed[change]:>8}{sum(unused[change].values()):>10}")
    if options.verbose:
        for change in changes:
            for reason, count in sorted(unused[change].items(), key=lambda item: -item[1]):
                print(f"   {change}: {count} × {reason}")
    total = sum(failed.values())
    print(f"{'❌' if total else '✅'} {len(cases)} cases, {sum(used.values())} changed programs in 4 variants, {total} failed, {time.time() - started:.0f} s")
    return int(total > 0)


if __name__ == "__main__":
    sys.exit(main())
