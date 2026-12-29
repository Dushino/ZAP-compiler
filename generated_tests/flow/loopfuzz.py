#!/usr/bin/env python3
"""Random loops over arrays, checked against a model: every program is generated as ZAP and as
Python at the same time.  Covers FOR / WHILE / REPEAT, BYTE, WORD and LONG counters, starts and ends
(LONG ones also above 65535, where the index is the low WORD), steps, elements of
1, 2, 4 bytes and structs, offsets in the index, pointers, PEEK / POKE, counters changed in the
body, in called routines and through pointers, break, continue and nested loops
(codegen_loops.py, write_analysis.py).  Every second program consists of directed loops: walks
through arrays whose beginning, length and step are chosen around the ends of pages.

usage: loopfuzz.py [first-seed] [count] [compiler-dir]     a failing program stays in out/
"""
import concurrent.futures as cf, json, os, random, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
ROOT = os.path.abspath(sys.argv[3]) if len(sys.argv) > 3 else REPO
OUT = os.path.join(HERE, 'out')
VARIANTS = ['', '-6502', '-O1', '-6502 -O1']
LIMIT = 4000            # statements executed by the model

# name: (element bytes, number of elements)
ARRAYS = {'ba': (1, 700), 'bb': (1, 300), 'bs': (1, 200), 'wa': (2, 700), 'wb': (2, 700), 'ws': (2, 100), 'la': (4, 400)}
STRUCTS = {'sa': 90, 'ss': 20}          # struct S_T { byte x  word y  byte z[3]  long l }: 10 bytes
QUADS = {'ta': 400, 'ts': 30}            # struct T_T { byte x  word y  byte z }: 4 bytes
QFIELDS = {'x': (0, 1), 'y': (1, 2), 'z': (3, 1)}
FIELDS = {'x': (0, 1), 'y': (1, 2), 'l': (6, 4)}
_HEAD = '''struct S_T
    byte x
    word y
    byte z[3]
    long l
end
struct T_T
    byte x
    word y
    byte z
end
T_T ta[400]
T_T ts[30]
byte ba[700]
byte bb[300]
byte bs[200]
word wa[700]
word wb[700]
word ws[100]
long la[400]
S_T sa[90]
S_T ss[20]
byte m[5][130]
byte ^pb = @ba
byte ^pg = @bb
word ^pw = @wa
S_T ^ps = @sa
word base
@GLOBALS@
byte gb, gk
@PI@ ^pi
proc add_gi()
    gi += 1
end
proc deep_gi()
    if gi
        add_gi()
    end
    add_gi()
end
proc bump_pi()
    pi^ += 1
end
proc add_gk()
    gk += 3
end
proc add_to(@PI@ ^q)
    q^ += 2
end
proc move_pg()
    if gs & 1
        pg += 1
    end
end
proc own_loop()
    word i
    for i = 0 to 300
        bb[i] += 1
    end
end
func byte peek_ba(word i)
    return ba[i]
end
'''


# Global variables and routines; long: names of those that are LONG, pi: the variable that pi points to.
def head(long=(), pi='gj'):
    kind = lambda name: 'long' if name in long else 'word'
    return _HEAD.replace('@PI@', kind(pi)).replace('@GLOBALS@', '\n'.join(f'{kind(x)} {x}' for x in ('gi', 'gj', 'gs')))


HEAD = head()


class Skip(Exception):
    """The model left an array or did not end."""


class Model:
    """Memory and helpers of the generated Python code."""

    def __init__(self):
        self.mem = {n: bytearray(w * c) for n, (w, c) in ARRAYS.items()}
        self.mem |= {n: bytearray(10 * c) for n, c in STRUCTS.items()}
        self.mem |= {n: bytearray(4 * c) for n, c in QUADS.items()}
        self.mem['m'] = bytearray(5 * 130)
        self.v = dict(gi=0, gj=0, gs=0, gb=0, gk=0, pg=0)
        self.long = set()               # WORD variables that are LONG in this program
        self.steps = 0

    def tick(self, n=1):
        self.steps += n
        if self.steps > LIMIT:
            raise Skip

    def ld(self, name, off, width):
        data = self.mem[name]
        if not 0 <= off <= len(data) - width:
            raise Skip
        return int.from_bytes(data[off:off + width], 'little')

    def st(self, name, off, width, value):
        data = self.mem[name]
        if not 0 <= off <= len(data) - width:
            raise Skip
        data[off:off + width] = (value & (1 << 8 * width) - 1).to_bytes(width, 'little')

    def add_gi(self):
        self.v['gi'] = self.v['gi'] + 1 & (0xFFFFFFFF if 'gi' in self.long else 0xFFFF)

    def deep_gi(self):
        if self.v['gi']:
            self.add_gi()
        self.add_gi()

    def add_gk(self):
        self.v['gk'] = self.v['gk'] + 3 & 0xFF

    def move_pg(self):
        if self.v['gs'] & 1:
            self.v['pg'] += 1

    def own_loop(self):
        self.tick(50)
        for i in range(300):
            self.mem['bb'][i] = self.mem['bb'][i] + 1 & 0xFF


class Gen:
    """One program; self.z: ZAP lines, self.p: Python lines of the same program."""

    def __init__(self, seed):
        self.r = random.Random(seed)
        self.is_directed = seed // 100 % 2 == 1
        self.z, self.p = [], []
        self.words = ['i', 'j', 'k', 'n', 's']
        self.bytes = ['b', 'c', 'd']
        self.taken = self.r.random() < 0.15             # the address of i is used
        self.long = set()
        if seed % 3:                                    # LONG instead of WORD
            self.long = {x for x in ('i', 'j', 'k', 'n', 's', 'gi', 'gj', 'gs') if self.r.random() < 0.6}
        self.loops = []                                 # counters of the loops around
        self.depth = 0
        self.nest = 0

    def pick(self, *items):
        return self.r.choice(items)

    def chance(self, p):
        return self.r.random() < p

    def out(self, zap, py=None):
        pad = '    ' * self.depth
        if zap is not None:
            self.z.append(pad + zap)
        if py is not None:
            self.p.append(pad + py)

    # Largest value of a variable.
    def mask(self, name):
        return 0xFF if name in ('b', 'c', 'd', 'gb', 'gk') else 0xFFFFFFFF if name in self.long else 0xFFFF

    # (ZAP, Python) of a variable.
    def var(self, name):
        return name, f"v['{name}']"

    # An index that mostly stays inside of an array with `count` elements.
    def index(self, count):
        z, p = self.any_index(count)
        return z, f'({p} & 65535)'

    # The same without the truncation to 16 bits.
    def any_index(self, count):
        k = self.r.randrange(20)
        loops = [x for x in self.loops if x]
        if loops and k < 17:
            x = self.pick(loops[-1], *loops)
            zv, pv = self.var(x)
            k = self.r.randrange(13)
            c = self.pick(1, 1, 2, 3, 5, 17, 40, 130, 256, 300)
            c = min(c, max(1, count // 3))
            if k < 6:
                return zv, pv
            if k == 6:
                return f'{zv} + {c}', f'({pv} + {c})'
            if k == 7:
                return f'{c} + {zv}', f'({c} + {pv})'
            if k == 8:
                return f'{zv} - {c}', f'({pv} - {c})'
            if k == 9:
                y = self.pick('d', 'n', 'gb')
                return f'{zv} + {y}', f"({pv} + v['{y}'])"
            if k == 12:
                return f'{zv} + {zv}', f'({pv} + {pv})'
            if k == 10:
                return f'd + {zv} + {c}', f"(v['d'] + {pv} + {c})"
            return f'({zv} + n) - 1', f"({pv} + v['n'] - 1)"
        if k < 18:
            return self.var('d')
        c = self.r.randrange(count)
        return str(c), str(c)

    # (ZAP, Python location arguments) of an element.
    def place(self):
        k = self.r.randrange(21)
        if k >= 18:
            name = self.pick('ta', 'ta', 'ts')
            f = self.pick('x', 'y', 'z')
            off, w = QFIELDS[f]
            z, p = self.index(QUADS[name])
            return f'{name}[{self.argument(z)}].{f}', f"'{name}', {p} * 4 + {off}, {w}"
        if k < 9:
            name = self.pick('ba', 'ba', 'ba', 'bb', 'bs', 'wa', 'wa', 'ws', 'la')
            w, count = ARRAYS[name]
            z, p = self.index(count)
            return f'{name}[{self.argument(z)}]', f"'{name}', {p} * {w}, {w}"
        if k < 12:
            name = self.pick('sa', 'sa', 'ss')
            f = self.pick('x', 'y', 'l')
            off, w = FIELDS[f]
            z, p = self.index(STRUCTS[name])
            if self.chance(0.25):
                q = self.r.randrange(3)
                return f'{name}[{self.argument(z)}].z[{q}]', f"'{name}', {p} * 10 + {3 + q}, 1"
            return f'{name}[{self.argument(z)}].{f}', f"'{name}', {p} * 10 + {off}, {w}"
        if k == 12:
            z, p = self.index(130)
            q = self.pick('2', 'gb')
            return f'm[{q}][{self.argument(z)}]', f"'m', {q if q == '2' else chr(118) + '[' + repr(q) + ']'} * 130 + {p}, 1"
        if k == 13:
            z, p = self.index(5)
            return f'm[{self.argument(z)}][7]', f"'m', {p} * 130 + 7, 1"
        if k == 14:
            z, p = self.index(700)
            form = self.pick(f'pb[{self.argument(z)}]', f'(pb + ({self.argument(z)}))^', f'pb[{self.argument(z)}]')
            return form, f"'ba', {p}, 1"
        if k == 15:
            z, p = self.index(250)
            return f'pg[{self.argument(z)}]', f"'bb', v['pg'] + {p}, 1"
        if k == 16:
            z, p = self.index(400)
            return self.pick(f'pw[{self.argument(z)}]', f'(pw + ({self.argument(z)}))^'), f"'wa', {p} * 2, 2"
        z, p = self.index(90)
        return f'ps[{self.argument(z)}].y', f"'sa', {p} * 10 + 1, 2"

    # An address for PEEK / POKE: not LONG, and no LONG offset of an address.
    def raw(self, z):
        is_long = self.long & set(re.findall(r'\w+', z))
        return f'loww(base + ({z}))' if is_long and self.chance(0.4) else f'@ba + loww({z})' if is_long else f'base + ({z})'

    # An index or an argument for a WORD parameter.
    def argument(self, z):
        return f'loww({z})' if self.long & set(re.findall(r'\w+', z)) else z

    # (ZAP, Python) of a value; + - & | ^ do not depend on the width.
    def value(self, depth=1):
        k = self.r.randrange(12)
        if depth and k < 4:
            (z1, p1), (z2, p2), op = self.value(0), self.value(0), self.pick('+', '-', '^', '&', '|')
            return f'({z1} {op} {z2})', f'({p1} {op} {p2})'
        if k < 8:
            z, p = self.place()
            return z, f'ld({p})'
        if k == 8:
            z, p = self.index(700)
            return self.pick(f'peek({self.raw(z)})', f'peek_ba({self.argument(z)})'), f"ld('ba', {p}, 1)"
        if k < 11:
            return self.var(self.pick(*self.words, *self.bytes, 'gj', 'gs'))
        c = self.pick(0, 1, 7, 255, 256, 0x1234)
        return str(c), str(c)

    def condition(self):
        k = self.r.randrange(4)
        z, p = self.place()
        if k == 0:
            return z, f'ld({p}) != 0'
        op = self.pick('==', '!=', '<', '>', '<=', '>=')
        if k == 1:
            c = self.pick(0, 1, 5, 100, 300)
            return f'{z} {op} {c}', f'ld({p}) {op} {c}'
        z2, p2 = self.var(self.pick(*self.words, *self.bytes, 'gj'))
        return f'{z2} {op} {z}', f'{p2} {op} ld({p})'

    # A constant has to fit into the place where it is stored (bytes or the mask of a variable).
    def fitting(self, zap, py, mask):
        if re.search('[a-z]', zap):
            return zap, py
        c = str(eval(zap) & mask)
        return c, c

    def assign(self, name, zap, py):
        zap, py = self.fitting(zap, py, int(self.mask(name)))
        self.out(f'{name} = {zap}', f"v['{name}'] = ({py}) & {self.mask(name)}")

    # A change of a counter that the compiler can, or cannot follow.
    def change(self, x):
        k = self.r.randrange(9) if x not in ('gi', 'gk') and not (x == 'i' and self.taken) else self.pick(0, 4, 8, 8, 8)
        z, p = self.var(x)
        if k < 3:
            c = self.pick(1, 1, 2, 3, 10)
            self.assign(x, f'{z} + {c}', f'{p} + {c}')
        elif k == 3:
            c = self.pick(1, 2)
            self.assign(x, f'{z} - {c}', f'{p} - {c}')
        elif k == 4:
            self.assign(x, f'{z} + d', f"{p} + v['d']")
        elif k == 5:
            self.assign(x, f'{z} + n', f"{p} + v['n']")
        elif k == 6:
            self.assign(x, f'{z} ^ 3', f'{p} ^ 3')
        elif x == 'gi':
            z = self.pick('add_gi()', 'deep_gi()')
            self.out(z, z)
        elif x == 'gk':
            self.out('add_gk()', 'add_gk()')
        elif x == 'i' and self.taken:
            z = self.pick('add_to(@i)', 'pi^ = pi^ + 2', 'bump_pi()')
            self.out(z, f"v['i'] = v['i'] + {1 if 'bump' in z else 2} & {self.mask('i')}")
        else:
            self.assign(x, f'{z} + 1', f'{p} + 1')

    def statement(self):
        self.out(None, 'tick()')
        k = self.r.randrange(24)
        if k < 9:
            (z, p), (vz, vp) = self.place(), self.value()
            if self.chance(0.25):
                op = self.pick('+', '-', '^')
                self.out(f'{z} {op}= {vz}', f'st({p}, ld({p}) {op} ({vp}))')
            else:
                vz, vp = self.fitting(vz, vp, (1 << 8 * int(p.rsplit(',', 1)[1])) - 1)
                self.out(f'{z} = {vz}', f'st({p}, {vp})')
        elif k < 13:
            z, p = self.value()
            self.assign('s', f's + ({z})', f"v['s'] + ({p})")
        elif k == 20 and self.chance(0.4):
            z, p = self.index(700)
            vz, vp = self.value(0)
            self.out(f'poke({self.raw(z)}, low({vz}))', f"st('ba', {p}, 1, {vp})")
        elif k in (13, 14) and self.loops and self.loops[-1]:
            self.change(self.pick(*[x for x in self.loops if x]))
        elif k == 15:
            z = self.pick('gj', 'gs', 'b', 'c', 'n', 'd', 'gb')
            vz, vp = self.value(0)
            if z in ('n', 'd'):
                vz, vp = f'({vz}) & 15', f'({vp}) & 15'
            if z == 'gb':
                vz, vp = f'({vz}) & 3', f'({vp}) & 3'
            self.assign(z, vz, vp)
        elif k == 16:
            z = self.pick('move_pg()', 'own_loop()', 'add_gi()', 'add_gk()')
            self.out(z, z)
        elif k < 20 or self.nest > 2:
            z, p = self.condition()
            self.out(f'if {z}', f'if {p}:')
            self.block(self.r.randrange(1, 3))
            if self.chance(0.3):
                self.out('else', 'else:')
                self.block(1)
            self.out('end')
        elif k == 20 and self.loops and self.nest:
            z, p = self.condition()
            word = self.pick('break', 'continue')
            self.out(f'if {z}', f'if {p}:')
            self.depth += 1
            if word == 'continue' and self.at_continue[-1]:
                self.out(None, self.at_continue[-1])
            self.out(word, word)
            self.depth -= 1
            self.out('end')
        else:
            self.loop()

    def block(self, n):
        self.depth += 1
        for _ in range(n):
            self.statement()
        self.depth -= 1

    at_continue: list = []

    def loop(self):
        self.nest += 1
        free = [x for x in ('i', 'i', 'j', 'k', 'gi', 'gj', 'b', 'c', 'gk') if x not in self.loops]
        x = self.pick(*free) if not self.loops or self.chance(0.95) else self.loops[-1] or 'k'
        wide = x not in ('b', 'c', 'gk')
        z, p = self.var(x)
        kind = self.pick('for', 'for', 'for', 'while', 'while', 'repeat')
        limit = self.mask(x) + 1
        size = self.pick(3, 10, 40, 130, 300) if self.nest == 1 else self.pick(2, 5, 12)
        start = self.pick(0, 0, 0, 1, 5, 250, 256, 200)
        if not wide:
            start, size = start % 200, min(size, 50)
        step = self.pick(1, 1, 1, 1, 2, 3, 7, 40, 64, 130) if kind != 'for' or self.chance(0.4) else 1
        idle = self.chance(0.3)                 # the body does not use the counter
        if idle and self.nest == 1 and wide and self.chance(0.7):
            size, step, kind = self.pick(255, 256, 257, 300, 511, 512, 513, 600), self.pick(1, 1, 1, 2), 'for'
        size = size * min(step, 3)
        mask = limit - 1
        high = 0                                # added to the start and the end
        if x in self.long and self.chance(0.35):
            high = self.pick(0x10000, 0x10000, 0x12340000, 0xFFFF0000)
            if idle and self.chance(0.6):
                high -= self.r.randrange(size + start + 2)      # the carry goes to byte 2
        names = lambda *a: [y for y in a if not high or y in self.long]
        body = self.r.randrange(1, 4) if not idle else 1
        if kind == 'for':
            down = self.chance(0.25)
            a, e = (start + size, start) if down else (start, start + size)
            a, e = a & mask, e & mask
            if self.chance(0.2):
                e = e | 0xFF if down else (e + 255) & 0x700 & mask or e
            if self.chance(0.1):
                a, e = e, a                     # not a single pass
            a, e = a + high & mask, e + high & mask
            az, ap, ez, ep = str(a), str(a), str(e), str(e)
            if self.chance(0.3):
                name = self.pick(*names('n', 'gs') or [None]) if wide else 'd'
                if name:
                    self.assign(name, ez, ep)
                    ez, ep = self.var(name)
            elif self.chance(0.15):
                ez, ep = f'n + {e}', f"(v['n'] + {e} & {max(self.mask('n'), self.mask(x))})"
            if self.chance(0.2):
                name = self.pick(*names('gj', 'k') or [None]) if wide else 'd'
                if name and name != ez and name not in self.loops:
                    self.assign(name, az, ap)
                    az, ap = self.var(name)
            stepz, stepp = str(step), str(step)
            if self.chance(0.12) and not down:
                self.assign('d', stepz, stepp)
                stepz, stepp = self.var('d')
            neg = '-' if down else ''
            self.out(f'for {z} = {az} to {ez}' + (f' step {neg}{stepz}' if stepz != '1' or down else ''))
            t = f't{len(self.p)}'
            self.out(None, f'{p} = {ap}')
            self.out(None, f'{t} = {ep}; {t}s = {stepp}')
            self.out(None, f'while {p} {">" if down else "<"} {t}:')
            after = f'{p} = {p} {"-" if down else "+"} {t}s & {mask}; tick()'
        elif not wide and self.chance(0.3):
            self.wrapping(x)
            return
        else:
            start += high
            e = start + size & mask
            self.assign(x, str(start), str(start))
            ez, ep = str(e), str(e)
            if self.chance(0.3) and 'n' != x:
                name = self.pick(*names('gs', 'gj' if x != 'gj' and 'gj' not in self.loops else 'gs') or [None]) if wide else 'd'
                if name:
                    self.assign(name, ez, ep)
                    ez, ep = self.var(name)
            after = ''
            if kind == 'while':
                self.out(f'while {z} < {ez}', f'while {p} < {ep}:')
            else:
                self.out('repeat', 'while True:')
        self.loops.append(None if idle else x)
        if kind == 'repeat':
            self.at_continue = self.at_continue + [f'if {p} >= {ep}: break']
        else:
            self.at_continue = self.at_continue + [after]
        self.depth += 1
        self.out(None, 'tick()')
        early = kind != 'for' and self.chance(0.5)
        if early:
            self.change_step(x, step)
        if self.chance(0.7 if x == 'gi' or x == 'i' and self.taken else 0.15):
            self.follow(x)
        self.depth -= 1
        self.block(body)
        self.depth += 1
        if kind != 'for' and not early:
            self.change_step(x, step)
        if after:
            self.out(None, after)
        if kind == 'repeat':
            self.out(None, f'if {p} >= {ep}: break')
        self.depth -= 1
        self.out('end' if kind != 'repeat' else f'until {z} >= {ez}')
        self.loops.pop()
        self.at_continue = self.at_continue[:-1]
        self.nest -= 1
        self.assign('s', f's ^ {z}', f"v['s'] ^ {p}")

    # An element, a change of the index and the element again: the address must follow.
    def follow(self, x):
        z, p = self.var(x)
        name = self.pick('wa', 'wa', 'ba', 'la')
        w, c = ARRAYS[name][0], self.r.randrange(1, 250)
        p = f'({p} & 65535)'
        self.out(f'{name}[{self.argument(z)}] = {c}', f"st('{name}', {p} * {w}, {w}, {c})")
        self.change(x)
        self.out(f'{name}[{self.argument(z)}] ^= {c}', f"st('{name}', {p} * {w}, {w}, ld('{name}', {p} * {w}, {w}) ^ {c})")

    # A BYTE counter that passes 255 or 0.
    def wrapping(self, x):
        z, p = self.var(x)
        down = self.chance(0.4)
        first, last = self.r.randrange(250, 256), self.r.randrange(0, 5)
        if down:
            first, last = last, first
        self.assign(x, str(first), str(first))
        self.out('repeat', 'while True:')
        self.loops.append(None)                 # the body must not change it, the loop would not end
        self.at_continue = self.at_continue + [f'if {p} == {last}: break']
        self.depth += 1
        for _ in range(self.r.randrange(1, 4)):
            name = self.pick('wa', 'ba', 'wa')
            w = ARRAYS[name][0]
            c = self.pick('', '', ' + 3')
            (vz, vp), place = self.value(0), f"'{name}', ({p}{c}) * {w}, {w}"
            vz, vp = self.fitting(vz, vp, (1 << 8 * w) - 1)
            self.out(f'{name}[{self.argument(z + c)}] = {vz}', f'st({place}, {vp})')
            self.out(f'gs ^= {name}[{self.argument(z)}]', f"v['gs'] = v['gs'] ^ ld('{name}', {p} * {w}, {w})")
        step = -1 if down else 1
        self.assign(x, f'{z} {"-" if down else "+"} 1', f'{p} + {step}')
        self.out(None, f'tick()')
        self.out(None, f'if {p} == {last}: break')
        self.depth -= 1
        self.out(f'until {z} == {last}')
        self.loops.pop()
        self.at_continue = self.at_continue[:-1]
        self.nest -= 1

    def change_step(self, x, step):
        z, p = self.var(x)
        self.assign(x, f'{z} + {step}', f'{p} + {step}')

    # ---- Directed loops -------------------------------------------------------------------

    # An element at counter + distance: (ZAP, Python, width).
    def element(self, x, far):
        name = self.pick('wa', 'wa', 'wb', 'wb', 'la', 'ta', 'ta', 'ba', 'pw', 'sa')
        small = [n for n, count in (('bs', 200), ('ws', 100), ('ws', 100), ('ts', 30), ('ss', 20)) if self.reach + 10 < count]
        if small and self.chance(0.25 if x in self.words or x == 'gi' else 0.75):
            name = self.pick(*small)
        c = self.pick(*far)
        z, p = self.var(x)
        if c == 'd':
            z, p = f'{z} + d', f"({p} + v['d'])"
        elif c:
            z, p = f'{z} {"+" if c > 0 else "-"} {abs(c)}', f'({p} + {c})'
        p = f'({p} & 65535)'
        if name in ('ta', 'sa', 'ts', 'ss'):
            size = 4 if name[0] == 't' else 10
            f = self.pick('x', 'y', 'y')
            off, w = QFIELDS[f]
            return f'{name}[{self.argument(z)}].{f}', f"'{name}', {p} * {size} + {off}, {w}", w
        if name == 'pw':
            return self.pick(f'pw[{self.argument(z)}]', f'(pw + ({self.argument(z)}))^'), f"'wa', {p} * 2, 2", 2
        w = ARRAYS[name][0]
        return f'{name}[{self.argument(z)}]', f"'{name}', {p} * {w}, {w}", w

    # One statement of a directed loop.
    def walk(self, x, far, uses):
        (z, p, w), (z2, p2, _), (z3, p3, _) = (self.element(x, far) for _ in range(3))
        c = self.pick(0, 1, 5, 255, 256, 0x1234)
        op = self.pick('+', '+', '-', '^', '&', '|')
        k = self.r.randrange(14) if uses else 13
        if k < 2:
            c &= (1 << 8 * w) - 1                   # a constant has to fit
            self.out(f'{z} = {c}', f'st({p}, {c})')
        elif k < 4:
            self.out(f'{z} = {z2}', f'st({p}, ld({p2}))')
        elif k < 6:
            self.out(f'{z} = {z2} {op} {z3}', f'st({p}, ld({p2}) {op} ld({p3}))')
        elif k < 8:
            self.out(f'{z} {op}= {c or 7}', f'st({p}, ld({p}) {op} {c or 7})')
        elif k == 8:
            self.out(f'{z} = {x}', f"st({p}, v['{x}'])")
        elif k == 9:
            self.out(f'if {z2}', f'if ld({p2}) != 0:')
            self.depth += 1
            self.out(f'{z} = {z2} {op} s', f"st({p}, ld({p2}) {op} v['s'])")
            self.depth -= 1
            self.out('end')
        elif k == 10:
            self.out(f'if {z2} >= {z3}', f'if ld({p2}) >= ld({p3}):')
            self.depth += 1
            self.out(f'{z} ^= {c}', f'st({p}, ld({p}) ^ {c})')
            self.depth -= 1
            self.out('end')
        elif k == 11:
            self.assign('s', f's + high({z2})' if '.x' not in z2 and '.z' not in z2 and z2[0] != 'b' else f's + {z2}',
                        f"v['s'] + (ld({p2}) >> 8 & 255)" if '.x' not in z2 and '.z' not in z2 and z2[0] != 'b' else f"v['s'] + ld({p2})")
        elif k == 12:
            self.assign('s', f's + ({z2})', f"v['s'] + ld({p2})")
        else:
            self.assign('s', f's + {c or 3}', f"v['s'] + {c or 3}")

    def directed(self):
        wide = self.chance(0.75)
        x = self.pick('i', 'i', 'j', 'gi') if wide else self.pick('b', 'c')
        z, p = self.var(x)
        step = self.pick(1, 1, 1, 1, 1, 1, 2, 3, -1, -1, -1, -2, 64, 100)
        top = 380 if wide else 250
        for _ in range(200):
            first = self.pick(0, 0, 0, 0, 1, 5, 30, 62, 63, 64, 65, 126, 127, 128, 129, 250, 255, 256)
            count = self.pick(1, 2, 3, 8, 15, 40, 63, 64, 65, 100, 127, 128, 129, 130, 200, 250, 255, 256, 257, 300)
            last = first + (count - 1) * step
            if step < 0:
                first, last = first - (count - 1) * step, first
            if max(first, last) <= top and min(first, last) >= 2 * (step < 0) and last + step >= 0:
                break
        else:
            first, last, count, step = 0, 9, 10, 1
        reach = self.reach = max(first, last)
        records = reach < 85                # sa has only 90 elements
        far = [0, 0, 0, 0, 1, 2, 'd'] + [-1] * (min(first, last) > 0)
        mask = self.mask(x)
        end = last + (1 if step > 0 else -1) * self.r.randrange(1, abs(step) + 1)
        if end < 0:
            end = last + step
        high = self.pick(0x10000, 0x10000, 0x345670000, 0xFFFF0000) & mask if x in self.long and self.chance(0.3) else 0
        first, last, end = first + high, last + high, end + high
        names = lambda *a: [y for y in a if not high or y in self.long]
        ez, ep = str(end), str(end)
        if self.chance(0.35) and (not wide or names('n', 'gs', 'k')):
            name = self.pick(*names('n', 'gs', 'k')) if wide else 'gk'
            if wide and end < 256 and self.chance(0.4):
                name = 'gk'
            self.assign(name, ez, ep)
            ez, ep = self.var(name)
        az, ap = str(first), str(first)
        if self.chance(0.2) and (not wide or names('gj')):
            name = 'gj' if wide else 'gb'
            self.assign(name, az, ap)
            az, ap = self.var(name)
        kind = self.pick('for', 'for', 'for', 'while', 'repeat')
        up = step > 0
        move = f'{p} = {p} + {step} & {mask}'
        if kind == 'for':
            self.out(f'for {z} = {az} to {ez}' + (f' step {step}' if step != 1 else ''))
            t = f't{len(self.p)}'
            self.out(None, f'{p} = {ap}; {t} = {ep}')
            self.out(None, f'while {p} {"<" if up else ">"} {t}:')
        else:
            self.assign(x, az, ap)
            self.out(f'while {z} {"<" if up else ">"} {ez}' if kind == 'while' else 'repeat',
                     f'while {p} {"<" if up else ">"} {ep}:' if kind == 'while' else 'while True:')
        self.depth += 1
        self.out(None, 'tick()')
        uses = self.chance(0.75)
        for _ in range(self.pick(1, 1, 2, 3)):
            keep = self.pick
            if not records:
                self.pick = lambda *a: keep(*[y for y in a if y != 'sa'])
            self.walk(x, far, uses)
            self.pick = keep
        if self.chance(0.1):
            word = self.pick('break', 'continue') if kind == 'for' else 'break'
            self.out(f'if s > {self.pick(1000, 30000)}', f"if v['s'] > {self.z and 0 or 0}:")
            self.p.pop()
            limit = self.z[-1].split('>')[1].strip()
            self.p.append('    ' * self.depth + f"if v['s'] > {limit}:")
            self.depth += 1
            self.out(word, f'{move}; continue' if word == 'continue' else 'break')
            self.depth -= 1
            self.out('end')
        if kind == 'for':
            self.out(None, move)
        else:
            self.assign(x, f'{z} {"+" if up else "-"} {abs(step)}', f'{p} + {step}')
        if kind == 'repeat':
            self.out(None, f'if {p} {">=" if up else "<="} {ep}: break')
        self.depth -= 1
        self.out('end' if kind != 'repeat' else f'until {z} {">=" if up else "<="} {ez}')
        self.assign('s', f's ^ {z}', f"v['s'] ^ {p}")

    def program(self):
        for name in self.words:
            self.assign(name, *(2 * [str(self.pick(0, 1, 4, 9))]))
        for name in self.bytes:
            self.assign(name, *(2 * [str(self.pick(0, 1, 4, 9))]))
        # (not a loop over arrays: the pattern must not depend on the code under test)
        for q in range(self.r.randrange(3, 9)):
            name = self.pick(*ARRAYS)
            w, count = ARRAYS[name]
            at, c = self.r.randrange(min(count, 50)), self.r.randrange(1, 256)
            self.out(f'{name}[{at}] = {c}', f"st('{name}', {at * w}, {w}, {c})")
        if self.is_directed:
            for name in ('wa', 'wb', 'la'):     # something to calculate with
                w, count = ARRAYS[name]
                for at in self.r.sample(range(390), 12):
                    c = self.r.randrange(1, 60000)
                    self.out(f'{name}[{at}] = {c}', f"st('{name}', {at * w}, {w}, {c})")
            for _ in range(8):
                self.directed()
        else:
            for _ in range(self.r.randrange(2, 4)):
                self.loop() if self.chance(0.8) else self.statement()
        body = ['    ' + x for x in self.z]
        kind = lambda name: 'long' if name in self.long else 'word'
        self.p.insert(0, f'long.update({sorted(self.long)})')
        zap = head(self.long, 'i' if self.taken else 'gj') + 'proc main()\n' + ''.join(f'    {kind(x)} {x}\n' for x in self.words) + '    byte b, c, d\n    base = @ba\n    pi = @' + ('i' if self.taken else 'gj') + '\n' + '\n'.join(body) + '\n    gs ^= s\nend\n'
        return zap, '\n'.join(self.p)


# Expected memory, or None when the program is not usable.
def expected(py):
    """Runs the Python form of a program."""
    m = Model()
    env = dict(v=m.v, ld=m.ld, st=m.st, tick=m.tick, add_gi=m.add_gi, deep_gi=m.deep_gi, add_gk=m.add_gk, move_pg=m.move_pg, own_loop=m.own_loop, long=m.long)
    for n in 'ijknsbcd':
        m.v[n] = 0
    try:
        exec(py, env)
    except Skip:
        return None
    result = {'_' + n.upper(): bytes(d) for n, d in m.mem.items()}
    v = m.v
    v['gs'] ^= v['s']
    for name in ('gs', 'gi', 'gj'):
        size = 4 if name in m.long else 2
        result['_' + name.upper()] = (v[name] & (1 << 8 * size) - 1).to_bytes(size, 'little')
    result |= {'_GB': bytes([v['gb']]), '_GK': bytes([v['gk']])}
    return result


# Compile, link and run one variant; returns an error text or ''.
def run(base, options, want):
    """The addresses of the variables come from the label file of the linker.  Only the variables of want keep their last values."""
    n = base + '_' + options.replace(' ', '')
    cpu = '6502' if '6502' in options else '65c02'

    def sh(*cmd, **kw):
        return subprocess.run(cmd, capture_output=True, text=True, cwd=REPO, **kw)

    keep = '--keep-globals=' + ','.join(name[1:].replace('$', '.') for name in want)
    c = sh(sys.executable, ROOT + '/compiler.py', *options.split(), keep, base + '.zap', '-o', n + '.s')
    if c.returncode:
        return f'[{options}] COMPILER: {c.stdout[-400:]}{c.stderr[-400:]}'
    for src, obj, dbg in ((n + '.s', n + '.o', ['-g']), ('lib/atari/exehdr.s', n + '_h.o', [])):
        c = sh('ca65', '-I', 'lib', '-t', 'none', *dbg, '--cpu', cpu, src, '-o', obj)
        if c.returncode:
            return f'[{options}] CA65: {c.stderr[-400:]}'
    c = sh('ld65', '-C', 'cfg/my_atari.cfg', '-Ln', n + '.lbl', n + '_h.o', n + '.o', '-o', n + '.com')
    if c.returncode:
        return f'[{options}] LD65: {c.stderr[-400:]}'
    labels = {m[2]: int(m[1], 16) for m in re.finditer(r'^al ([0-9A-F]+) \.(\S+)$', open(n + '.lbl').read(), re.M)}
    ranges = [(labels[name], len(data)) for name, data in want.items() if name in labels]
    with open(n + '.json', 'w') as f:
        json.dump({'max_cycles': 4000000, 'verbose': False,
                   'dump_memory': [f'0x{a:04X}-0x{a + size - 1:04X}' for a, size in ranges]}, f)
    sh('6502_simulator', '--cpu', cpu, '--config', n + '.json', '--dump-file', n + '.txt', n + '.com')
    try:
        dump = open(n + '.txt').read()
    except OSError:
        return f'[{options}] no dump'
    mem = {}
    for m in re.finditer(r'^([0-9A-F]{4}): (.*)$', dump, re.M):      # 8 columns, some of them empty
        for k in range(8):
            x = m[2][3 * k:3 * k + 2].strip()
            if x:
                mem[int(m[1], 16) + k] = int(x, 16)
    for name, data in want.items():
        for k, x in enumerate(data if name in labels else b''):
            if mem.get(labels[name] + k) != x:
                return f'[{options}] {name}+{k} = {mem.get(labels[name] + k)}, expected {x}'
    return ''


# One program: 'ok', 'skip' or the first difference.
def check(seed):
    """Files of a correct program are deleted."""
    for attempt in range(60):
        zap, py = Gen(seed * 100 + attempt).program()
        want = expected(py)
        if want is not None:
            break
    else:
        return seed, 'skip'
    if seed & 1:        # only some of the variables without an index: the compiler leaves out the others and what nobody reads
        some = random.Random(seed)
        want = {name: data for name, data in want.items() if len(data) > 4 or some.random() < 0.3}
    base = os.path.join(OUT, f'loop_{seed}')
    with open(base + '.zap', 'w') as f:
        f.write(zap)
    with open(base + '.py', 'w') as f:
        f.write(py)
    errors = [e for e in (run(base, o, want) for o in VARIANTS) if e]
    for f in os.listdir(OUT):
        if f.startswith(f'loop_{seed}_') or not errors and f.startswith(f'loop_{seed}.'):
            os.remove(os.path.join(OUT, f))
    return seed, '\n   '.join(errors) or 'ok'


def main():
    first = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    count = int(sys.argv[2]) if len(sys.argv) > 2 else 300
    os.makedirs(OUT, exist_ok=True)
    total = {'ok': 0, 'skip': 0, 'bad': 0}
    with cf.ProcessPoolExecutor() as ex:
        for seed, result in ex.map(check, range(first, first + count), chunksize=4):
            total[result if result in total else 'bad'] += 1
            if result not in total:
                print(f'{seed}: {result}', flush=True)
    print(f"{count} programs: {total['ok']} ok, {total['skip']} skipped, {total['bad']} wrong")
    sys.exit(total['bad'] > 0)


if __name__ == '__main__':
    main()
