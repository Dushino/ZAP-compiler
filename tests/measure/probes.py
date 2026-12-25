# The author of this software stands in solidarity with 🇺🇦 Ukraine.
# We believe in a world where international borders are respected and human rights are upheld.
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.
"""Which programs can a planted fault concern at all?

A fault that nobody notices would have to be tried with every program that runs its line, although its expression mostly has
the same value as the unchanged one.  Here all programs are compiled once with the unchanged compiler, and every changed
expression is evaluated beside the unchanged one: a program in which both always had the same value is compiled in the same way
with the fault.  Only the other programs are left for faults.try_fault().

This needs expressions without side effects (all functions that they call are in PURE); a fault in another expression or in a
statement concerns every program that comes to it.  That the probes themselves change nothing is checked with every program: its
code must be the one of the reference.
"""
import ast
import collections
import copy
import sys
import types
from pathlib import Path
from typing import Any, Callable, Iterator

import suites
from suites import Test

import run_cases

Item = tuple[str, str]                  # (test, variant)
# The optimiser: long loops of analysis, and expressions that nearly always call only functions without side effects
FILES = {"regopt.py", "asm_flow.py", "asm_model.py"}
SECONDS = 3.0                           # programs for one process: about this much time
# Functions and methods without side effects (or with one that only keeps the result for the next call)
PURE = {"abs", "all", "any", "bool", "cast", "dict", "enumerate", "frozenset", "int", "isinstance", "len", "list", "max", "min", "next",
        "range", "reversed", "set", "sorted", "str", "tuple", "zip",
        "copy", "endswith", "get", "group", "items", "keys", "lower", "lstrip", "match", "rstrip", "split", "startswith", "strip", "union",
        "upper", "values", "bisect_left",
        "effects", "is_imm", "mem_rw", "needed_before", "split_instruction", "stores_only", "use_def",
        "_key", "_keys_read_by", "_mem_live", "_mem_union", "_shift", "_sum", "_transfer", "fresh", "known_src_value", "nz_ok", "resolve", "state"}

concerned: set[int] = set()             # the faults that can matter in the program that is being compiled


# In the changed module: the value of an expression, compared with the values that the faults would give.
def zz_probe(value: Any, truth: bool, places: list[int], others: tuple[Callable[[], Any], ...]) -> Any:
    """truth: only the truth value is used (the condition of an IF).  Anything that cannot be compared counts as another value.
    (The name must not begin with two underscores, which Python changes inside of a class.)"""
    for place, other in zip(places, others):
        if place not in concerned:
            try:
                new = other()
                same = (bool(new) == bool(value) if truth
                        else type(new) is type(value) and not isinstance(value, types.GeneratorType) and bool(new == value))
            except Exception:                                   # the fault would end the compiler here  # noqa: BLE001
                same = False
            if not same:
                concerned.add(place)
    return value


# In the changed module: the program has come to these faults.
def zz_reach(places: list[int]) -> None:
    concerned.update(places)


# The whole expressions of all statements: (statement, field, index in a list or None, expression).
def expressions(tree: ast.Module) -> Iterator[tuple[ast.stmt, str, int | None, ast.expr]]:
    """Always in the same order for the same source."""
    for statement in ast.walk(tree):
        if isinstance(statement, ast.stmt) and not isinstance(statement, (ast.FunctionDef, ast.ClassDef)):
            for field, value in ast.iter_fields(statement):
                for i, entry in enumerate(value if isinstance(value, list) else [value]):
                    if isinstance(entry, ast.expr):
                        yield statement, field, i if isinstance(value, list) else None, entry


# Replace an expression of a statement.
def put(statement: ast.stmt, field: str, i: int | None, new: ast.expr) -> None:
    if i is None:
        setattr(statement, field, new)
    else:
        getattr(statement, field)[i] = new


# Nothing but its value counts.
def is_pure(expression: ast.expr) -> bool:
    """A target of an assignment is not an expression with a value."""
    for node in ast.walk(expression):
        if isinstance(node, ast.Call) and (node.func.id if isinstance(node.func, ast.Name) else getattr(node.func, "attr", "")) not in PURE:
            return False
        if isinstance(node, (ast.NamedExpr, ast.Yield, ast.YieldFrom, ast.Await, ast.Starred)):
            return False
    return True


# The source with a probe at the place of every wanted fault.
def instrument(source: str, wanted: list[int], possible_faults: Callable[..., list]) -> tuple[ast.Module, set[int]]:
    """wanted: positions in the list of faults.possible_faults(tree, source=…): (fault, function that plants it, changed node).
    Also returns the faults without a probe (in a target, a default value …), which concern every program."""
    tree = ast.parse(source)
    changed: dict[int, list[tuple[int, ast.expr]]] = collections.defaultdict(list)          # expression → faults
    reached: dict[int, list[int]] = collections.defaultdict(list)                           # statement → faults
    unknown: set[int] = set()
    waiting = wanted
    while waiting:                      # a fresh tree for the next fault of the expressions with several faults
        other = ast.parse(source)
        faults, places = possible_faults(other, source=source), list(expressions(other))
        owner = {id(node): n for n, place in enumerate(places) for node in ast.walk(place[3])}
        tests = {id(statement): n for n, (statement, field, _, _) in enumerate(places) if field == "test"}
        statements = {id(node): n for n, node in enumerate(node for node in ast.walk(other) if isinstance(node, ast.stmt))}
        now: dict[int, int] = {}
        left = []
        for position in waiting:
            fault, apply, node = faults[position]
            n = owner.get(id(node), tests.get(id(node)))
            if fault.change == "delete the statement":
                reached[statements[id(node)]].append(position)
            elif n is None:
                unknown.add(position)
            elif n in now:
                left.append(position)
            else:
                now[n] = position
                apply()
        for n, position in now.items():
            statement, field, i, _ = places[n]
            changed[n].append((position, getattr(statement, field) if i is None else getattr(statement, field)[i]))
        waiting = left
    statement_of = {id(node): n for n, node in enumerate(node for node in ast.walk(tree) if isinstance(node, ast.stmt))}
    for n, (statement, field, i, expression) in enumerate(list(expressions(tree))):
        if n not in changed:
            continue
        positions = ast.List([ast.Constant(position) for position, _ in changed[n]], ast.Load())
        if not isinstance(getattr(expression, "ctx", ast.Load()), ast.Load):
            unknown |= {position for position, _ in changed[n]}
            continue
        if is_pure(expression) and all(is_pure(new) for _, new in changed[n]):
            others = [ast.Lambda(ast.arguments([], [], None, [], [], None, []), copy.deepcopy(new)) for _, new in changed[n]]
            new = ast.Call(ast.Name("zz_probe", ast.Load()), [expression, ast.Constant(field == "test"), positions, ast.Tuple(list(others), ast.Load())], [])
        else:
            new = ast.BoolOp(ast.Or(), [ast.Call(ast.Name("zz_reach", ast.Load()), [positions], []), expression])
        put(statement, field, i, ast.copy_location(new, expression))
    for parent in list(ast.walk(tree)):
        for name in ("body", "orelse", "finalbody"):
            block = getattr(parent, name, None)
            if not isinstance(block, list):     # (the body of a lambda or of `a if b else c` is an expression)
                continue
            for i, statement in reversed(list(enumerate(block))):
                positions = reached.get(statement_of.get(id(statement), -1))
                if positions:
                    call = ast.Call(ast.Name("zz_reach", ast.Load()), [ast.List([ast.Constant(p) for p in positions], ast.Load())], [])
                    block.insert(i, ast.copy_location(ast.Expr(call), statement))
    return ast.fix_missing_locations(tree), unknown


# Compile some programs with the probes.
def probe_job(items: list[Item], tests: dict[str, Test], reference: dict, compiler, folder: Path) -> list[tuple[Item, list[int], bool]]:
    """(program, faults that concern it, the code is the one of the reference)"""
    folder.mkdir(parents=True, exist_ok=True)
    answer = []
    for name, variant in items:
        concerned.clear()
        _, code_file = suites.compile_test(tests[name], variant, compiler, folder)
        code = suites.bare_code(code_file) if code_file else None
        answer.append(((name, variant), sorted(concerned), code == reference["tests"][name][variant]["code"]))
    return answer


# The programs that every fault of a file can concern: position of the fault → programs.
def concerned_programs(file: str, wanted: list[int], items: list[Item], tests: dict[str, Test], reference: dict, directory: Path, folder: Path, jobs: int,
                       possible_faults: Callable[..., list]) -> dict[int, set[Item]]:
    """items: programs that run the lines of the faults.  In processes of their own, because the changed compiler stays loaded."""
    source = (directory / file).read_text(encoding="utf-8-sig")
    tree, unknown = instrument(source, wanted, possible_faults)
    for name, module in list(sys.modules.items()):
        if getattr(module, "__file__", None) and Path(str(module.__file__)).parent == directory:
            del sys.modules[name]
    if str(directory) not in sys.path:
        sys.path.insert(0, str(directory))
    module = types.ModuleType(file[:-3])
    module.__file__ = str(directory / file)
    module.__dict__.update(zz_probe=zz_probe, zz_reach=zz_reach)
    sys.modules[file[:-3]] = module
    concerned.clear()
    exec(compile(tree, str(directory / file), "exec"), module.__dict__)
    unknown |= concerned                                        # a value that belongs to the module concerns every program
    compiler = run_cases.load_compiler(directory)
    seconds = {(name, variant): reference["tests"][name][variant]["seconds"] for name, variant in items}
    parts: list[list[Item]] = [[]]
    for item in sorted(items, key=lambda item: -seconds[item]):                # the long ones first, each of them alone
        parts[-1].append(item)
        if sum(seconds[entry] for entry in parts[-1]) > SECONDS:
            parts.append([])
    result: dict[int, set[Item]] = {position: set(items) if position in unknown else set() for position in wanted}
    work = [(part, tests, reference, compiler, folder / f"probe{n}") for n, part in enumerate(parts) if part]
    for _, answer, problem in run_cases.run_jobs(probe_job, work, jobs, 3600):
        if answer is None:
            raise RuntimeError(f"the probes fail: {problem}")
        for item, positions, same in answer:
            if not same:
                raise RuntimeError(f"the probes change the code of {item}: a function in PURE has a side effect")
            for position in positions:
                result[position].add(item)
    return result
