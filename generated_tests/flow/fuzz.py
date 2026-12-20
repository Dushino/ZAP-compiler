#!/usr/bin/env python3
"""Random programs with loops, branches, calls and ASM routines: all four variants must give
the same memory.  The optimiser (regopt.py, asm_flow.py) works across labels, loops and calls;
the code without -O1 is the reference.

usage: fuzz.py [first-seed] [count] [compiler-dir]     a failing program stays in out/
"""
import concurrent.futures as cf, os, random, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(sys.argv[3]) if len(sys.argv) > 3 else os.path.dirname(os.path.dirname(HERE))
REPO = os.path.dirname(os.path.dirname(HERE))
OUT = os.path.join(HERE, 'out')
VARIANTS = ['', '-6502', '-O1', '-6502 -O1']
CONFIG = '{"max_cycles": 6000000, "verbose": false, "dump_memory": ["0x9C40-0x9CBF", "0x9D00-0x9DFF"]}'

# Routines written in assembler: what they do to A, X and Y differs.
ASM = {
    'keepall': ['pha', 'txa', 'pha', 'tya', 'pha', 'lda _GB0', 'ldx #7', 'ldy #9', 'eor #$5A', 'sta _GB0',
                'pla', 'tay', 'pla', 'tax', 'pla', 'rts'],
    'keepa': ['pha', 'ldx _GB1', 'inx', 'stx _GB1', 'ldy #3', 'pla', 'rts'],
    'keepxy': ['lda _GB2', 'clc', 'adc #3', 'sta _GB2', 'rts'],
    'swap': ['pha', 'txa', 'pha', 'tya', 'tax', 'pla', 'tay', 'pla', 'rts'],
    'killx': ['ldx #$33', 'stx _GB3', 'rts'],
    'killy': ['ldy #8', '@l: dey', 'bne @l', 'sty _GB3', 'rts'],
    'cond': ['lda _GB0', 'lsr a', 'bcc @e', 'ldy #77', '@e:', 'rts'],
    'tail': ['inc _GW0', 'jmp _KEEPALL'],
    'deep': ['jsr _KEEPA', 'jsr _KEEPXY', 'rts'],
}
BLOCKS = [['inc _GB1'], ['ldx #5', 'stx _GB2'], ['lda #1', 'sta _GB3'], ['ldy _GB0', 'sty _GB1'],
          ['pha', 'lda #$44', 'sta _GB0', 'pla'], ['jsr _KEEPALL'], ['jsr _SWAP']]


class Gen:
    """One random program."""

    def __init__(self, seed):
        self.r = random.Random(seed)
        self.procs = []             # (name, parameter types, return type or '')
        self.lines = []

    def pick(self, *items):
        return self.r.choice(items)

    # Byte-sized variables usable in an expression.
    def bytes_(self):
        return self.b + ['gb0', 'gb1', 'gb2', 'gb3', 'vb']

    def words(self):
        return self.w + ['gw0', 'gw1']

    def index(self):
        return self.pick(str(self.r.randrange(16)), f'({self.pick(*self.bytes_())} & 15)', *(self.loopv or ['3']))

    def const(self):
        return str(self.pick(0, 0, 0, 1, 1, 2, 5, 16, 127, 128, 255, self.r.randrange(256)))

    def atom(self, t):
        k = self.r.randrange(12)
        if k < 3:
            return self.const()
        if k < 7 or t == 'b' and k < 8:
            return self.pick(*self.bytes_())
        if k == 8:
            return f'ab[{self.index()}]'
        if k == 9:
            return f'pb[{self.index()}]'
        if k == 10:
            fs = [p for p in self.procs if p[2] and p[2] <= t and len(p[1]) < 3]
            if fs and self.budget > 0:
                return self.call(self.pick(*fs))
        if t == 'b':
            return f'st.b{self.r.randrange(2)}'
        return self.pick(*self.words(), f'aw[{self.index()}]', str(self.r.randrange(65536)), 'st.w0')

    def expr(self, t, depth=2):
        if depth == 0 or self.r.random() < 0.45:
            return self.atom(t)
        op = self.pick('+', '+', '-', '-', '&', '|', '^', '<<', '>>', '*')
        a = self.expr(t, depth - 1)
        if op in ('<<', '>>'):
            return f'({a} {op} {self.r.randrange(1, 8)})' if op == '>>' or re.search('[a-z]', a) else a
        e = f'({a} * {self.pick(2, 3, 4, 5, 10)})' if op == '*' else f'({a} {op} {self.expr(t, depth - 1)})'
        if not re.search('[a-z]', e) and not -128 <= eval(e) <= (255 if t == 'b' else 65535):
            return self.pick(*(self.bytes_() if t == 'b' else self.words()))        # a constant has to fit into its place
        return e

    def cond(self, depth=1):
        if depth and self.r.random() < 0.25:
            return f'({self.cond(0)} {self.pick("&&", "||")} {self.cond(0)})'
        t = self.pick('b', 'b', 'w')
        a, k = self.atom(t), self.r.randrange(6)
        if k == 0:
            return a
        if k == 1:
            return f'!{a}'
        return f'{a} {self.pick("==", "!=", "<", ">", "<=", ">=")} {self.atom(t)}'

    def call(self, p):
        return f'{p[0]}({", ".join(self.expr(t, 1) for t in p[1])})'

    def out(self, depth, text):
        self.lines.append('    ' * depth + text)

    def assign(self, d):
        k = self.r.randrange(11)
        if k < 4:
            self.out(d, f'{self.pick(*self.bytes_())} = {self.expr("b")}')
        elif k < 6:
            self.out(d, f'{self.pick(*self.words())} = {self.expr("w")}')
        elif k == 6:
            self.out(d, f'ab[{self.index()}] = {self.expr("b", 1)}')
        elif k == 7:
            self.out(d, f'aw[{self.index()}] = {self.expr("w", 1)}')
        elif k == 8:
            self.out(d, f'pb[{self.index()}] = {self.expr("b", 1)}')
        elif k == 9:
            self.out(d, f'st.{self.pick("b0", "b1", "w0")} = {self.expr("b", 1)}')
        else:
            self.out(d, f'{self.pick(*self.bytes_(), *self.words())} {self.pick("+=", "-=", "^=", "|=")} {self.atom("b")}')

    def block(self, d, nest, n=None, inloop=False):
        for _ in range(n or self.r.randrange(1, 4)):
            self.stmt(d, nest, inloop)

    def stmt(self, d, nest, inloop):
        k = self.r.randrange(22)
        if k < 8 or nest == 0 and k < 18:
            self.assign(d)
        elif k < 11 and nest:
            self.out(d, f'if {self.cond()}')
            self.block(d + 1, nest - 1, inloop=inloop)
            if self.r.random() < 0.5:
                self.out(d, 'else')
                self.block(d + 1, nest - 1, inloop=inloop)
            self.out(d, 'end')
        elif k < 16 and nest and self.budget > 0:
            self.loop(d, nest)
        elif k == 16 and nest:
            self.out(d, f'switch {self.pick(*self.bytes_())}')
            for c in self.r.sample(range(6), 3):
                self.out(d + 1, f'case {c}')
                self.block(d + 2, 0, 1)
                if self.r.random() < 0.6:
                    self.out(d + 2, 'break')
            self.out(d + 1, 'default')
            self.block(d + 2, 0, 1)
            self.out(d, 'end')
        elif k == 17 and inloop:
            self.out(d, f'if {self.cond(0)}')
            self.out(d + 1, self.pick('break', 'continue'))
            self.out(d, 'end')
        elif k == 18:
            self.out(d, 'asm')
            for line in self.r.choice(BLOCKS + [[f'jsr _RA{n}'] for n in range(4)]):
                self.out(d + 1, line)
            self.out(d, 'end')
        elif k == 19:
            self.out(d, f'{self.pick(*self.asm)}()')
        elif k == 20:
            self.out(d, f'trace({self.expr("b", 1)})')
        elif self.procs and self.budget > 0:
            p = self.pick(*self.procs)
            self.budget -= 1
            self.out(d, self.call(p) if not p[2] else f'{self.pick(*self.bytes_())} = {self.call(p)}')
        else:
            self.assign(d)

    def loop(self, d, nest):
        self.budget -= 2
        kind = self.r.randrange(7)
        v = f'i{nest}'
        self.loopv.append(v)
        if kind < 4:
            n = self.r.randrange(0, 9)
            head = self.pick(f'for {v} = 0 to {n}', f'for {v} = {n} to 0 step -1', f'for {v} = 0 to (gb{self.r.randrange(4)} & 7)',
                             f'for {v} = 1 to {2 * n + 1} step 2')
            if kind == 3:
                self.out(d, f'for j{nest} = {self.pick(0, 250)} to {self.pick(255, 260, 259)} step {self.pick(5, 40)}')
                self.out(d + 1, f'{v} = j{nest} & 15')
            else:
                self.out(d, head)
            self.block(d + 1, nest - 1, inloop=True)
        elif kind < 6:
            self.out(d, f'{v} = {self.r.randrange(0, 5)}')
            self.out(d, f'while {v} < {self.r.randrange(1, 9)}')
            self.out(d + 1, f'{v} += 1')
            self.block(d + 1, nest - 1, inloop=True)
        else:
            self.out(d, f'{v} = 0')
            self.out(d, 'repeat')
            self.out(d + 1, f'{v} = {v} + 1')
            self.block(d + 1, nest - 1, inloop=True)
            self.out(d, f'until {v} >= {self.r.randrange(1, 7)}')
            self.loopv.pop()
            return
        self.out(d, 'end')
        self.loopv.pop()

    # Random routine in assembler.  Registers with an unknown value (from the caller) are only
    # saved, moved and restored; they are never stored, compared or used as an operand.
    def asm_routine(self, earlier):
        r = self.r
        known = dict.fromkeys('AXY', False)
        stack, code, label = [], [], 0
        save = r.choice([(), (), 'A', 'AX', 'AXY', 'AY', 'XY'])
        if save:                                     # the usual prologue and epilogue
            code.append('pha')
            for x in 'XY':
                if x in save:
                    code += [f't{x.lower()}a', 'pha']
        for _ in range(r.randrange(2, 12)):
            k = r.randrange(13)
            x = r.choice('AXY')
            g = f'_GB{r.randrange(4)}'
            if k < 3:
                code.append(f'ld{x.lower()} ' + r.choice([f'#{r.randrange(256)}', g]))
                known[x] = True
            elif k == 3 and known[x]:
                code.append(f'st{x.lower()} {g}')
            elif k == 4:
                a, b = r.choice(['AX', 'AY', 'XA', 'YA'])
                code.append(f't{a.lower()}{b.lower()}')
                known[b] = known[a]
            elif k == 5 and len(stack) < 3:
                code.append('pha')
                stack.append(known['A'])
            elif k == 6 and stack:
                code.append('pla')
                known['A'] = stack.pop()
            elif k == 7:
                y = r.choice('XY')
                code.append(r.choice(['in', 'de']) + y.lower())
            elif k == 8 and known['A']:
                code += ['clc', f'adc {g}']
            elif k == 9 and earlier:
                code.append(f'jsr _{r.choice(earlier).upper()}')
                known = dict.fromkeys('AXY', False)
            elif k == 10 and known[x]:
                label += 1
                y = r.choice('XY')
                code += [f'{"cmp" if x == "A" else "cp" + x.lower()} #{r.randrange(256)}', f'{r.choice(["beq", "bne", "bcc", "bcs"])} @s{label}',
                         r.choice([f'ld{y.lower()} #{r.randrange(256)}', f'inc {g}', f'in{y.lower()}']), f'@s{label}:']
                # the register may still have the value of the caller
            elif k == 11 and known[x] and x != 'A':
                label += 1
                code += [f't{x.lower()}a', f'{r.choice(["beq", "bne", "bmi", "bpl"])} @s{label}', f'dec {g}', f'@s{label}:']
                known['A'] = True
        code += ['pla'] * len(stack)
        for x in 'YX':
            if x in save:
                code += ['pla', f'ta{x.lower()}']
        if save:
            code.append('pla')
        if earlier and r.random() < 0.2:
            return code + [f'jmp _{r.choice(earlier).upper()}']
        return code + ['rts']

    def locals_(self, nb, nw):
        for i in range(nb):
            self.out(1, f'byte lb{i} = {self.const()}')
        for i in range(nw):
            self.out(1, f'word lw{i} = {self.r.randrange(65536)}')
        for i in (1, 2, 3):
            self.out(1, f'byte i{i} = 0')
            self.out(1, f'word j{i} = 0')
        self.out(1, 'byte ^pb = @ab')
        self.b += [f'lb{i}' for i in range(nb)]
        self.w += [f'lw{i}' for i in range(nw)]

    def program(self):
        o = self.out
        for line in ('struct S', '    byte b0', '    word w0', '    byte b1', 'end',
                     'byte res[128] @$9C40', 'byte tr[256] @$9D00', 'byte tp = 0',
                     'byte gb0 = 1', 'byte gb1 = 2', 'byte gb2 = 3', 'byte gb3 = 200', 'volatile byte vb = 5',
                     'word gw0 = 300', 'word gw1 = 5', 'S st = {7, 1000, 9}',
                     'byte ab[16] = {1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16}', 'word aw[16]',
                     'proc trace(byte v)', '    tr[tp] = v', '    tp += 1', 'end'):
            o(0, line)
        own = {}
        for n in range(4):
            own[f'ra{n}'] = self.asm_routine(list(own))
        self.asm = list(ASM) + list(own) * 2
        for name, code in (ASM | own).items():
            o(0, f'proc {name}() #asm')
            for line in code:
                o(1, line)
            o(0, 'end')
        for n in range(self.r.randrange(1, 5)):
            self.b, self.w, self.loopv = [], [], []
            self.budget = 3
            params = [self.pick('b', 'w') for _ in range(self.r.randrange(0, 4))]
            ret = self.pick('', '', 'b', 'w')
            names = [f'p{i}' for i in range(len(params))]
            self.b += [x for x, t in zip(names, params) if t == 'b']
            self.w += [x for x, t in zip(names, params) if t == 'w']
            plist = ', '.join(f'{"byte" if t == "b" else "word"} {x}' for x, t in zip(names, params))
            o(0, f'{"func " + ("byte" if ret == "b" else "word") if ret else "proc"} f{n}({plist})')
            self.locals_(self.r.randrange(0, 3), self.r.randrange(0, 2))
            self.block(1, 2, self.r.randrange(1, 5))
            if ret:
                o(1, f'return {self.expr(ret, 1)}')
            o(0, 'end')
            self.procs.append((f'f{n}', params, ret))
        self.b, self.w, self.loopv = [], [], []
        o(0, 'proc main()')
        self.budget = 8
        o(1, 'byte k')
        self.locals_(2, 1)
        self.block(1, 3, self.r.randrange(4, 10))
        for i, v in enumerate(['gb0', 'gb1', 'gb2', 'gb3', 'vb', 'tp', 'st.b0', 'st.b1', 'lb0', 'lb1', 'low(gw0)', 'high(gw0)',
                               'low(gw1)', 'high(gw1)', 'low(st.w0)', 'high(st.w0)', 'low(lw0)', 'high(lw0)']):
            o(1, f'res[{i}] = {v}')
        for line in ('for k = 0 to 16', '    res[32 + k] = ab[k]', '    res[64 + k] = low(aw[k])', '    res[80 + k] = high(aw[k])', 'end',
                     'res[127] = 165'):
            o(1, line)
        o(0, 'end')
        return '\n'.join(self.lines) + '\n'


# Compile, assemble, link and simulate; returns the dump or an error text.
def build(base, variant):
    tag = variant.replace(' ', '').replace('-', '') or 'def'
    cpu = '6502' if '6502' in variant else '65c02'
    b = f'{base}_{tag}'
    steps = [['python3', os.path.join(ROOT, 'compiler.py'), *variant.split(), base + '.zap', '-o', b + '.s'],
             ['ca65', '-I', 'lib', '-t', 'none', '--cpu', cpu, b + '.s', '-o', b + '.o'],
             ['ca65', '-I', 'lib', '-t', 'none', '--cpu', cpu, 'lib/atari/exehdr.s', '-o', b + '_h.o'],
             ['ld65', '-C', 'cfg/my_atari.cfg', b + '_h.o', b + '.o', '-o', b + '.com']]
    for step in steps:
        r = subprocess.run(step, cwd=REPO, capture_output=True, text=True)
        if r.returncode:
            return 'BUILD ' + step[0] + ': ' + (r.stdout + r.stderr).strip()[-300:]
    r = subprocess.run(['6502_simulator', '--cpu', cpu, '--config', base + '.json', '--verbose', '--dump-file', b + '.txt', b + '.com'],
                       cwd=REPO, capture_output=True, text=True)
    if 'Maximum cycles' in r.stdout + r.stderr or not os.path.exists(b + '.txt'):
        return 'SIM: too long'
    return open(b + '.txt').read()


# One seed: 'ok', 'skip' or the description of the difference.
def check(seed):
    base = os.path.join(OUT, f'f{seed}')
    open(base + '.zap', 'w').write(Gen(seed).program())
    open(base + '.json', 'w').write(CONFIG)
    got = [build(base, v) for v in VARIANTS]
    if got[0].startswith(('BUILD', 'SIM')):
        verdict = 'skip' if len(set(got)) == 1 or got[0].startswith('SIM') else 'differs'
        if got[0].startswith('BUILD'):
            verdict = 'build'
    else:
        verdict = 'ok' if len(set(got)) == 1 else 'differs'
    if verdict in ('ok', 'skip'):
        for name in [base + '.zap', base + '.json'] + [f'{base}_{t}{e}' for t in ('def', '6502', 'O1', '6502O1') for e in ('.s', '.o', '_h.o', '.com', '.txt')]:
            if os.path.exists(name):
                os.remove(name)
        return verdict
    bad = [v or 'default' for v, g in zip(VARIANTS, got) if g != got[0]]
    return f'{verdict} seed {seed}: {bad} {got[0] if verdict == "build" else ""}'


if __name__ == '__main__':
    os.makedirs(OUT, exist_ok=True)
    first, count = (int(a) for a in (sys.argv[1:3] + ['0', '200'][len(sys.argv[1:3]):]))
    tally = {}
    with cf.ThreadPoolExecutor(os.cpu_count()) as ex:
        for verdict in ex.map(check, range(first, first + count)):
            tally[verdict.split()[0]] = tally.get(verdict.split()[0], 0) + 1
            if verdict not in ('ok', 'skip'):
                print(verdict)
    print(tally)
    sys.exit(any(k in tally for k in ('differs', 'build')))
