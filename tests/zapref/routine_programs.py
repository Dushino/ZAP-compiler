# The author of this software stands in solidarity with 🇺🇦 Ukraine.
# We believe in a world where international borders are respected and human rights are upheld.
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.
"""Random programs with small random routines that call each other (profile "routines"): few variables, so that many values, results, calls and
parameters are used by nobody (unused_values.py, PROG-11 to PROG-15).  The routines have parameters of every width, also structs and default
values, local and static variables, pointers to variables; some call themselves.  In the other programs the routines are always the same."""
import random

from . import Rejected, Undefined, run

GLOBALS = """struct Point
    byte x
    word y
end
byte g0 = 1, g1 = 200
byte g2 = 3 #KEEP
word h0 = 300, h1 = 5, h2 = 40000
long q0 = 70000
byte a[4] = {1, 2, 3, 4}
word ^p = @h1
Point s = {5, 600}
volatile byte vb = 9
"""
STEPS = 3_000                                                   # statements of the interpreter: a longer program is another one
TYPES = {"byte": 1, "word": 2, "long": 4}
READ = [("g0", 1), ("g1", 1), ("g2", 1), ("h0", 2), ("h1", 2), ("h2", 2), ("q0", 4), ("(p^)", 2), ("a[1]", 1), ("s.x", 1), ("s.y", 2), ("vb", 1)]
# (in brackets: `y = p^ x = 1` would be p ^ x)
CHANGED = ["g0", "g1", "g2", "h0", "h1", "h2", "q0"]


class _Maker:
    """One program for every seed."""

    def __init__(self, seed: int) -> None:
        """The same seed gives the same program."""
        self.random = random.Random(seed)
        self.done: list[tuple[str, list[str], int, str]] = []   # routines that can be called: name, types of the parameters, number without a default value, type of the result
        self.values: list[tuple[str, int]] = []                 # what an expression can read here, with the width
        self.targets: list[str] = []                            # what an assignment can change here
        self.shared = self.random.sample(CHANGED, 3)            # the global variables that most assignments change
        self.read = [("a[1]", 1), *self.random.sample(READ, self.random.randint(1, 6))]         # those that the routines read
        self.setters: dict[str, str] = {}                       # routines that do nothing else than change this global variable
        self.outward = True                                     # assignments change global variables, not only those of the routine
        self.calls = 0                                          # that the routine can still contain

    # One of some texts.
    def pick(self, *texts: str) -> str:
        """Equal chances."""
        return self.random.choice(texts)

    # True with a probability.
    def chance(self, probability: float) -> bool:
        """0 … 1"""
        return self.random.random() < probability

    # An expression that is no constant.
    def value(self, depth: int = 2, width: int = 4) -> str:
        """width: of the place, in bytes.  Its first operand is a variable or a call, so that no part of it is a constant that does not fit."""
        k = self.random.random()
        if self.calls and k < 0.2 and (functions := [f for f in self.done if TYPES.get(f[3], 9) <= width]):
            return self.call(self.random.choice(functions), depth - 1)
        if depth <= 0 or k < 0.55:
            return self.pick(*(name for name, size in self.values if size <= width))
        if k < 0.62 or width == 1:
            return f"{self.pick('low', 'high')}({self.value(depth - 1)})"
        right = self.value(depth - 1, width) if self.chance(0.6) else str(self.random.choice((0, 1, 2, 3, 7, 100, 255)))
        return f"({self.value(depth - 1, width)} {self.pick('+', '+', '-', '&', '|', '^', '*')} {right})"

    # A call.
    def call(self, routine: tuple[str, list[str], int, str], depth: int = 1) -> str:
        """Without some of the arguments that have a default value."""
        name, types, required, _result = routine
        self.calls -= 1
        count = self.random.randint(required, len(types))
        return f"{name}({', '.join(self.argument(t, depth) for t in types[:count])})"

    # An argument.
    def argument(self, kind: str, depth: int) -> str:
        """Also a constant."""
        if kind == "Point":
            return self.pick("s", "s", f"{{{self.pick('g0', '7')}, {self.pick('h0', '9')}}}")
        return str(self.random.randint(0, 255)) if self.chance(0.25) else self.value(depth, TYPES[kind])

    # A condition.
    def condition(self) -> str:
        """In brackets."""
        return f"({self.value(1)} {self.pick('==', '!=', '<', '>', '&')} {self.random.choice((0, 1, 2, 5, 100, 300)) if self.chance(0.6) else self.value(1)})"

    # A statement in one line.
    def statement(self, nesting: int, result: str, loop: bool = False) -> str:
        """result: type of the result of the routine; loop: a BREAK is allowed."""
        k = self.random.random()
        if self.calls and self.done and k < 0.17:
            routine = self.random.choice(self.done)
            call, shared = self.call(routine), self.setters.get(routine[0]) or self.pick(*(self.shared if self.outward else self.targets))
            return self.pick(call, f"{shared} = {self.random.randint(0, 255)} {call} {self.pick(f'{shared} = {self.value()}', f'{self.pick(*self.targets)} = {shared}')}")
        if k < 0.6 or nesting > 1:
            outside = [*self.shared, *self.shared, *self.shared, self.pick("a[g0 & 3]", "p^", "s.x", "s.y")] if self.outward else []
            target = self.pick(*self.targets, *outside)
            if self.chance(0.15):
                return f"{target} {self.pick('+', '-', '^', '|')}= {self.value(1)}"
            return f"{target} = {self.random.randint(0, 255) if self.chance(0.4) else self.value()}"
        body = lambda inside=loop: " ".join(self.statement(nesting + 1, result, inside) for _ in range(self.random.randint(1, 2)))
        if k < 0.75:
            return f"if {self.condition()} {body()}{f' else {body()}' if self.chance(0.4) else ''} end"
        if k < 0.8:
            return f"if {self.condition()} return{f' {self.value(1)}' if result in TYPES else ' s' if result else ''} end"
        if k < 0.87 and not nesting:
            return f"for i = {self.pick('0 to 3', '4 to 1 step -1', '0 to g0 & 3')} {body(True)} end"
        if k < 0.91 and loop:
            return f"if {self.condition()} break end"
        if k < 0.97:
            return (f"switch {self.value(1)} case {self.random.randint(0, 2)} {body()}{self.pick(' break', '')} case {self.random.randint(3, 9)} {body()}"
                    f"{f' break default {body()}' if self.chance(0.6) else ''} end")
        return f"n = 3 while n != 0 n -= 1 {body(True)} end" if not nesting else "vb = vb"

    # A routine.
    def routine(self, name: str) -> list[str]:
        """Its lines; the first one is the head, the last one END."""
        types = [self.random.choice(("byte", "byte", "word", "word", "long", "Point")) for _ in range(self.random.choice((0, 1, 1, 2, 2, 3)))]
        result = self.random.choice(("", "", "byte", "word", "long", "Point"))
        itself = self.chance(0.12)                      # it calls itself, with a counter that only its first line reads
        if itself:
            types[:0] = ["byte"]
        self.outward = self.chance(0.6)
        parameters, required, self.values, self.targets = [], len(types), [*self.read], CHANGED * self.outward
        for k, kind in enumerate(types):
            default = ""
            if kind != "Point" and k == len(types) - 1 and self.chance(0.3) and not (itself and k == 0):
                required, default = k, f" = {self.pick('3', 'g1', *(['h0 + 1'] if kind != 'byte' else []))}"
            parameters.append(f"{kind} p{k}{default}")
            self.values += [(f"p{k}.x", 1), (f"p{k}.y", 2)] if kind == "Point" else [(f"p{k}", TYPES[kind])] * 2
            self.targets += [f"p{k}.y"] if kind == "Point" else [f"p{k}"]
        if itself:
            self.targets.remove("p0")
        keep = lambda chance: " #KEEP" if self.chance(chance) else ""
        lines = [f"{f'func {result}' if result else 'proc'} {name}({', '.join(parameters)}){keep(0.05)}", "    byte i, n"]
        for local, kind in (("x", "byte"), ("y", "word"), ("z", "long")):
            if self.chance(0.6) or not self.targets:
                self.calls = 1
                lines.append(f"    {kind} {local} = {self.value(1)}{keep(0.05)}")
                self.values += [(local, TYPES[kind])] * 2
                self.targets += [local] * 2
        functions = [f for f in self.done if f[3] in TYPES]
        if self.chance(0.35):
            self.calls, here, self.values = 1, self.values, [*self.read]         # evaluated before main(): without parameters and locals
            start = self.call(self.random.choice(functions)) if functions and self.chance(0.5) else self.pick('7', 'g0', 'h1 + 2', 'vb')
            lines.append(f"    static word t = {start}{keep(0.05)}")
            self.values = [*here, ("t", 2), ("t", 2)]
            self.targets += ["t"] * 2
        if (words := [name for name in ("y", *(f"p{k}" for k, t in enumerate(types) if t == "word")) if (name, 2) in self.values]) and self.chance(0.25):
            lines.append(f"    word ^r = @{self.pick(*words)}")
            self.values.append(("(r^)", 2))
            self.targets.append("r^")
        if itself:
            lines.append(f"    if p0 == 0 return{f' {self.value(1)}' if result in TYPES else ' s' if result else ''} end")
        self.calls, first = 3, len(lines)
        if not self.outward and not itself and self.chance(0.3):
            self.setters[name] = self.pick(*self.shared)
            lines.append(f"    {self.setters[name]} = {self.value()}")
        else:
            lines += [f"    {self.statement(0, result)}" for _ in range(self.random.randint(0, 5))]
        if itself:
            call = f"{name}({', '.join(['p0 - 1 & 3', *(self.argument(t, 1) for t in types[1:])])})"
            lines.insert(self.random.randint(first, len(lines)), f"    {f'{self.pick(*self.targets)} = ' if result in TYPES and self.chance(0.5) else ''}{call}")
        if result:
            lines.append(f"    return {self.pick('s', '{g0, h0}') if result == 'Point' else self.value()}")
        self.done.append((name, types, required, result))
        return [*lines, "end"]


# A program with random routines.
def routines_program(seed: int) -> str:
    """Statements whose effect is not defined (two calls that change the same variable) are left out; the same seed gives the same program."""
    maker = _Maker(seed)
    routines = [maker.routine(f"r{k}") for k in range(maker.random.randint(2, 6))]
    maker.values, maker.targets = [*maker.read], [*CHANGED, "x", "y"]
    maker.calls, maker.outward = 1, True
    late = f"word late = {maker.value(1)}"              # evaluated before main()
    main = [late, "proc main()", "    byte x = 1, i, n", "    word y = 2"]
    maker.values += [("x", 1), ("y", 2), ("late", 2)]
    for _ in range(maker.random.randint(3, 8)):
        maker.calls = 3
        main.append(f"    {maker.statement(0, '')}")
    lines = [*GLOBALS.splitlines(), *(line for lines in [*routines, [*main, "end"]] for line in lines)]
    while True:
        text = "\n".join(lines) + "\n"
        try:
            run(text, steps=STEPS)
            return text
        except (Rejected, Undefined) as problem:
            assert problem.place is not None, problem
            number = problem.place.line - 1
            line = lines[number]
            if line.startswith("    return "):
                assert line != "    return 0", problem
                lines[number] = "    return 0" if not line.endswith(("s", "}")) else "    return s"
            elif " = " in line and line.split()[0] in (*TYPES, "static"):
                start, value = line.split(" = ", 1)
                assert value != "0", f"{problem}\n{text}"
                lines[number] = f"{start} = 0"
            else:
                assert line.startswith("    "), f"{problem}\n{text}"
                lines[number:number + 1] = []
