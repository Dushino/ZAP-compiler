#!/usr/bin/env python3
# The author of this software stands in solidarity with 🇺🇦 Ukraine.
# We believe in a world where international borders are respected and human rights are upheld.
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.
"""Damaged programs (step 18 of TEST_PLAN.md).

    python3 tests/check_damage.py                       every case, 8 damages of each one
    python3 tests/check_damage.py --count 30 --seed 5 loops
    python3 tests/check_damage.py --verbose             also the damages that both reject in different lines

A token of the first file of a case is deleted, doubled, exchanged with the next one or replaced by another token of the file.  The
compiler has to reject the damaged program with an error at a place of the source, or write code that ca65 and ld65 accept (default
and -6502 -O1); it never ends with a Python exception and never hangs.  The interpreter (tests/zapref) is asked, too: a program
that one of them accepts and the other one rejects is a difference, which the language reference decides."""
import argparse
import contextlib
import os
import random
import re
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

import run_cases as runner
import zapref
from check_reference import OUTSIDE
from zapref.lexer import Lexer, Token

KINDS = ("delete", "double", "exchange", "replace")
SPANS = {                                               # the text of a token at its place
    "name": r"[A-Za-z][A-Za-z0-9_]*", "word": r"[A-Za-z][A-Za-z0-9_]*", "modifier": r"#[A-Za-z_][A-Za-z0-9_]*",
    "number": r"\$[0-9A-Fa-f]+|0[xX][0-9A-Fa-f]+|%[01]+|0[bB][01]+|\d+|'(?:\\.|[^'\\\n])*'",
    "text": r'"(?:\\.|[^"\\\n])*"',
}
CRASH = re.compile(r": error: \w*(Error|Exception|Interrupt|Iteration|Exit): |^Traceback")
ERROR = re.compile(r"^(.+?):(\d+):(\d+): error: ")
TIME_LIMIT = 30                                         # seconds for one damaged program


@dataclass
class Damaged:
    """A case with a damaged first file."""
    case: runner.Case
    number: int
    text: str                                           # the damaged first file
    what: str                                           # `delete 'to' at 5:15`

    @property
    def title(self) -> str:
        """For the report."""
        return f"{self.case.title} #{self.number}"


# Tokens of a text with their places in it.
def spans(text: str, case: runner.Case) -> list[tuple[int, int, Token]]:
    """(start, end, token) of the tokens that can be damaged: not assembler, directives and the end."""
    symbols = {"65C02", *(case.flags[k + 1].upper() for k, flag in enumerate(case.flags[:-1]) if flag == "-D")}
    try:
        tokens = Lexer(text, next(iter(case.files)), symbols).read()
    except zapref.Rejected:
        return []
    starts = [0] + [k + 1 for k, ch in enumerate(text) if ch == "\n"]
    found = []
    for token in tokens:
        if token.kind in ("asm", "directive", "end"):
            continue
        at = starts[token.place.line - 1] + token.place.col - 1
        pattern = SPANS.get(token.kind, re.escape(str(token.value)))
        match = re.compile(pattern).match(text, at)
        if match and match.end() > at:
            found.append((at, match.end(), token))
    return found


# Damages of a case.
def damage(case: runner.Case, count: int, seed: int) -> list[Damaged]:
    """count damaged programs, each one different from the case; the same seed gives the same ones."""
    text = case.text(next(iter(case.files.values()))).removeprefix("\ufeff")
    tokens = spans(text, case)
    if len(tokens) < 2:
        return []
    rng = random.Random(f"{seed} {case.title}")
    made: dict[str, Damaged] = {}
    for _ in range(count * 4):
        if len(made) >= count:
            break
        kind = rng.choice(KINDS)
        k = rng.randrange(len(tokens) - (kind == "exchange"))
        start, end, token = tokens[k]
        old = text[start:end]
        line, col = token.place.line, token.place.col
        if kind == "delete":
            new, what = text[:start] + text[end:], f"delete {old!r} at {line}:{col}"
        elif kind == "double":
            new, what = text[:end] + " " + old + text[end:], f"double {old!r} at {line}:{col}"
        elif kind == "exchange":
            start2, end2, _ = tokens[k + 1]
            other = text[start2:end2]
            new, what = text[:start] + other + text[end:start2] + old + text[end2:], f"exchange {old!r} and {other!r} at {line}:{col}"
        else:
            start2, end2, _ = rng.choice(tokens)
            other = text[start2:end2]
            new, what = text[:start] + other + text[end:], f"replace {old!r} at {line}:{col} by {other!r}"
        if new != text and new not in made:
            made[new] = Damaged(case, len(made) + 1, new, what)
    return list(made.values())


# Write the files of a damaged program.
def write(damaged: Damaged, folder: Path) -> Path:
    """The path of the first file."""
    folder.mkdir(parents=True, exist_ok=True)
    case = damaged.case
    for k, (name, lines) in enumerate(case.files.items()):
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(damaged.text if k == 0 else case.text(lines), encoding="utf-8", errors="surrogateescape")
    return folder / next(iter(case.files))


# Whether ca65 rejects a line of an asm block of the program, which the compiler copies as it is.
def from_asm_block(failed: str, code: Path, damaged: Damaged) -> bool:
    """The line of the message is compared with the lines of the asm blocks; in a copy of a routine its variables are named _NAME__HANDLER$X."""
    place = re.search(r"\.s(?::|\()(\d+)\)?: Error", failed)         # x.s:7: Error (newer versions), x.s(7): Error
    if not place:
        return False
    line = code.read_text(encoding="utf-8", errors="replace").splitlines()[int(place[1]) - 1].split(";")[0].strip()
    line = re.sub(r"__[A-Z0-9_]+\$", "$", line)
    symbols = {"65C02", "6502", *(f.upper() for k, f in enumerate(damaged.case.flags[1:]) if damaged.case.flags[k] == "-D")}
    try:
        tokens = Lexer(damaged.text, next(iter(damaged.case.files)), symbols).read()
    except zapref.Rejected:
        return False
    return bool(line) and any(line in (row.split(";")[0].strip() for row in str(t.value).splitlines()) for t in tokens if t.kind == "asm")


# What the interpreter says about a program.
def interpreter(damaged: Damaged, source: Path) -> zapref.Rejected | str | None:
    """The rejection, "accepted", or None when it cannot tell (assembler)."""
    flags = damaged.case.flags
    folders = runner.include_folders(damaged.case, source.parent)
    symbols = ["65C02", *(flags[k + 1] for k, flag in enumerate(flags[:-1]) if flag == "-D")]
    try:
        zapref.check(damaged.text, str(source), symbols, folders, "--module" in flags)
    except zapref.Rejected as answer:
        return answer
    except (zapref.NotYet, RecursionError):
        return None
    return "accepted"


# Compile, assemble and link a damaged program; ask the interpreter.
def examine(damaged: Damaged, folder: Path, headers: Path, compiler_directory: Path) -> tuple[str, str]:
    """(verdict, explanation); the verdicts: ok, crash, no place, not assembled, accepted by the compiler only, rejected by the
    compiler only, other line, not the language, assembler of the user, too large for the memory."""
    compiler = runner.LOADED[0] if runner.LOADED else runner.load_compiler(compiler_directory)
    source = write(damaged, folder)
    flags = runner.case_flags(damaged.case, folder)
    errors: list[str] = []
    for variant in ("default", "6502-O1"):
        code = folder / f"{variant}.s"
        status, output = runner.compile_case(compiler, [*runner.VARIANTS[variant], *flags, str(source), "-o", str(code)])
        lines = runner.message_lines(output, folder)
        crash = [line for line in lines if CRASH.search(line)]
        if crash:
            return "crash", f"[{variant}] {crash[0]}"
        errors = [line for line in lines if ": error: " in line]
        if status:
            if not errors:
                return "no place", f"[{variant}] ended with {status} without an error: {output.strip()[:200]}"
            place = ERROR.match(errors[0])
            files = {name: len(lines) for name, lines in damaged.case.files.items()} | {source.name: damaged.text.count("\n") + 1}
            if not place or Path(place[1]).name not in files or not 1 <= int(place[2]) <= files[Path(place[1]).name] + 1:
                if not any(sign in errors[0] for sign in OUTSIDE):
                    return "no place", f"[{variant}] {errors[0]}"
            break                                       # (the other variant rejects it as well)
        if "--module" not in damaged.case.flags and not damaged.case.compile_only:
            failed = runner.link_program(code, variant, headers)
            if failed and "overflows memory area" in failed:        # (ARR-12 allows 65535 bytes, the configuration has less RAM)
                return "too large for the memory", f"[{variant}] {failed.strip()[:300]}"
            if failed:
                return ("assembler of the user" if from_asm_block(failed, code, damaged) else "not assembled"), f"[{variant}] {failed.strip()[:300]}"
    answer = interpreter(damaged, source)
    if answer is None:
        return "ok", "the interpreter cannot tell"
    if errors and any(sign in errors[0] for sign in OUTSIDE):
        return "not the language", errors[0]
    if answer == "accepted":
        return ("rejected by the compiler only", errors[0]) if errors else ("ok", "accepted by both")
    assert isinstance(answer, zapref.Rejected)
    if not errors:
        return "accepted by the compiler only", f"the interpreter: {answer}"
    place = ERROR.match(errors[0])
    same = place and Path(place[1]).name == Path(answer.place.file).name and place[2] == str(answer.place.line)
    return ("ok", "rejected by both") if same else ("other line", f"{errors[0]}  /  the interpreter: {answer}")


# Command line.
def parse_arguments():
    parser = argparse.ArgumentParser(description="Damaged programs: an error with a place or code that the assembler accepts.")
    parser.add_argument("case", nargs="*", help="FILE or FILE:CASE of tests/cases without .zap, also with * and ?")
    parser.add_argument("--count", type=int, default=8, help="damaged programs of every case (default: 8)")
    parser.add_argument("--seed", type=int, default=1, help="the same seed gives the same damages (default: 1)")
    parser.add_argument("--jobs", type=int, default=os.cpu_count() or 1, help="programs at the same time (default: number of CPUs)")
    parser.add_argument("--keep", type=Path, metavar="DIR", help="keep the damaged programs and their code in this directory")
    parser.add_argument("--verbose", action="store_true", help="also print the programs that both reject in different lines")
    return parser.parse_args()


SHOWN = ("crash", "hangs", "no place", "not assembled", "accepted by the compiler only", "rejected by the compiler only")


def main() -> int:
    options = parse_arguments()
    started = time.time()
    try:
        cases = runner.select_cases(options.case, runner.CASES)
    except runner.CaseError as error:
        sys.exit(str(error))
    programs = [damaged for case in cases for damaged in damage(case, options.count, options.seed)]
    counts: dict[str, int] = {}
    with contextlib.ExitStack() as stack:
        folder = options.keep.resolve() if options.keep else Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="zap_damage_")))
        folder.mkdir(parents=True, exist_ok=True)
        runner.make_headers(folder)
        if runner.CAN_FORK:
            runner.LOADED = runner.load_compiler(runner.ROOT), None
        jobs = [(d, folder / d.case.path.stem / d.case.name / str(d.number), folder, runner.ROOT) for d in programs]
        for index, result, problem in runner.run_jobs(examine, jobs, max(1, options.jobs), TIME_LIMIT):
            damaged = programs[index]
            verdict, explanation = result if result else ("hangs" if "not finished" in problem else "crash", problem)
            counts[verdict] = counts.get(verdict, 0) + 1
            if verdict in SHOWN or options.verbose and verdict != "ok":
                print(f"❌ {damaged.title} {verdict}: {damaged.what}  ({os.path.relpath(damaged.case.path)}:{damaged.case.line})")
                print(f"    {explanation}", flush=True)
    failed = sum(counts.get(verdict, 0) for verdict in SHOWN)
    print(", ".join(f"{verdict}: {count}" for verdict, count in sorted(counts.items(), key=lambda item: -item[1])))
    print(f"{'❌' if failed else '✅'} {len(cases)} cases, {len(programs)} damaged programs, {failed} failed, {time.time() - started:.0f} s")
    return int(failed > 0)


if __name__ == "__main__":
    sys.exit(main())
