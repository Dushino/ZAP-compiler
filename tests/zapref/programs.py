# The author of this software stands in solidarity with 🇺🇦 Ukraine.
# We believe in a world where international borders are respected and human rights are upheld.
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.
"""Random programs from the parts of the language that the interpreter knows: expressions, assignments, calls, and since step 7
if, switch, while, repeat, for, break and continue, local variables without a value.

Profiles (step 16) give some parts more weight: "loops" (loops over large arrays with byte and word counters, the hidden
pointers of codegen_loops.py; earlier loopfuzz.py), "switch" (large switch statements: jump tables, ranges, sparse labels,
fall-through, every selector; earlier switchcombo.py), "flow" (deeper branches and loops with calls; earlier fuzz.py)."""
import random

from . import NotYet, Rejected, Undefined, run

# Every statement of main() is one line, so that it can be left out.
HEAD = """enum Mode
    OFF
    SLOW = 5
    FAST = 200
end
enum word Place
    NEAR = 300
    FAR = -2
end
struct Point
    byte x
    word y
end
struct Item
    byte kind
    long total
    Point at
    byte name[3]
    word ^link
end
union Parts
    long l
    word w[2]
    byte b[4]
end
const byte KB = 7, KN = -5
const word KW = 1000, KZ = 0
const long KL = 70000
const byte table[4] = {3, 250, 17, 128}
const Point origin = {9, 900}
byte b1 = 100, b2 = 200, b3 = 1, b4 = 0
word w1 = 300, w2 = 60000, w3 = 5, w4 = 256
long l1 = 100000, l2 = $FFFFFFF0, l3 = 7, l4 = 65536
byte ba[5] = {10, 20, 30, 40, 250}
word wa[4] = {1000, 2, 65535, 256}
long la[3] = {1, 70000, $80000001}
byte grid[3][4] = {{1, 2, 3, 4}, {5, 6, 7, 8}, {9, 10, 11, 12}}
word far[200] = {{FAR}}
byte big[600] = {{BIG}}
Point p1 = {1, 500}, p2 = {250, 40000}
Point list[4] = {{1, 2}, {3, 400}, {5, 60000}, {255, 8}}
Item one = {4, 90000, {6, 700}, {1, 2, 3}, @wa[1]}
Item items[2] = {{8, 5, {10, 11}, "ab", @wa[0]}, {12, 13, {14, 15}, {16, 17, 18}, @wa[2]}}
Parts mix = {$11223344}
byte ^pb = @ba[1]
word ^pw = @wa[1]
long ^pl = @la[0]
Point ^pp = @list[1]
byte ^pbs[2] = {@ba[0], @ba[2]}
word counter = 0
byte c0, c1, c2
word v0, v1
long q0
byte ^r0
func byte fb(byte x, word y = 3)
    byte local = x + y
    return local * 2
end
func word fw(word x)
    static word calls = 0
    calls += 1
    return x + calls
end
func long fl(long x, byte y)
    return x * y + 1
end
func word count(byte x)
    counter += x
    return counter
end
func Point make(byte x, word y)
    return {x + 1, y - 1}
end
func byte ^spot(byte k)
    return @ba[k & 3]
end
proc set(Point p, byte k)
    p.x += k
    list[k & 3] = p
end
"""
HEAD = HEAD.replace("{FAR}", ", ".join(str(k * 331 % 65536) for k in range(200))).replace("{BIG}", ", ".join(str(k * 37 % 256) for k in range(600)))
BYTES = ["b1", "b2", "b3", "b4", "p1.x", "p2.x", "one.kind", "one.at.x", "mix.b[1]", "ba[0]", "grid[1][2]"]
WORDS = ["w1", "w2", "w3", "w4", "p1.y", "p2.y", "one.at.y", "mix.w[1]", "wa[3]", "counter"]
LONGS = ["l1", "l2", "l3", "l4", "one.total", "mix.l", "la[1]"]
LITERALS = ["0", "1", "2", "3", "5", "7", "8", "16", "100", "127", "128", "200", "255", "256", "257", "300", "1000", "32767", "32768", "65535", "65536",
            "100000", "-5", "-200", "(0 - 300)", "$80000000", "$FFFFFFFF", "'A'", "'\\n'", "%1011", "0b100000001", "0x1FF", "KB", "KN", "KW", "KZ", "KL", "Mode.SLOW", "Mode.FAST",
            "Place.NEAR", "Place.FAR", "sizeof(Item)", "sizeof(p1)"]
ARITHMETIC = ["+", "-", "*", "/", "%", "&", "|", "^", "<<", ">>"]
LOCALS = ["byte lb", "word lw", "long ll"]          # without a value: a statement that reads them first breaks DECL-11
STEPS = 6_000                                       # statements of the interpreter: a longer program does not end (and needs too many cycles)
COMPARISONS = ["==", "!=", "<", ">", "<=", ">="]
PROFILES = {"all": 40, "loops": 12, "switch": 20, "flow": 30}     # profile → statements of main()


class Generator:
    """One program for every seed."""

    def __init__(self, seed: int, profile: str = "all") -> None:
        """The same seed gives the same program; profile: see PROFILES."""
        self.random = random.Random(seed)
        self.profile = profile

    # One of some texts.
    def pick(self, *texts: str) -> str:
        """Equal chances."""
        return self.random.choice(texts)

    # True with a probability.
    def chance(self, probability: float) -> bool:
        """0 … 1"""
        return self.random.random() < probability

    # An index that stays below a limit, mostly.
    def index(self, limit: int, depth: int) -> str:
        """Bytes, words and constants."""
        if depth <= 0 or self.chance(0.5):
            return str(self.random.randrange(limit))
        mask = {2: 1, 3: 1, 4: 3, 5: 3}.get(limit, 127)
        return f"({self.number(depth - 1)} & {mask})" if self.chance(0.7) else self.pick("b3", "b4", "KZ", f"b3 + {self.random.randrange(limit)} - 1")

    # An expression that can stand at the end of a statement: one that ends with ^ would be an exclusive or with the next one (LEX-14).
    def closed(self, text: str) -> str:
        """In parentheses when it ends with a dereference."""
        return f"({text})" if text.rstrip().endswith("^") else text

    # A place in memory with a number: variable, element, field, data behind a pointer.
    def place(self, depth: int) -> str:
        """It can be on the left side of an assignment."""
        k = self.random.randrange(16)
        if k < 5 or depth <= 0:
            return self.pick(*self.random.choice((BYTES, WORDS, LONGS)))
        i = lambda limit: self.index(limit, depth - 1)
        return [lambda: f"ba[{i(5)}]", lambda: f"wa[{i(4)}]", lambda: f"la[{i(3)}]", lambda: f"grid[{i(3)}][{i(4)}]", lambda: f"far[{i(200)}]",
                lambda: f"list[{i(4)}].{self.pick('x', 'y')}", lambda: f"items[{i(2)}].{self.pick('kind', 'total', 'at.x', 'at.y', f'name[{i(3)}]', 'link^')}",
                lambda: self.pick("pb^", "pw^", "pl^", "pp^.x", "pp^.y", f"pbs[{i(2)}]^", "one.link^", f"pbs[{i(2)}][{i(2)}]"),
                lambda: self.pick(f"pb[{i(3)}]", f"pw[{i(2)}]", f"pl[{i(3)}]", f"pp[{i(2)}].y", f"(pb + {i(3)})^", f"(pw - {i(2)})^", f"(pp + {i(2)})^.x"),
                lambda: self.pick(f"spot({self.number(depth - 1)})^", f"spot({i(4)})[{i(2)}]"),
                lambda: f"mix.{self.pick('l', f'w[{i(2)}]', f'b[{i(4)}]')}"][k - 5]()

    # A number.
    def number(self, depth: int) -> str:
        """Any expression with the type byte, word or long; some of them break a rule."""
        k = self.random.randrange(24)
        if depth <= 0 or k < 3:
            return self.pick(*LITERALS) if self.chance(0.35) else self.place(0)
        if k < 6:
            return self.place(depth)
        sub = lambda: self.number(depth - 1)
        if k < 16:
            op = self.random.choice(ARITHMETIC)
            right = f"({sub()} | 1)" if op in "/%" and self.chance(0.8) else self.pick("1", "3", "7", "8", "b3", "w3", f"({sub()} & 15)") if op in ("<<", ">>") and self.chance(0.7) else sub()
            text = f"{sub()} {op} {right}"
            return f"({text})" if self.chance(0.7) else text
        if k == 16:
            return f"{self.pick('-', '~', '!', '!!', '-~')}{self.pick('(' + sub() + ')', self.place(depth - 1))}"
        if k == 17:
            return f"({sub()} {self.random.choice(COMPARISONS)} {sub()})"
        if k == 18:
            return f"({self.condition(depth)})"
        if k == 19:
            return f"{self.pick('low', 'high', 'low', 'high', 'loww', 'highw')}({sub()})"
        if k == 20:
            return self.pick(f"fb(low({sub()}))", f"fb({self.pick(*BYTES)}, {sub()})", f"fw({sub()})", f"fl({sub()}, low({sub()}))", f"count(low({sub()}))", "count(1)")
        if k == 21:
            return f"make(low({sub()}), {sub()}).{self.pick('x', 'y')}"
        if k == 22:
            return self.pick("pb - @ba", "pw - @wa[0]", "pp - @list", f"table[{self.index(4, depth - 1)}]", f"peek(@ba[{self.index(5, depth - 1)}])", "origin.y", "origin.x")
        return f"({self.address(depth - 1)} {self.pick('==', '!=')} {self.address(depth - 1)})"

    # A value that is mostly used as a truth value.
    def condition(self, depth: int) -> str:
        """&& || ! with numbers and pointers."""
        one = lambda: self.pick(self.number(depth - 1), self.number(depth - 1), "pb", "!pw", f"{self.place(depth - 1)} {self.random.choice(COMPARISONS)} {self.number(depth - 1)}")
        return f"{one()} {self.pick('&&', '||')} {one()}"

    # A pointer to byte.
    def address(self, depth: int) -> str:
        """Inside of the array ba."""
        return self.pick("pb", "pb + 1", "pb - 1", f"@ba[{self.index(5, depth)}]", "@ba", "pbs[1]", f"spot({self.index(4, depth)})", "@ba + 2", "1 + pb")

    # A value of type Point.
    def point(self, depth: int) -> str:
        """Also lists."""
        sub = lambda: self.number(depth - 1)
        return self.pick("p1", "p2", "origin", f"list[{self.index(4, depth - 1)}]", "one.at", "pp^", f"make(low({sub()}), {sub()})", f"{{{sub()}, {sub()}}}",
                         f"{{p1.x, {sub()}}}", "{low(p1.y), p1.x}", "items[1].at")

    # One statement.
    def statement(self, nesting: int = 0, loop: bool = False) -> str:
        """In one line, also with a body (LEX-13).  nesting: of the loops and branches around it; loop: inside of a loop."""
        if self.profile == "loops" and nesting < 2 and self.chance(0.6 if nesting == 0 else 0.25):
            return self.array_loop(nesting)
        if self.profile == "switch" and nesting < 2 and self.chance(0.5 if nesting == 0 else 0.2):
            return self.big_switch(nesting, loop)
        deep = 3 if self.profile == "flow" else 2
        if nesting < deep and self.chance((0.45 if self.profile == "flow" else 0.2) if nesting else (0.6 if self.profile == "flow" else 0.3)):
            return self.control(nesting, loop)
        if loop and self.chance(0.15):
            return f"if ({self.condition(2)}) {self.pick('break', 'continue')} end"
        if self.chance(0.08):
            return self.local_statement()
        depth, k = self.random.choice((1, 2, 2, 3, 3, 4)), self.random.randrange(20)
        if k < 10:
            return f"{self.place(2)} = {self.closed(self.number(depth))}"
        if k < 14:
            op = self.random.choice(ARITHMETIC)
            right = f"({self.number(depth)} | 1)" if op in "/%" else f"{self.number(depth - 1)} & 31" if op in ("<<", ">>") and self.chance(0.7) else self.number(depth)
            return f"{self.place(2)} {op}= {self.closed(right)}"
        if k < 16:
            return f"{self.pick('p1', 'p2', f'list[{self.index(4, 1)}]', 'pp^', 'one.at', 'items[0].at')} = {self.closed(self.point(depth))}"
        if k == 16:
            return self.pick(f"pb = {self.address(depth)}", "pb += 1", "pb -= 1", "pw = @wa[2]", "pw = one.link", f"pp = @list[{self.index(4, 1)}]", "pp = pp + 1", "pbs[0] = pb",
                             "one.link = @wa[3]", "one = items[1]", "items[0] = one", "ba = table", "mix = {.w = {w1, w2}}", f"mix = {{{self.number(depth)}}}")
        if k == 17:
            return self.pick(f"set({self.point(2)}, low({self.number(2)}))", f"count({self.pick(*BYTES)})", f"fb({self.number(2)})", f"fw({self.number(2)})")
        if k == 18:
            return f"{self.pick(*BYTES)} = {self.condition(depth)}"
        return f"poke(@ba[{self.index(5, 2)}], low({self.number(depth)}))"

    # A statement with the local variables, which have no value at first.
    def local_statement(self) -> str:
        """Assignments to them and reads of them; also the counters of the loops are read."""
        local = self.pick("lb", "lw", "ll")
        return self.pick(f"{local} = {self.closed(self.number(2))}", f"{local} += {self.closed(self.number(1))}",
                         f"{self.pick(*BYTES)} = {local} + {self.closed(self.number(1))}", f"{self.place(1)} = {local}", f"if ({self.condition(1)}) {local} = {self.number(1)} end", f"w1 = {self.pick('c0', 'c1', 'v0', 'q0')} + {local}")

    # A body of some statements.
    def body(self, nesting: int, loop: bool) -> str:
        """One to three statements in one line."""
        return " ".join(self.statement(nesting + 1, loop) for _ in range(self.random.randint(1, 3)))

    # if, switch or a loop with its body.
    def control(self, nesting: int, loop: bool) -> str:
        """The counter of a loop belongs to its nesting: nothing else changes it, so the loop ends."""
        cond = lambda: f"({self.condition(2) if self.chance(0.5) else self.number(2)})"
        c, v = f"c{nesting}", f"v{nesting}"
        k = self.random.randrange(9)
        if k == 0:
            return f"if {cond()} {self.body(nesting, loop)} end"
        if k == 1:
            return f"if {cond()} {self.body(nesting, loop)} else {self.body(nesting, loop)} end"
        if k == 2:
            return f"if {cond()} {self.body(nesting, loop)} elseif {cond()} {self.body(nesting, loop)} else {self.body(nesting, loop)} end"
        if k == 3:
            return f"{c} = 0 while {c} < {self.random.randint(0, 4)} {c} += 1 {self.body(nesting, True)} end"
        if k == 4:
            return f"{c} = 0 repeat {c} += 1 {self.body(nesting, True)} until {c} >= {self.random.randint(1, 4)}"
        if k == 5:
            start, bound = self.pick("0", "1", "b3", "250", f"({self.number(1)}) & 3"), self.pick("4", "5", "0", "b3 + 3", "253", f"({self.number(1)}) & 7")
            step = self.pick("", "", " step 2", " step 3", " step -1", " step -2", " step (b3 | 1)", " step KB")
            return f"for {c} = {start} to {bound}{step} {self.body(nesting, True)} end"
        if k == 6:
            loop_kind = self.random.randrange(3)
            if loop_kind == 0 and nesting == 0:
                return f"for {v} = {self.pick('300', '65534', 'w3', '0')} to {self.pick('304', '2', '65535', 'w3 + 2')}{self.pick('', ' step -1', ' step 2')} {self.body(nesting, True)} end"
            if loop_kind == 1 and nesting == 0:
                return f"for q0 = {self.pick('$FFFF', '70000', 'l3')} to {self.pick('$10002', '70003', 'l3 + 2', '0')}{self.pick('', ' step -1')} {self.body(nesting, True)} end"
            return f"for r0 = {self.pick('@ba', '@ba[1]', 'pb')} to {self.pick('@ba + 5', '@ba[3]', 'pb + 2')} r0^ += {self.number(1)} {self.body(nesting, True)} end"
        value = self.pick(self.number(2), self.pick(*BYTES), self.pick(*WORDS), f"low({self.number(2)})", f"{self.pick(*BYTES)} & 7")
        labels = self.random.sample(["0", "1", "2", "3", "5", "7", "100", "255", "256", "300", "-1", "Mode.SLOW", "KB", "1 + 1"], self.random.randint(1, 4))
        clauses = " ".join(f"case {label} {self.body(nesting, loop) if self.chance(0.8) else ''}{' break' if self.chance(0.6) else ''}" for label in labels)
        default = f" default {self.body(nesting, loop)}" if self.chance(0.5) else ""
        return f"switch {value} {clauses}{default} end"

    # A loop over a large array (profile "loops"): counters of byte and word, offsets, steps, reads and writes of elements.
    def array_loop(self, nesting: int) -> str:
        """The counter belongs to the nesting (c0 / c1 byte, v0 / v1 word): nothing else in the body changes it."""
        c, v = f"c{nesting}", f"v{nesting}"
        k = self.random.randrange(9)
        if k == 6 and nesting == 0:     # a LONG counter across 65536: its low word is the index (ARR-9)
            start = self.pick("0", "65530", "65534", "131070", "l3")
            return f"for q0 = {start} to {start} + {self.random.randint(1, 12)}{self.pick('', ' step 3')} big[loww(q0) & 511] += {self.closed(self.number(1))} end"
        if k == 7:              # arrays of structs: fields of elements
            return (f"for {c} = 0 to 4 list[{c}].x += {self.closed(self.number(1))} list[{c}].y = list[{c}].y + {c}"
                    f" {self.pick('', f'items[{c} & 1].at.y += list[{c}].x')} end")
        if k == 8:              # a pointer that walks, and peek / poke with the counter
            first, length = self.random.randint(0, 300), self.random.randint(1, 250)
            if self.chance(0.5):
                return f"for r0 = @big + {first} to @big + {first + length} r0^ += {self.closed(self.number(1))} end"
            return f"for {c} = 0 to {min(length, 255)} poke(@big + {first} + {c}, peek(@big + {first + 1} + {c}) + 1) end"
        if k == 0:              # byte counter over big[600], with offsets
            start, end = self.random.randint(0, 40), self.random.randint(0, 250)
            step = self.pick("", "", " step 2", " step 3", " step -1", " step -2")
            if "-" in step:
                start, end = max(start, end) + 5, min(start, end)
            return f"for {c} = {start} to {end}{step} {self.element_body(c, nesting)} end"
        if k == 1:              # word counter over big[600]
            start = self.random.randint(0, 300)
            end = start + self.random.randint(0, 290)
            step = self.pick("", " step 2", " step 7", " step 257", " step w3")
            return f"for {v} = {start} to {end}{step} {self.element_body(v, nesting, word=True)} end"
        if k == 2:              # byte or word counter over the words of far[200]
            counter = self.pick(c, v)
            start, end = self.random.randint(0, 100), self.random.randint(100, 199)
            return f"for {counter} = {start} to {end}{self.pick('', ' step 3', ' step 50')} far[{counter}] += {self.closed(self.number(1))} {self.pick('', f'v1 = far[{counter}]', f'w1 += far[{counter}]')} end"
        if k == 3:              # while with the counter moved in the body, also by more than one element
            add = self.random.randint(1, 3)
            return (f"{c} = {self.random.randint(0, 5)} while {c} < {self.random.randint(5, 240)} big[{c}] = big[{c}] + {self.closed(self.number(1))}"
                    f" {self.element_body(c, nesting)} {c} += {add} end")
        if k == 4:              # repeat with a word index that goes down
            start = self.random.randint(300, 599)
            return (f"{v} = {start} repeat big[{v}] ^= {self.closed(self.number(1))} {v} -= {self.random.randint(1, 260)}"
                    f" until {v} < {self.random.randint(1, 299)}")
        # two arrays in one loop, and a row of the grid
        return f"for {c} = 0 to {self.random.randint(1, 4)} grid[{c} & 1][{c}] = ba[{c}] + wa[{c} & 3] big[{c} + 400] = low(far[{c} + 3]) end"

    # The body of a loop over big: elements around the counter, other statements and break / continue.
    def element_body(self, counter: str, nesting: int, word: bool = False) -> str:
        """The offsets keep the elements inside of the array: big has 600 elements."""
        limit = 600 - 300 if word else 600 - 256
        parts = []
        for _ in range(self.random.randint(1, 3)):
            off = self.random.randint(0, 40)
            k = self.random.randrange(7)
            if k == 0:
                parts.append(f"big[{counter} + {off}] = {self.closed(self.number(1))}")
            elif k == 1:
                parts.append(f"{self.pick(*BYTES)} = big[{counter} + {off}] + big[{counter}]")
            elif k == 2:
                parts.append(f"big[{counter}] += {self.pick('1', 'b3', 'big[' + counter + ' + 1]')}")
            elif k == 3:
                parts.append(f"w1 += big[{counter} + {min(off, limit)}]")
            elif k == 4 and nesting == 0:
                parts.append(self.array_loop(nesting + 1))
            elif k == 5:
                parts.append(f"if ({self.condition(1)}) {self.pick('break', 'continue')} end")
            else:
                parts.append(self.statement(nesting + 1, True))
        return " ".join(parts)

    # A large switch statement (profile "switch"): a range of labels for a jump table, or sparse ones; every selector.
    def big_switch(self, nesting: int, loop: bool) -> str:
        """Labels are unique and fit the selector (SWITCH-2); some cases fall through into the next one, some share a body."""
        width = self.random.choice((1, 1, 2, 4))
        selector = self.pick(*{1: [f"low({self.number(2)})", self.pick(*BYTES), f"{self.pick(*BYTES)} & 15", f"ba[{self.index(5, 1)}]",
                                   f"fb({self.pick(*BYTES)})"],
                               2: [self.pick(*WORDS), f"{self.pick(*WORDS)} - 250", f"wa[{self.index(4, 1)}]", "count(1)"],
                               4: [self.pick(*LONGS), f"{self.pick(*LONGS)} + 65530"]}[width])
        top = (1 << 8 * width) - 1
        if self.chance(0.6):
            first = self.random.choice([n for n in (0, 1, 3, 200, 250, 255, 300, 65530, 65536, 100000) if n <= top])
            numbers = [first + n for n in range(self.random.randint(3, 20)) if (n == 0 or self.chance(0.85)) and first + n <= top]
        else:
            numbers = self.random.sample([n for n in (0, 1, 2, 7, 9, 100, 200, 255, 256, 257, 300, 1000, 65535, 65536, 70000) if n <= top],
                                         self.random.randint(2, 7))
        labels = [str(n) for n in numbers]
        clauses = []
        for n, label in enumerate(labels):
            shared = n + 1 < len(labels) and self.chance(0.1)          # (SWITCH-4: this label shares the body below)
            body = "" if shared else " ".join(self.case_statement(nesting, loop) for _ in range(self.random.randint(0, 2)))
            if not shared and nesting == 0 and self.chance(0.06):
                body += " " + self.big_switch(nesting + 1, loop)
            clauses.append(f"case {label} {body}{' break' if not shared and self.chance(0.7) else ''}")
        if self.chance(0.6):            # (SWITCH-6: also in the middle)
            clauses.insert(self.random.randint(0, len(clauses)), f"default {self.case_statement(nesting, loop)}{' break' if self.chance(0.5) else ''}")
        return f"switch {selector} {' '.join(clauses)} end"

    # A short statement for the body of a case: assignments and calls that are valid in most cases.
    def case_statement(self, nesting: int, loop: bool) -> str:
        """Small expressions, so that one wrong statement does not cost the whole switch."""
        k = self.random.randrange(6)
        if k < 3:
            return f"{self.place(1)} = {self.closed(self.number(1))}"
        if k == 3:
            return f"{self.place(1)} {self.pick('+', '-', '^', '|')}= {self.closed(self.number(1))}"
        if k == 4:
            return self.pick("count(1)", "w1 += 1", "c2 += 1", f"fb({self.pick(*BYTES)})")
        return self.control(nesting + 1, loop) if nesting < 1 else f"{self.pick(*BYTES)} = {self.closed(self.number(1))}"

    # A program whose statements are all defined, and statements that break a rule.
    def program(self, count: int) -> tuple[str, list[tuple[str, str]]]:
        """(source, [(source with one wrong statement, the rule)])"""
        statements = [self.statement() for _ in range(count)]
        wrong: list[tuple[str, str]] = []
        while True:
            text = assemble(statements)
            try:
                run(text, steps=STEPS)
                return text, wrong
            except (Rejected, Undefined) as problem:
                place = problem.outer if isinstance(problem, Undefined) and problem.outer else problem.place
                assert place is not None, problem
                number = place.line - text[:text.index("proc main()")].count("\n") - 2 - len(LOCALS)
                if not 0 <= number < len(statements):
                    raise
                removed = statements.pop(number)
                if isinstance(problem, Rejected):
                    wrong.append((assemble([removed]), str(problem)))


# The text of a program.
def assemble(statements: list[str]) -> str:
    """The declarations are always the same."""
    return HEAD + "proc main()\n" + "".join(f"    {s}\n" for s in [*LOCALS, *statements]) + "end\n"
