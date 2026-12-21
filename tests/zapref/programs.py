# The author of this software stands in solidarity with 🇺🇦 Ukraine.
# We believe in a world where international borders are respected and human rights are upheld.
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.
"""Random programs from the parts of the language that the interpreter knows (step 6: expressions and assignments)."""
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
word far[200]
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
BYTES = ["b1", "b2", "b3", "b4", "p1.x", "p2.x", "one.kind", "one.at.x", "mix.b[1]", "ba[0]", "grid[1][2]"]
WORDS = ["w1", "w2", "w3", "w4", "p1.y", "p2.y", "one.at.y", "mix.w[1]", "wa[3]", "counter"]
LONGS = ["l1", "l2", "l3", "l4", "one.total", "mix.l", "la[1]"]
LITERALS = ["0", "1", "2", "3", "5", "7", "8", "16", "100", "127", "128", "200", "255", "256", "257", "300", "1000", "32767", "32768", "65535", "65536",
            "100000", "-5", "-200", "(0 - 300)", "$80000000", "$FFFFFFFF", "'A'", "'\\n'", "%1011", "0b100000001", "0x1FF", "KB", "KN", "KW", "KZ", "KL", "Mode.SLOW", "Mode.FAST",
            "Place.NEAR", "Place.FAR", "sizeof(Item)", "sizeof(p1)"]
ARITHMETIC = ["+", "-", "*", "/", "%", "&", "|", "^", "<<", ">>"]
COMPARISONS = ["==", "!=", "<", ">", "<=", ">="]


class Generator:
    """One program for every seed."""

    def __init__(self, seed: int) -> None:
        """The same seed gives the same program."""
        self.random = random.Random(seed)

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
    def statement(self) -> str:
        """In one line."""
        depth, k = self.random.choice((1, 2, 2, 3, 3, 4)), self.random.randrange(20)
        if k < 10:
            return f"{self.place(2)} = {self.number(depth)}"
        if k < 14:
            op = self.random.choice(ARITHMETIC)
            right = f"({self.number(depth)} | 1)" if op in "/%" else f"{self.number(depth - 1)} & 31" if op in ("<<", ">>") and self.chance(0.7) else self.number(depth)
            return f"{self.place(2)} {op}= {right}"
        if k < 16:
            return f"{self.pick('p1', 'p2', f'list[{self.index(4, 1)}]', 'pp^', 'one.at', 'items[0].at')} = {self.point(depth)}"
        if k == 16:
            return self.pick(f"pb = {self.address(depth)}", "pb += 1", "pb -= 1", "pw = @wa[2]", "pw = one.link", f"pp = @list[{self.index(4, 1)}]", "pp = pp + 1", "pbs[0] = pb",
                             "one.link = @wa[3]", "one = items[1]", "items[0] = one", "ba = table", "mix = {.w = {w1, w2}}", f"mix = {{{self.number(depth)}}}")
        if k == 17:
            return self.pick(f"set({self.point(2)}, low({self.number(2)}))", f"count({self.pick(*BYTES)})", f"fb({self.number(2)})", f"fw({self.number(2)})")
        if k == 18:
            return f"{self.pick(*BYTES)} = {self.condition(depth)}"
        return f"poke(@ba[{self.index(5, 2)}], low({self.number(depth)}))"

    # A program whose statements are all defined, and statements that break a rule.
    def program(self, count: int) -> tuple[str, list[tuple[str, str]]]:
        """(source, [(source with one wrong statement, the rule)])"""
        statements = [self.statement() for _ in range(count)]
        wrong: list[tuple[str, str]] = []
        while True:
            text = assemble(statements)
            try:
                run(text)
                return text, wrong
            except (Rejected, Undefined) as problem:
                assert problem.place is not None, problem
                number = problem.place.line - text[:text.index("proc main()")].count("\n") - 2
                if not 0 <= number < len(statements):
                    raise
                removed = statements.pop(number)
                if isinstance(problem, Rejected):
                    wrong.append((assemble([removed]), str(problem)))


# The text of a program.
def assemble(statements: list[str]) -> str:
    """The declarations are always the same."""
    return HEAD + "proc main()\n" + "".join(f"    {s}\n" for s in statements) + "end\n"
