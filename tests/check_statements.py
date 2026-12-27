#!/usr/bin/env python3
# The author of this software stands in solidarity with 🇺🇦 Ukraine.
# We believe in a world where international borders are respected and human rights are upheld.
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.
"""Every kind of value in every place of a statement, the compiler against the reference interpreter (tests/zapref).

    python3 tests/check_statements.py                    all programs (about 100000, 5 minutes)
    python3 tests/check_statements.py loops places       only these groups: loops, places, assignments, operators
    python3 tests/check_statements.py --count 3000       some of them, chosen by --seed

A program has one statement: both have to accept it, or to reject it in the same line, and the values of all variables have to be equal.
The seed also decides which of the four variants a program is compiled in, and where the result of an operator goes to.
Such programs find what random programs do not: those contain only correct statements, and few pointers, strings and constants."""
import argparse
import contextlib
import os
import random
import shutil
import sys
import tempfile
from collections.abc import Iterator
from pathlib import Path

import check_reference as reference
import run_cases as runner

DECLARATIONS = """struct Pt
    byte x
    word y
end
enum Col
    RED
    BLUE = 200
end
const byte KB = 0
const word KW = 5
const long KL = 70000
const byte ^KP = $0610
port byte PR @$0620
byte b, i, r
word w
long l
byte ^p
word ^pw
Pt ^ps
byte arr[8]
word wa[4]
Pt one, two[3]
volatile word vw
word ^pa[2]
func byte fb()
    return 3
end
func long fl()
    return 4
end
func byte ^fp()
    return @arr[2]
end
"""
START = """    b = 1
    i = 1
    r = 0
    w = 2
    l = 3
    PR = 1
    vw = 4
    p = @arr
    pw = @wa
    ps = @two
    pa[0] = @wa
    pa[1] = @wa[1]
    arr[1] = 2
    wa[1] = 3
    one = {1, 2}
    two[1] = {3, 4}
"""
POINTERS = ("p", "pw", "ps", "pa[1]")
TARGETS = ("b", "w", "l", *POINTERS, "PR", "vw", "arr[1]", "wa[i]", "one.y", "two[i].x", "p^", "ps^.y", "pw^", "ps^", "p[1]", "pw[i]", "two[1]",
           "arr", "one", "KB", "fb()")
VALUES = ("0", "1", "-1", "4", "300", "-300", "70000", "$90004", "$123456789", "KB", "KW", "KL", "KP", "Col.RED", "Col.BLUE", "b", "w", "l", *POINTERS, "PR",
          "vw", "arr", "arr[i]", "wa", "@arr[1]", "@b", "one", "one.y", "fb()", "fl()", "fp()", "low(w)", "loww(l)", "w == 2", "!b", "-5 >> 1",
          "(5 - 15) / 5", "~0", "b + 1", "l + 1", "w * 300", "p - @arr", "@b - @arr", "@wa[3] - @wa", "@wa[3] - @wa - 4", "@main", '"ab"', "'a'", "p^", "pw^", "p + 1", "-b", "~w",
          "1 / (KB + 0)", "peek(p)", "sizeof(Pt)", "b && w", "KL >> 16")
COMPUTING = ("+", "-", "*", "/", "%", "&", "|", "^", "<<", ">>")
OPERATORS = (*COMPUTING, "==", "!=", "<", ">", "<=", ">=", "&&", "||")
RESULTS = ("l = {}", "b = {}", "w = {}", "if {}\n        r = 1\n    end")
STATEMENTS = (
    "if {}\n        r = 1\n    end", "while {}\n        r = 1\n        break\n    end",
    "repeat\n        r += 1\n        if r == 3\n            break\n        end\n    until {}",
    "switch {}\n        case 1\n            r = 1\n        default\n            r = 2\n    end",
    "switch w\n        case {}\n            r = 1\n        default\n            r = 2\n    end", "switch b\n        case 7, {}\n            r = 1\n    end",
    "switch l\n        case {}\n            r = 1\n    end", "r = arr[{}]", "r = p[{}]", "w = wa[{}]", "r = two[{}].x", "arr[{}] = 1", "pw[{}] = 1",
    "poke({}, 1)", "poke($0610, {})", "r = peek({})", "b = low({})", "b = high({})", "w = loww({})", "w = highw({})", "l = -{}", "l = ~{}", "r = !{}",
    "one = {{1, {}}}", "one = {{{}, 1}}", "l = ({})^", "p = @{}", "r = sizeof({})", "byte lo[2] = {{{}, 1}}\n    r = lo[0]",
    "long lo[2] = {{{}, 1}}\n    l = lo[0]", "word lo = {}\n    w = lo", "const word lo = {}\n    w = lo", "const byte lo[2] = {{{}, 1}}\n    r = lo[i]",
    "static byte lo = {}\n    r = lo", "byte lo[{}]\n    lo[0] = 1\n    r = lo[0]", "l = b + ({} == 0)")
GLOBALS = ("byte g[2] = {{{}, 1}}", "word g[2] = {{{}, 1}}", "const byte g[2] = {{{}, 1}}", "const word g[2] = {{{}, 1}}", "const long g[2] = {{{}, 1}}",
           "const byte g = {}", "const long g = {}", "word g = {}", "byte ^g = {}", "byte ^g[1] = {{{}}}", "Pt g = {{1, {}}}", "const Pt g = {{{}, 1}}",
           "byte g[{}]", "byte g @ {}", "enum G\n    X = {}\nend")
TYPES = ("byte", "word", "long", "byte ^", "word ^", "Pt", "Pt ^")


# A whole program.
def program(statement: str, declaration: str = "") -> str:
    """statement: the body of main behind the values of the variables; declaration: in front of main."""
    return f"{DECLARATIONS}{declaration}proc main()\n{START}    {statement}\nend\n"


# Heads of loops: every variable, bound and step.
def loops(_turn: int) -> Iterator[str]:
    """The pairs of bound and step for the variables that are names; `break`: also loops that never end run."""
    for target in TARGETS:
        start, bound = ("@arr", "@arr[4]") if target in POINTERS else ("1", "9")
        heads = [part for value in VALUES for part in (f"{value} to {bound}", f"{start} to {value}", f"{start} to {bound} step {value}")]
        if target in ("b", "w", "l", "p", "pw"):
            heads += [f"{start} to {value} step {step}" for value in VALUES for step in VALUES]
        yield from (program(f"for {target} = {head}\n        r += 1\n        break\n    end") for head in heads)


# Every other place of a value, but no assignment.
def places(_turn: int) -> Iterator[str]:
    """Conditions, selectors and labels, indices, built-ins, lists, initial values, sizes, arguments, default values, results."""
    for value in VALUES:
        yield from (program(statement.format(value)) for statement in STATEMENTS)
        yield from (program("r = 1", declaration.format(value) + "\n") for declaration in GLOBALS)
        for kind in TYPES:
            yield program(f"f({value})", f"proc f({kind} z)\n    r = 1\nend\n")
            yield program(f"f({value}, 2)", f"proc f({kind} z, byte q)\n    r = q\nend\n")
            yield program("f()", f"proc f({kind} z = {value})\n    r = 1\nend\n")
            yield program("f()", f"func {kind} f()\n    return {value}\nend\n")


# target = value, target op= value
def assignments(_turn: int) -> Iterator[str]:
    """All targets, also those that are none."""
    for target in TARGETS:
        for value in VALUES:
            yield from (program(f"{target} {op}= {value}") for op in ("", *COMPUTING))


# Every operator with every pair of values.
def operators(turn: int) -> Iterator[str]:
    """The result goes to another place in every turn."""
    for k, (left, op, right) in enumerate((left, op, right) for left in VALUES for op in OPERATORS for right in VALUES):
        yield program(RESULTS[(k + turn) % len(RESULTS)].format(f"{left} {op} {right}"))


GROUPS = {"loops": loops, "places": places, "assignments": assignments, "operators": operators}


# Compare one program.
def examine(text: str, title: str, variant: str, folder: Path, headers: Path) -> tuple[str, list[str], int]:
    """The answer of check_reference.examine(): same, DIFFERENT, other line …  The files are deleted at once: /tmp can be a part of the memory."""
    case = runner.Case(title, Path("statement.zap"), 1, files={"statement.zap": text.splitlines()})
    answer = reference.examine(reference.Program(title, case, case.path), folder, headers, variant)
    shutil.rmtree(folder, ignore_errors=True)
    return answer


# The statement of a program in one line.
def shown(text: str) -> str:
    """With the declaration in front of main when there is one."""
    declaration, body = text[len(DECLARATIONS):].split("proc main()\n")
    return " / ".join(line.strip() for line in (declaration + body[len(START):]).splitlines()[:-1])


# Compare all programs of a group, or some of them.
def check_group(name: str, count: int, seed: int, jobs: int, folder: Path) -> int:
    """Returns the number of differences."""
    texts = [*GROUPS[name](seed)]
    chosen = sorted(random.Random(seed).sample(range(len(texts)), min(count or len(texts), len(texts))))
    variants = [*runner.VARIANTS]
    arguments = [(texts[k], f"{name}:{k}", variants[(k // 4 + k + seed) % 4], folder / str(n), folder) for n, k in enumerate(chosen)]
    different, accepted = 0, 0
    for index, result, problem in runner.run_jobs(examine, arguments, jobs, runner.TIME_LIMIT):
        text, title, variant = arguments[index][:3]
        answer, problems, _compared = result or ("DIFFERENT", [problem], 0)
        accepted += answer in ("same", "nothing to compare") and not problems
        if answer in ("DIFFERENT", "other line"):
            different += 1
            print(f"❌ {title} [{variant}] {shown(text)}", *problems, sep="\n    ", flush=True)
    print(f"{'❌' if different else '✅'} {name}: {len(chosen)} programs, {accepted} of them run with the same values, {different} different", flush=True)
    return different


# Command line.
def main() -> int:
    parser = argparse.ArgumentParser(description="Every kind of value in every place of a statement against the reference interpreter.")
    parser.add_argument("group", nargs="*", metavar="GROUP", help=f"{', '.join(GROUPS)} (default: all)")
    parser.add_argument("--count", type=int, default=0, help="programs of every group (default: all)")
    parser.add_argument("--seed", type=int, default=1, help="another seed exchanges the variants of the programs (default: 1)")
    parser.add_argument("--jobs", type=int, default=os.cpu_count() or 1)
    options = parser.parse_args()
    if unknown := set(options.group) - set(GROUPS):
        parser.error(f"unknown group: {', '.join(sorted(unknown))}")
    different, groups = 0, options.group or [*GROUPS]
    with contextlib.ExitStack() as stack:
        folder = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="zap_statements_")))
        runner.LOADED = runner.load_compiler(runner.ROOT), runner.load_simulator()
        runner.make_headers(folder)
        for name in groups:
            different += check_group(name, options.count, options.seed, max(1, options.jobs), folder)
    print(f"{'❌' if different else '✅'} all groups: {different} different" if len(groups) > 1 else "", end="\n" * (len(groups) > 1))
    return int(different > 0)


if __name__ == "__main__":
    sys.exit(main())
