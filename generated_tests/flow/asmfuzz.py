#!/usr/bin/env python3
"""Random assembly with loops, branches and calls → regopt.optimize_registers → both versions
run in a small 6502 / 65C02 emulator: all variables, the accesses to the volatile variable and
the stack must be the same.  Much denser than fuzz.py (the compiler never writes such code).

usage: asmfuzz.py [first-seed] [count] [compiler-dir]
       asmfuzz.py --show SEED [compiler-dir]      print a program before and after
       asmfuzz.py --reduce SEED [compiler-dir]    the same with the shortest program that fails
"""
import multiprocessing, os, random, sys, typing

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))

BLOCKS = [['\tinc _v0'], ['\tldx #$01', '\tstx _v1'], ['\tsta _v2'], ['\tlda #$00', '\tsta _v3'], ['\tldy _v0', '\tsty _v1'],
          ['\tpha', '\tlda #9', '\tsta _w0', '\tpla'], ['\tldy #$00', '@l:', '\tiny', '\tcpy #3', '\tbne @l'],
          # what is known behind the block: only what its last instructions, behind the last label, do
          ['\tlda _v0', '\tbeq @z', '\tlsr a', '@z:', '\tsta _v1'], ['\tsta _v0', '\tinc _v0'], ['\tlda _v2', '\tsta _v0', '\tstx _v1'],
          ['\tsta _v0', '\tlda #1'], ['\tsta _v1', '\tldy #2', '\tsta _arr,y'], ['\tlda #5', '\tsta _v0', '\tbit _v1', '\tbne @x', '\tsta _v3', '\tlda #0', '@x:'],
          ['\tsta _v0', '\tstx _v0'], ['\tldx _v1', '\tstx _vol', '\tstx _v2'], ['\tsta _w0', '\tldy #1', '\tsta (_p),y'], ['\tlda #7', '\tsta _v3', '\ttax', '\tsty _w1']]
BYTES = ['_V0', '_V1', '_V2', '_V3', '_W0', '_W0+1', '_W1', '_W1+1']
COUNTERS = [f'_C{i}' for i in range(12)]
ADDR = {'_V0': 0x80, '_V1': 0x81, '_V2': 0x82, '_V3': 0x83, '_W0': 0x84, '_W1': 0x86, '_P': 0x88, '_VOL': 0x8A, '_Q': 0x8C,
        '_ARR': 0x2000, '_BIG': 0x3000, **{c: 0x90 + i for i, c in enumerate(COUNTERS)}}
LIMIT = 30000


class Gen:
    """One random program."""

    def __init__(self, seed):
        self.r = random.Random(seed)
        self.c02 = self.r.random() < 0.5
        self.label = 0
        self.free = list(COUNTERS)
        self.code = []
        self.routines = []
        self.active = []            # counters of the loops around

    def new(self, name):
        self.label += 1
        return f'__ZAP_{name}_{self.label}'

    def op(self, *lines):
        self.code += ['\t' + ln for ln in lines]

    # Byte variable, often the counter of a loop around (only for reading).
    def src(self):
        if self.active and self.r.random() < 0.4:
            return self.r.choice(self.active)
        return self.r.choice(BYTES)

    def imm(self):
        if self.r.random() < 0.1:               # a part of an address: regopt does not know its value
            return self.r.choice(['#<_ARR', '#>_ARR', '#<_V2', '#>_V2', '#>_BIG'])
        return f'#${self.r.choice([0, 0, 0, 1, 1, 2, 5, 0x80, 0xFF]):02X}'

    def straight(self):
        r = self.r
        k = r.randrange(26)
        x = r.choice('AXY')
        if k >= 24:
            self.offset()
        elif k < 4:
            self.op(f'LD{x} {self.imm()}')
        elif k < 8:
            self.op(f'LD{x} {self.src()}')
        elif k < 11:
            self.op(f'ST{x} {r.choice(BYTES)}')
        elif k == 11:
            self.op(r.choice(['TAX', 'TAY', 'TXA', 'TYA']))
        elif k == 12:
            self.op(r.choice(['INX', 'INY', 'DEX', 'DEY'] + ['INA', 'DEA'] * self.c02))
        elif k == 13:
            self.op(f'{r.choice(["INC", "DEC", "ASL", "LSR", "ROL", "ROR"])} {r.choice(BYTES)}')
        elif k == 14:
            self.op(r.choice(['CLC', 'SEC']), f'{r.choice(["ADC", "SBC"])} {r.choice([self.imm(), self.src()])}')
            if r.random() < 0.15:
                skip = self.new('NO_V')
                self.op(f'{r.choice(["BVC", "BVS"])} {skip}', f'INC {r.choice(BYTES)}')
                self.code.append(skip + ':')
            elif r.random() < 0.3:              # the next byte of the same sum
                self.op(f'STA {r.choice(BYTES)}', f'LD{r.choice("AAX")} {r.choice([self.imm(), self.src()])}',
                        f'{r.choice(["ADC", "SBC"])} {r.choice([self.imm(), self.src()])}')
        elif k == 15:
            self.op(f'{r.choice(["AND", "ORA", "EOR"])} {r.choice([self.imm(), self.src()])}')
        elif k == 16:
            self.op(f'LDA _ARR,{r.choice("XY")}')
        elif k == 17:
            self.op(f'STA _ARR,{r.choice("XY")}')
        elif k == 18:
            self.op(*([f'LDY {self.r.choice([self.imm(), self.src()])}'] * r.randrange(2)), f'{r.choice(["LDA", "STA"])} (_P),Y')
        elif k == 19:
            self.op(f'{r.choice(["LDA", "STA", "INC", "LDX", "STY"])} _VOL')
        elif k == 20 and r.random() < 0.6:          # a pointer to a variable
            if r.random() < 0.4:
                v = r.choice(['_V2', '_V2', '_W0', '_ARR'])
                self.op(f'LDA #<{v}', 'STA _Q', f'LDA #>{v}', 'STA _Q+1')
            self.op('LDY #$00', f'{r.choice(["LDA", "STA"])} (_Q),Y')
        elif k == 20 and self.c02:
            self.op(f'STZ {r.choice(BYTES)}')
        elif k == 21 and r.random() < 0.3:      # a branch between the push and its pull: both paths pull
            skip, join = self.new('PUSHED'), self.new('JOIN')
            self.op('PHA', f'LD{r.choice("AXY")} {self.imm()}')
            self.op(f'{r.choice(["BEQ", "BNE", "BCC", "BCS", "BMI"])} {skip}')
            self.op(f'LDA {self.src()}', 'PLA', f'STA {r.choice(BYTES)}', f'JMP {join}')
            self.code.append(skip + ':')
            self.op('PLA', f'STA {r.choice(BYTES)}')
            self.code.append(join + ':')
        elif k == 21:
            self.op('PHA')
            self.straight()
            self.op('PLA')
        elif k == 22 and self.c02:
            y = r.choice('XY')
            self.op(f'PH{y}')
            self.straight()
            self.op(f'PL{y}')
        elif k == 23:
            self.op(*[f'LDA {self.imm()}'] * r.randrange(2), *([f'ST{r.choice("AXY")} {r.choice(BYTES)}'] * r.randrange(2)),
                    r.choice(['LSR A', 'ASL A', 'ROL A', 'ROR A']), *([f'{r.choice(["ROL", "ROR"])} {r.choice(BYTES)}'] * r.randrange(2)))
        elif self.routines:
            self.op(f'JSR {r.choice(self.routines)}')
        elif r.random() < 0.5:
            block = r.choice(BLOCKS)
            self.code += ['; ASM_BLOCK_BEGIN', *block, '; ASM_BLOCK_END'] + ['\t.segment "CODE"'] * (r.random() < 0.5)
            stored = [ln.split()[1].upper() for ln in block if ln.split()[0] in ('sta', 'stx', 'sty') and ',' not in ln and '(' not in ln]
            if stored and r.random() < 0.7:
                self.op(f'LD{r.choice("AAXY")} {r.choice(stored)}', f'ST{r.choice("AXY")} {r.choice(BYTES)}')

    # An offset that walks through an element in a register and then moves in memory.
    def offset(self):
        r = self.r
        v, w, x = r.choice(BYTES[:6]), r.choice(BYTES), r.choice('YYX')
        skip = self.new('INC_WORD')
        self.op(f'LD{x} {v}')
        for _ in range(r.randrange(4)):
            self.op(*r.choice([[], [f'LDA _ARR,{x}'], [f'STA _ARR,{x}'], [f'ST{x} {w}']]), r.choice([f'IN{x}', f'IN{x}', f'DE{x}']))
        n, up = r.choice([1, 2, 2, 4, 4, 5]), r.random() < 0.6
        if not up and r.random() < 0.5:
            self.op(f'LDA {v}', f'BNE {skip}', *r.sample(['DEC ' + w, 'DEC _V3', 'INC _V1'], r.randrange(1, 3)))
            self.code.append(skip + ':')
            self.op('SEC', f'SBC #${n:02X}', f'STA {v}')
        else:
            self.op(f'LDA {v}', 'CLC' if up else 'SEC', f'{"ADC" if up else "SBC"} #${n:02X}', f'STA {v}')
            if r.random() < 0.7:
                self.op(f'{r.choice(["BNE", "BCC" if up else "BCS"])} {skip}', f'{"INC" if up else "DEC"} {w}')
                self.code.append(skip + ':')
        if r.random() < 0.8:
            self.op(r.choice([f'LD{x} {v}', f'LD{x} {v}', f'LD{x} {self.imm()}', 'LDA #$00']))

    def test(self):
        """Sets the flags (sometimes it does not)."""
        r = self.r
        x = r.choice('AXY')
        if r.random() < 0.8:
            self.op(f'LD{x} {self.src()}')
        if r.random() < 0.7:
            self.op(f'{dict(A="CMP", X="CPX", Y="CPY")[x]} {r.choice([self.imm(), self.imm(), self.src()])}')

    def branch(self, target):
        self.op(f'{self.r.choice(["BEQ", "BNE", "BCC", "BCS", "BMI", "BPL"])} {target}')

    def block(self, depth, exits=()):
        for _ in range(self.r.randrange(1, 6)):
            k = self.r.randrange(12)
            if k < 8 or depth == 0:
                self.straight()
            elif k == 8:
                other, end = self.new('else'), self.new('endif')
                self.test()
                self.branch(other)
                self.block(depth - 1, exits)
                if self.r.random() < 0.5:
                    self.op(*self.r.choice([[f'JMP {end}'], [f'JMP {end}'], ['SEC', f'BCS {end}'], ['CLC', f'BCC {end}']]))
                    self.code.append(other + ':')
                    self.block(depth - 1, exits)
                    self.code.append(end + ':')
                else:
                    self.code.append(other + ':')
            elif k == 9 and exits:
                self.test()
                self.branch(self.r.choice(exits))
            elif self.free:
                self.loop(depth - 1)

    def loop(self, depth):
        r = self.r
        c = self.free.pop()
        if self.free and r.randrange(5) == 0:
            self.word_loop(depth, c, self.free.pop())
            return
        head, cond, end = self.new('for_body'), self.new('for_next'), self.new('endfor')
        n = r.randrange(1, 5)
        kind = r.randrange(5)
        reg = r.choice('AAAXY')
        cp = {'A': 'CMP', 'X': 'CPX', 'Y': 'CPY'}[reg]
        start = r.choice([0, 0, 1])
        self.op(f'LDA #${n if kind == 3 else start:02X}', f'STA {c}')
        first = r.choice(['', '', f'LDY {c}', f'LDX {c}', f'LDA {c}', 'TAY', 'LDY #$00', 'LDA #$01', f'LDA {r.choice(BYTES)}'])
        # an offset that is loaded at the beginning of the loop and moved at its end
        walker = self.free.pop() if self.free and r.random() < 0.35 else None
        if walker:
            self.op(f'LDA #${r.choice([0, 0, 2, 16]):02X}', f'STA {walker}')
            if r.random() < 0.5:
                self.op(f'LDA #${n if kind == 3 else start:02X}')

        def body():
            self.active.append(c)
            if first:
                self.op(first)
            if walker:
                x = r.choice('YYX')
                self.op(f'LD{x} {walker}', *r.choice([[], ['LDA #$00']]), r.choice([f'STA _ARR,{x}', f'LDA _ARR,{x}', f'ADC _ARR,{x}']),
                        *r.choice([[], [f'STA _ARR+1,{x}']]))
            self.block(depth if not walker or r.random() < 0.4 else 0, (cond, end))
            if walker:
                up = r.random() < 0.7
                self.op(f'LDA {walker}', 'CLC' if up else 'SEC', f'{"ADC" if up else "SBC"} #${r.choice([1, 2, 2, 4, 5, 8, 12]):02X}', f'STA {walker}')
            self.active.pop()
        if kind == 2:                       # the condition at the beginning
            self.code.append(cond + ':')
            self.op(f'LD{reg} {c}', f'{cp} #${n:02X}', f'BCS {end}', *(['INC ' + c] * (early := r.randrange(2))))
            body()
            if not early:
                # CONTINUE would skip the step: the loop is left through `end` only
                self.code = [ln for ln in self.code]
                self.op(f'INC {c}')
            self.op(f'JMP {cond}')
        else:
            if kind == 1:                   # entered at the condition
                self.op(f'JMP {cond}')
            self.code.append(head + ':')
            body()
            if kind != 1:
                self.code.append(cond + ':')
            if kind == 3:
                self.op(f'DEC {c}', *r.choice([[], [f'LD{reg} {c}']]), f'BNE {head}')
            else:
                self.op(f'INC {c}')
                if kind == 1:
                    self.code.append(cond + ':')
                if reg == 'A' and r.random() < 0.3:         # the test changes what it has loaded
                    self.op(f'LDA {c}', 'ORA #$40', f'CMP #${n + 0x40:02X}', f'BCC {head}')
                else:
                    self.op(f'LD{reg} {c}', f'{cp} #${n:02X}', f'BCC {head}')
        self.code.append(end + ':')

    # A counter of two bytes that passes the end of a page: $FE, $FF, $100, $101.
    def word_loop(self, depth, c, d):
        r = self.r
        head, cond, end, carry = self.new('for_body'), self.new('for_next'), self.new('endfor'), self.new('INC_WORD')
        low, high = r.choice('AAXY'), r.choice('AAXY')
        cp = {'A': 'CMP', 'X': 'CPX', 'Y': 'CPY'}
        self.op('LDA #$FE', f'STA {c}', 'LDA #$00', f'STA {d}')
        self.code.append(head + ':')
        self.active += [c, d]
        if r.randrange(2):
            self.op(r.choice([f'LDY {c}', f'LDX {c}', f'LDA {c}', 'LDA #$01']))
        self.block(depth, (cond, end))
        self.active = self.active[:-2]
        self.code.append(cond + ':')
        self.op(f'INC {c}', f'BNE {carry}', f'INC {d}')
        self.code.append(carry + ':')
        self.op(f'LD{low} {c}', f'{cp[low]} #${r.randrange(3):02X}', f'BNE {head}',
                f'LD{high} {d}', f'{cp[high]} #$01', f'BNE {head}')
        self.code.append(end + ':')

    def routine(self, name):
        r = self.r
        self.code.append(name + ':')
        start = len(self.code)
        save = r.choice(['', '', 'A', 'AX', 'AY', 'AXY', 'X', 'Y'])
        if save:
            self.op('PHA')
            for x in save.replace('A', ''):
                self.op(f'T{x}A', 'PHA')
        for _ in range(r.randrange(1, 3)):
            self.block(r.randrange(0, 3))
            if not save and r.random() < 0.25:          # return in the middle
                skip = self.new('else')
                self.test()
                self.branch(skip)
                self.op('RTS')
                self.code.append(skip + ':')
        if save:
            for x in reversed(save.replace('A', '')):
                self.op('PLA', f'TA{x}')
            self.op('PLA')
        if self.routines and r.random() < 0.2:
            self.op(f'JMP {r.choice(self.routines)}')
        else:
            self.op('RTS')
        if r.random() < 0.3:                            # the same routine written by the user
            self.code[start:] = ['; ASM_BLOCK_BEGIN', *(ln.lower() for ln in self.code[start:] if ln[0] != ';'), '; ASM_BLOCK_END']
        elif r.random() < 0.2:                          # a block in the middle
            at = r.choice([i for i in range(start, len(self.code) + 1)
                           if self.code[:i].count('; ASM_BLOCK_BEGIN') == self.code[:i].count('; ASM_BLOCK_END')])
            self.code[at:at] = ['; ASM_BLOCK_BEGIN', *r.choice(BLOCKS), '; ASM_BLOCK_END']
        self.routines.append(name)

    def program(self):
        self.op('JSR _MAIN', 'JMP *')
        for i in range(self.r.randrange(0, 5)):
            self.routine(f'_F{i}')
        self.code.append('_MAIN:')
        for _ in range(self.r.randrange(1, 4)):
            self.block(3)
        self.op('RTS')
        return self.code


# Parse the lines once: list of (op, mode, value) and the labels.
def assemble(lines):
    prog, labels, scope = [], {}, 0
    for line in lines:
        code = line.split(';')[0].strip()
        if not code:
            continue
        if code.endswith(':'):
            scope += code[0] == '@'             # the names @x repeat
            labels[code[:-1].upper() + (str(scope) if code[0] == '@' else '')] = len(prog)
            continue
        op, _, operand = code.partition(' ')
        operand = operand.strip().upper() + (str(scope) if '@' in operand else '')
        prog.append((op.upper(), operand))
    result = []
    for op, o in prog:
        if not o or o == 'A':
            result.append((op, 'imp', 0))
        elif op in ('JMP', 'BRA', 'JSR') or op in BRANCH:
            result.append((op, 'rel', -1 if o == '*' else labels[o]))
        elif o[:2] in ('#<', '#>'):
            result.append((op, 'imm', ADDR[o[2:]] >> (8 if o[1] == '>' else 0) & 255))
        elif o[0] == '#':
            result.append((op, 'imm', int(o[1:].replace('$', '0x'), 0)))
        else:
            mode, name = 'abs', o
            if o.endswith('),Y'):
                mode, name = 'indy', o[1:-3]
            elif o[0] == '(':
                mode, name = 'ind', o[1:-1]
            elif o.endswith((',X', ',Y')):
                mode, name = 'abs' + o[-1].lower(), o[:-2]
            base, _, off = name.partition('+')
            result.append((op, mode, ADDR[base] + int(off or 0)))
    return result


BRANCH = {'BEQ': ('z', 1), 'BNE': ('z', 0), 'BCC': ('c', 0), 'BCS': ('c', 1), 'BMI': ('n', 1), 'BPL': ('n', 0),
          'BVC': ('v', 0), 'BVS': ('v', 1)}


# Run; returns (final memory, accesses to _VOL) or None when the limit is exceeded.
def run(lines, seed):
    prog = assemble(lines)
    rnd = random.Random(seed + 1)
    mem = {a: rnd.choice([0, 1, 2, 5, 0x80, 0xFF, rnd.randrange(256)]) for a in [*range(0x80, 0xA0), *range(0x2000, 0x2100), *range(0x3000, 0x3100)]}
    mem[0x88], mem[0x89], mem[0x8C], mem[0x8D] = 0, 0x30, 0x80, 0x30
    reg = {'A': 0x5A, 'X': 0x3C, 'Y': 0xC3}
    f = {'n': 0, 'z': 0, 'c': 0, 'v': 0}
    stack, trace, pc, steps = [], [], 0, 0
    vol = ADDR['_VOL']

    def nz(v):
        f['n'], f['z'] = v >> 7, int(v == 0)
        return v
    while pc >= 0:
        steps += 1
        if steps > LIMIT:
            return None
        op, mode, arg = prog[pc]
        pc += 1
        if op in BRANCH:
            flag, want = BRANCH[op]
            if f[flag] == want:
                pc = arg
            continue
        if op in ('JMP', 'BRA'):
            pc = arg
            continue
        if op == 'JSR':
            stack.append(('ret', pc))
            pc = arg
            continue
        if op == 'RTS':
            kind, pc = stack.pop()
            assert kind == 'ret'
            continue
        addr: typing.Any = None             # None: the instruction has no address
        if mode == 'abs':
            addr = arg
        elif mode in ('absx', 'absy'):
            addr = arg + reg[mode[-1].upper()]
        elif mode in ('ind', 'indy'):
            addr = (mem[arg] | mem[arg + 1] << 8) + (reg['Y'] if mode == 'indy' else 0)
        if addr == vol:
            trace.append((op[:2], steps if False else 0))
            if op not in ('STA', 'STX', 'STY', 'STZ'):
                mem[vol] = (mem[vol] * 5 + 1) & 255         # it changes by itself
        val = arg if mode == 'imm' else mem[addr] if addr is not None and not op.startswith('ST') else 0
        if op in ('LDA', 'LDX', 'LDY'):
            reg[op[2]] = nz(val)
        elif op in ('STA', 'STX', 'STY', 'STZ'):
            mem[addr] = reg.get(op[2], 0) if op != 'STZ' else 0
            if addr == vol:
                trace.append(mem[addr])
        elif op in ('TAX', 'TAY', 'TXA', 'TYA'):
            reg[op[2]] = nz(reg[op[1]])
        elif op in ('INX', 'INY', 'INA'):
            reg[op[2]] = nz(reg[op[2]] + 1 & 255)
        elif op in ('DEX', 'DEY', 'DEA'):
            reg[op[2]] = nz(reg[op[2]] - 1 & 255)
        elif op == 'INC':
            mem[addr] = nz(val + 1 & 255)
        elif op == 'DEC':
            mem[addr] = nz(val - 1 & 255)
        elif op in ('ASL', 'LSR', 'ROL', 'ROR'):
            v = reg['A'] if addr is None else val
            carry = f['c']
            if op in ('ASL', 'ROL'):
                f['c'], v = v >> 7, (v << 1 | (carry if op == 'ROL' else 0)) & 255
            else:
                f['c'], v = v & 1, v >> 1 | (carry << 7 if op == 'ROR' else 0)
            nz(v)
            if addr is None:
                reg['A'] = v
            else:
                mem[addr] = v
        elif op in ('ADC', 'SBC'):
            other = val if op == 'ADC' else 255 - val
            v = reg['A'] + other + f['c']
            f['c'], f['v'] = v >> 8, (reg['A'] ^ v) & (other ^ v) & 0x80 and 1
            reg['A'] = nz(v & 255)
        elif op == 'AND':
            reg['A'] = nz(reg['A'] & val)
        elif op == 'ORA':
            reg['A'] = nz(reg['A'] | val)
        elif op == 'EOR':
            reg['A'] = nz(reg['A'] ^ val)
        elif op in ('CMP', 'CPX', 'CPY'):
            v = reg[{'CMP': 'A', 'CPX': 'X', 'CPY': 'Y'}[op]]
            f['c'] = int(v >= val)
            nz(v - val & 255)
        elif op == 'CLC':
            f['c'] = 0
        elif op == 'SEC':
            f['c'] = 1
        elif op in ('PHA', 'PHX', 'PHY'):
            stack.append(reg[op[2]])
        elif op in ('PLA', 'PLX', 'PLY'):
            v = stack.pop()
            assert isinstance(v, int)
            reg[op[2]] = nz(v)
        else:
            raise ValueError(op)
    return mem, trace, steps


# The optimised program.
# The program optimised by the regopt of this process (main() chooses the compiler, the measuring tools load their own).
def optimise(gen, code):
    import regopt
    return regopt.optimize_registers(code, is_65c02=gen.c02, volatile_labels={'_VOL'}, procedures={'_MAIN'})


def check(seed):
    gen = Gen(seed)
    code = gen.program()
    try:
        before = run(code, seed)
    except KeyError:                    # an ASM block has changed Y in front of (_Q),Y
        before = None
    if before is None:
        return seed, 'skip', 0, 0
    try:
        after = run(optimise(gen, code), seed)
    except Exception as e:                                           # noqa: BLE001
        return seed, f'error {type(e).__name__}: {e}', 0, 0
    if after is None:
        return seed, 'does not end', 0, 0
    if before[:2] != after[:2]:
        diff = [f'{a:04X}: {v:02X} -> {after[0][a]:02X}' for a, v in before[0].items() if after[0][a] != v]
        return seed, f'differs {diff[:6]} {"trace" if before[1] != after[1] else ""}', 0, 0
    return seed, 'ok', before[2], after[2]


# Leave out lines while the two versions still differ.
def reduce(seed):
    gen = Gen(seed)
    code = gen.program()

    def differs(lines):
        try:
            a = run(lines, seed)
        except Exception:                                            # noqa: BLE001
            return False
        if a is None:
            return False
        try:
            b = run(optimise(gen, lines), seed)
        except Exception:                                            # noqa: BLE001
            return True
        return b is None or a[:2] != b[:2]
    size = len(code) // 2
    while size:
        i = 0
        while i < len(code):
            shorter = code[:i] + code[i + size:]
            if differs(shorter):
                code = shorter
            else:
                i += size
        size = size // 2 if size > 1 else (1 if any(differs(code[:i] + code[i + 1:]) for i in range(len(code))) else 0)
    return gen, code


def main():
    args = [a for a in sys.argv[1:] if a not in ('--show', '--reduce')]
    sys.path.insert(0, os.path.abspath(next((a for a in args if not a.isdigit()), REPO)))
    if '--reduce' in sys.argv:
        gen, code = reduce(int(args[0]))
        print('65C02' if gen.c02 else '6502', *code, '--------', *optimise(gen, code), sep='\n')
        return 0
    if '--show' in sys.argv:
        gen = Gen(int(args[0]))
        code = gen.program()
        print('65C02' if gen.c02 else '6502', *code, '--------', *optimise(gen, code), sep='\n')
        print(check(int(args[0])))
        return 0
    first, count = (int(a) for a in ([a for a in args if a.isdigit()] + ['0', '3000'][len([a for a in args if a.isdigit()]):]))
    tally, steps, bad = {}, [0, 0], 0
    with multiprocessing.Pool() as pool:
        for seed, verdict, a, b in pool.imap_unordered(check, range(first, first + count), 20):
            key = verdict.split()[0]
            tally[key] = tally.get(key, 0) + 1
            steps[0] += a
            steps[1] += b
            if key not in ('ok', 'skip'):
                bad += 1
                if bad <= 12:
                    print(f'seed {seed}: {verdict}')
    print(tally, f'instructions executed: {steps[0]} -> {steps[1]} ({100 * (steps[1] - steps[0]) / max(steps[0], 1):+.1f} %)')
    return bad > 0


if __name__ == '__main__':
    sys.exit(main())
