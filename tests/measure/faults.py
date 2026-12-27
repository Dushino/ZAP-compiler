# The author of this software stands in solidarity with 🇺🇦 Ukraine.
# We believe in a world where international borders are respected and human rights are upheld.
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.
"""Planted faults: one small change in the sources of the compiler, then all tests that run this place.

A test notices the fault when a message, the result, or the size or speed of a program is not as expected.  A fault that
nobody notices is a gap in the tests, or it changes nothing that matters; those are listed in harmless.lst with the reason.
The faults of the optimiser that the first programs do not notice are tried only with the programs that they can concern (probes.py).
"""
import ast
import bisect
import collections
import copy
import functools
import hashlib
import os
import shutil
import sys
import types
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterator

import suites
from suites import ROOT, Test

import metrics
import probes
import run_cases

Item = tuple[str, str]          # (test, variant)
LOADING = 1                     # bit of the places that run when the compiler is loaded, see measure.make_reference()
FIRST, PART = 12, 60            # programs in the first and in the other parts of the work for one fault
PROBED = 3                      # so many faults of a file have to be left for the pass of probes.py over all programs to be worth it
HARMLESS = Path(__file__).resolve().parent / "harmless.lst"
SKIPPED = {"ast_nodes.py", "version.py"}             # declarations only
MEMORY = 1 << 30                                        # limit of one compilation: a fault can make an endless list
AREAS = {"front end": ("tokenizer", "token_types", "parser", "preprocessor", "module_system", "module_names", "compiler", "errors", "cfgparser"),
         "semantics": ("sema", "sema_expr", "sema_routine", "sema_shared", "sema_types", "symbols", "constfold", "constants", "initializers"),
         "optimiser": ("regopt", "asm_flow", "asm_model", "asm_blocks", "jumps", "dce")}

SWAPS: dict[type, type] = {ast.Eq: ast.NotEq, ast.NotEq: ast.Eq, ast.Lt: ast.LtE, ast.LtE: ast.Lt, ast.Gt: ast.GtE, ast.GtE: ast.Gt,
                           ast.Is: ast.IsNot, ast.IsNot: ast.Is, ast.In: ast.NotIn, ast.NotIn: ast.In}
RUNTIME = "runtime.py"                                  # its texts are assembler
BRANCHES = {"BCC": "BCS", "BCS": "BCC", "BEQ": "BNE", "BNE": "BEQ"}


@dataclass
class Fault:
    """One change; key does not contain line numbers, so it stays the same when other code moves."""
    file: str
    line: int
    function: str
    source: str             # the line without its indentation
    change: str
    count: int = 1          # the same change in the same line of the same function: 1, 2, …

    @property
    def key(self) -> str:
        """As in harmless.lst."""
        return f"{self.file} | {self.function} | {self.source} | {self.change}" + (f" #{self.count}" if self.count > 1 else "")


# Part of the compiler that a file belongs to.
def area(file: str) -> str:
    """Everything that is not listed generates code."""
    return next((name for name, files in AREAS.items() if file[:-3] in files), "code generation")


# emit("; text") and emit(""): a comment or an empty line in the generated code.
def is_comment(statement: ast.stmt) -> bool:
    """Its loss changes nothing that a test could check."""
    call = statement.value if isinstance(statement, ast.Expr) else None
    if not (isinstance(call, ast.Call) and getattr(call.func, "attr", "") == "emit" and call.args):
        return False
    text = call.args[0].values[0] if isinstance(call.args[0], ast.JoinedStr) and call.args[0].values else call.args[0]
    return isinstance(text, ast.Constant) and isinstance(text.value, str) and (not text.value or text.value.lstrip().startswith(";"))


# Possible faults of an assembler text: (line, label in front of it, instruction, change, changed text).
def assembler_faults(text: str) -> Iterator[tuple[int, str, str, str, str]]:
    """Without one instruction or one byte of `ZERO a b …`, the opposite branch, another number."""
    lines, label = text.split("\n"), ""
    for i, line in enumerate(lines):
        code = line.strip()
        op, *operands = code.split() or [""]
        if code.endswith(":"):
            label = code[:-1]
        elif code and code[0] not in ";{":
            changes = [("delete the instruction", "")]
            if op == "ZERO":
                changes += [(f"without {operand}", " ".join([op, *operands[:k], *operands[k + 1:]])) for k, operand in enumerate(operands) if len(operands) > 1]
            if op in BRANCHES:
                changes.append((f"{op} -> {BRANCHES[op]}", " ".join([BRANCHES[op], *operands])))
            if operands and operands[0].startswith("#"):
                number = operands[0][1:]
                new = f"${int(number[1:], 16) + 1 & 255:02X}" if number[0] == "$" else str(int(number) + 1)
                changes.append((f"{number} -> {new}", f"{op} #{new}"))
            yield from ((i, label, code, change, "\n".join([*lines[:i], new_line, *lines[i + 1:]])) for change, new_line in changes)


# All possible faults of one file: the fault, the function that puts it into the tree and the node that it changes.
def possible_faults(tree: ast.Module, source: str, file: str) -> list[tuple[Fault, Callable[[], None], ast.AST]]:
    """Conditions, operators, numbers, statements without a result, instructions of the runtime routines."""
    found: list[tuple[int, int, str, str, Callable[[], None], ast.AST]] = []
    lines = source.splitlines()

    def visit(node: ast.AST, function: str) -> None:
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            function = f"{function}.{node.name}" if function else node.name

        def add(place: Any, change: str, apply: Callable[[], None]) -> None:
            found.append((place.lineno, place.col_offset, function, change, apply, place if change == "delete the statement" else node))

        for name, value in ast.iter_fields(node):
            if isinstance(value, list) and name in ("body", "orelse", "finalbody") and not isinstance(node, (ast.Module, ast.ClassDef)):
                for i, statement in enumerate(value):
                    if is_comment(statement):
                        continue
                    skip: Callable[[], None] = lambda value=value, i=i, statement=statement: value.__setitem__(i, ast.copy_location(ast.Pass(), statement))
                    if isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Call) or isinstance(statement, ast.AugAssign):
                        add(statement, "delete the statement", skip)
                    elif isinstance(statement, (ast.Return, ast.Continue, ast.Break)) and isinstance(node, ast.If) and len(value) == 1:
                        add(statement, "delete the statement", skip)
        if isinstance(node, ast.Compare) and type(node.ops[0]) in SWAPS:
            new = SWAPS[type(node.ops[0])]
            add(node, f"{type(node.ops[0]).__name__} -> {new.__name__}", lambda: node.ops.__setitem__(0, new()))
        elif isinstance(node, ast.BoolOp):
            for i, operand in enumerate(node.values):
                rest = node.values[:i] + node.values[i + 1:]
                add(operand, f"without operand {i + 1} of '{'and' if isinstance(node.op, ast.And) else 'or'}'",
                    lambda rest=rest: setattr(node, "values", rest if len(rest) > 1 else rest + [copy.deepcopy(rest[0])]))
        elif isinstance(node, (ast.If, ast.While, ast.IfExp)):
            add(node.test, "opposite condition", lambda: setattr(node, "test", ast.copy_location(ast.UnaryOp(ast.Not(), node.test), node.test)))
        elif isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub)):
            texts = (isinstance(side, (ast.JoinedStr, ast.List)) or isinstance(side, ast.Constant) and isinstance(side.value, str) for side in (node.left, node.right))
            if not any(texts):
                add(node, "+ <-> -", lambda: setattr(node, "op", ast.Sub() if isinstance(node.op, ast.Add) else ast.Add()))
        elif isinstance(node, ast.Constant) and type(node.value) is int:
            number = node.value
            add(node, f"{number} -> {number + 1}", lambda: setattr(node, "value", number + 1))
        elif isinstance(node, ast.Constant) and type(node.value) is bool:
            truth = node.value
            add(node, f"{truth} -> {not truth}", lambda: setattr(node, "value", not truth))
        elif file == RUNTIME and isinstance(node, ast.Constant) and isinstance(node.value, str) and "\n    " in node.value:
            for i, label, _, change, text in assembler_faults(node.value):
                found.append((node.lineno + i, 0, label or function, change, lambda text=text: setattr(node, "value", text), node))
        for child in ast.iter_child_nodes(node):
            visit(child, function)

    visit(tree, "")
    result, seen = [], collections.Counter()
    for line, _, function, change, apply, node in sorted(found, key=lambda entry: entry[:4]):
        fault = Fault(file, line, function or "<module>", lines[line - 1].strip(), change)
        seen[fault.key] += 1
        result.append((Fault(fault.file, fault.line, fault.function, fault.source, fault.change, seen[fault.key]), apply, node))
    return result


# Hashes of the functions: a fault that was noticed once needs no second run while its function stays the same.
def function_codes(directory: Path, file: str) -> dict[str, str]:
    """Name as in Fault.function → hash.  Comments and lines do not count; a function inside of another one has the hash of the outer one."""
    result: dict[str, str] = {}

    def visit(node: ast.AST, name: str, code: str) -> None:
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            name = f"{name}.{node.name}" if name else node.name
            if isinstance(node, ast.FunctionDef):
                code = code or hashlib.sha256(ast.unparse(node).encode()).hexdigest()[:16]
                result[name] = code
        for child in ast.iter_child_nodes(node):
            visit(child, name, code)

    visit(ast.parse((directory / file).read_text(encoding="utf-8-sig")), "", "")
    return result


# Faults of all files, or of some of them.
def collect(directory: Path, files: list[str] | None = None) -> list[tuple[Fault, int]]:
    """With the position in possible_faults(), which repeats the same order."""
    result = []
    for path in sorted(directory.glob("*.py")):
        if path.name not in SKIPPED and (not files or path.stem in files or path.name in files):
            source = path.read_text(encoding="utf-8-sig")
            result += [(fault, i) for i, (fault, *_) in enumerate(possible_faults(ast.parse(source), source, path.name))]
    return result


# Faults that are known to change nothing that matters: key → reason.
def known_harmless() -> dict[str, str]:
    """Two lines for each: the key, and the indented reason."""
    result: dict[str, str] = {}
    key = ""
    for line in HARMLESS.read_text(encoding="utf-8").splitlines() if HARMLESS.is_file() else ():
        if line.startswith("    "):
            result[key] = f"{result.get(key, '')} {line.strip()}".strip()
        elif line and line[0] != ";":
            key = line
    return result


# Programs that run the line of a fault, the fast ones first.
def users_of_line(fault: Fault, tests: dict[str, Test], reference: dict, starts: list[int], routines: set[str]) -> list[Item]:
    """(test, variant).  A line that runs when the compiler is loaded concerns all of them; one of the text of runtime routines only
    the programs that contain one of these routines."""
    lines = reference["lines"].get(fault.file, {})
    begin = starts[bisect.bisect_right(starts, fault.line) - 1] if starts and starts[0] <= fault.line else fault.line
    users = lines.get(fault.line, 0) or lines.get(begin, 0)
    items = [item for index, item in enumerate(reference["items"]) if item[0] in tests and (users & LOADING or users & LOADING << 1 + index)]
    if routines:
        labels = [f"\n__{name}:\n" for name in routines]
        items = [(name, variant) for name, variant in items if any(label in (reference["tests"][name][variant]["code"] or "") for label in labels)]
    return sorted(items, key=lambda item: (reference["tests"][item[0]][item[1]]["seconds"], item))


# The runtime routines that a fault of runtime.py changes.
def changed_routines(directory: Path, position: int) -> set[str]:
    """Several routines can contain the same text."""
    source = (directory / RUNTIME).read_text(encoding="utf-8")
    texts: list[dict[str, str]] = []
    for planted in (False, True):
        tree, names = ast.parse(source), {"__name__": "runtime"}
        if planted:
            possible_faults(tree, source, RUNTIME)[position][1]()
        exec(compile(ast.fix_missing_locations(tree), RUNTIME, "exec"), names)
        texts.append(names["ROUTINES"])                 # type: ignore[arg-type]
    return {name for name, text in texts[0].items() if texts[1].get(name) != text}


# ---------------------------------------------------------------------------
# One fault, in a process of its own
# ---------------------------------------------------------------------------

# Load the compiler with a changed module.
def load_with_fault(directory: Path, file: str, position: int):
    """position -1: without a change (the check of this tool)."""
    for name, module in list(sys.modules.items()):              # a compiler that was loaded for something else
        if getattr(module, "__file__", None) and Path(str(module.__file__)).parent == directory:
            del sys.modules[name]
    sys.path.insert(0, str(directory))
    path = directory / file
    source = path.read_text(encoding="utf-8-sig")
    tree = ast.parse(source)
    if position >= 0:
        possible_faults(tree, source, file)[position][1]()
        ast.fix_missing_locations(tree)
    if file != "compiler.py":
        module = types.ModuleType(path.stem)
        module.__file__ = str(path)
        sys.modules[path.stem] = module
        exec(compile(tree, str(path), "exec"), module.__dict__)
        return run_cases.load_compiler(directory)
    module = types.ModuleType("zap_compiler_main")
    module.__file__ = str(path)
    exec(compile(tree, str(path), "exec"), module.__dict__)
    return module


# Compile one variant in a process of its own.
def compile_job(test: Test, variant: str, compiler, folder: Path) -> tuple[list[str], str | None]:
    """Problems and the code without comments."""
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (MEMORY, MEMORY))
    except (ImportError, ValueError, OSError):
        pass
    problems, code_file = suites.compile_test(test, variant, compiler, folder)
    return problems, suites.bare_code(code_file) if code_file else None


# Try one fault with some of its programs.
def try_fault(fault: Fault, position: int, items: list[Item], tests: dict[str, Test], reference: dict, directory: Path, folder: Path, headers: Path, recorded: dict, done: Path) -> dict:
    """Stops at the first program that notices it.  The file `done` tells the other processes of the same fault that they can stop, too."""
    result: dict[str, Any] = {"state": "nothing changed", "noticed": "", "by": "", "programs": 0, "changed": 0}
    if done.exists():
        return result
    try:
        compiler = load_with_fault(directory, fault.file, position)
        simulator = run_cases.load_simulator()
    except BaseException as error:              # the fault is in code that runs while loading
        done.touch()
        return result | {"state": "noticed", "noticed": f"loading: {type(error).__name__}"}
    folder.mkdir(parents=True, exist_ok=True)
    try:
        for name, variant in items:
            if done.exists():
                break
            test, expected = tests[name], reference["tests"][name][variant]
            result["programs"] += 1
            limit = max(10, 6 * expected["seconds"])
            (_, answer, problem), = run_cases.run_jobs(compile_job, [(test, variant, compiler, folder)], 1, limit)
            problems, code = answer or ([problem], None)
            if not problems and code is not None and code != expected["code"]:
                result["changed"] += 1
                run = suites.execute_test(test, variant, folder / f"{variant}.s", simulator, headers)
                worse = metrics.worse(recorded.get(name, {}).get(variant), (run.size, run.cycles))
                problems = run.problems or ([worse] if worse else [])
            if problems:
                done.touch()
                lines = problems[0].splitlines()        # (of a traceback the last line says what happened)
                return result | {"state": "noticed", "noticed": (f"Python exception: {lines[-1].strip()}" if "Traceback" in lines[0] else lines[0])[:200],
                                 "by": f"{name} [{variant}]"}
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    return result | {"state": "code changed" if result["changed"] else "nothing changed"}


# Try many faults, several at the same time.
def run(chosen: list[tuple[Fault, int]], tests: list[Test], reference: dict, directory: Path, folder: Path, headers: Path, recorded: dict, jobs: int, report: Callable[[int, int], None], before: dict[str, str]) -> list[dict]:
    """The result of every fault in the order of `chosen`.  before: key of a fault → `test [variant]` that noticed it earlier, this one is
    tried first.  The programs that judge the faults also run without a fault: when one of them fails or has other code, the tool is
    wrong and the results are worth nothing."""
    by_name = {test.name: test for test in tests}
    starts = {}
    for file in {fault.file for fault, _ in chosen}:
        tree = ast.parse((directory / file).read_text(encoding="utf-8-sig"))
        starts[file] = sorted({node.lineno for node in ast.walk(tree) if isinstance(node, ast.stmt)})
    entries = [(fault, position, users_of_line(fault, by_name, reference, starts[fault.file], changed_routines(directory, position) if fault.file == RUNTIME else set()))
               for fault, position in chosen]
    entries.append((Fault("sema.py", 0, "", "", "no change"), -1, [item for item in reference["items"] if item[0] in by_name]))
    results: list[dict[str, Any]] = [{"key": fault.key, "file": fault.file, "line": fault.line, "possible": len(items), "programs": 0, "changed": 0, "noticed": "", "by": "",
                                      "state": "nothing changed" if items else "not run"} for fault, _, items in entries]
    strength = ["not run", "nothing changed", "code changed", "noticed", "tool error"]
    folder.mkdir(parents=True, exist_ok=True)

    def try_parts(parts: list[tuple[int, int, list[Item]]]) -> None:
        """(number of the part, entry, programs): the first parts notice most of the faults."""
        parts.sort(key=lambda part: part[:2])
        work = [(*entries[i][:2], items, by_name, reference, directory, folder / f"fault{i}-{k}", headers, recorded, folder / f"done{i}") for k, i, items in parts]
        for count, (index, answer, problem) in enumerate(run_cases.run_jobs(try_fault, work, jobs, 3600), 1):
            entry = results[parts[index][1]]
            answer = answer or {"state": "tool error", "noticed": problem, "by": "", "programs": 0, "changed": 0}
            entry["programs"] += answer["programs"]
            entry["changed"] += answer["changed"]
            if strength.index(answer["state"]) > strength.index(entry["state"]):
                entry |= {key: answer[key] for key in ("state", "noticed", "by")}
            report(count, len(work))

    try_parts([(0, i, some) for i, (fault, _, items) in enumerate(entries) if fault.key in before and (some := [item for item in items if "{} [{}]".format(*item) == before[fault.key]])])
    try_parts([(0, i, items[:FIRST]) for i, (_, _, items) in enumerate(entries) if items and results[i]["state"] not in ("noticed", "tool error")])
    left = {i: items[FIRST:] for i, (_, _, items) in enumerate(entries) if len(items) > FIRST and results[i]["state"] not in ("noticed", "tool error")}
    for file in sorted({entries[i][0].file for i in left} & probes.FILES):
        some = [i for i in left if entries[i][0].file == file and entries[i][1] >= 0]
        if len(some) < PROBED:
            continue
        programs = sorted({item for i in some for item in left[i]})
        arguments = (file, [entries[i][1] for i in some], programs, by_name, reference, directory, folder / "probes", jobs,
                     functools.partial(possible_faults, file=file))
        (_, concerned, problem), = run_cases.run_jobs(probes.concerned_programs, [arguments], 1, 3600)      # (a process of its own)
        if concerned is None:
            raise RuntimeError(problem)
        for i in some:
            left[i] = [item for item in left[i] if item in concerned[entries[i][1]]]
    judges = {item for i, items in left.items() if i < len(chosen) for item in items}
    left[len(chosen)] = [item for item in left.get(len(chosen), []) if item in judges]          # (without a fault: the programs that judge one)
    try_parts([(1 + k // PART, i, items[k:k + PART]) for i, items in left.items() for k in range(0, len(items), PART)])
    if results[-1]["state"] != "nothing changed":
        raise RuntimeError(f"a test fails without a fault: {results[-1]}")
    return results[:-1]


# A sample that is the same for the same seed.
def sample(faults: list[tuple[Fault, int]], count: int, seed: int) -> list[tuple[Fault, int]]:
    """All of them when there are not more.  The choice depends on the faults themselves and not on their number, so a change of the
    compiler replaces only the faults in the changed lines and the results stay comparable."""
    order = sorted(faults, key=lambda entry: hashlib.sha256(f"{seed} {entry[0].key}".encode()).digest())
    return order[:count] if count > 0 else faults


# Cores that one run may use.
def default_jobs() -> int:
    """One stays free for the rest of the computer."""
    return max(1, (os.cpu_count() or 2) - 1)
