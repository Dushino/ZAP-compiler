#!/usr/bin/env python3
"""Programs interrupted at random places.  The main program is a random program of loopfuzz.py or
fixed arithmetic; the handler calls ZAP routines that multiply, divide, copy structs and walk
through arrays.  The results of the main program must be the same with and without interrupts, the
variables of the handler must be as if it had run alone, and every RTI must give back A, X and Y
(interrupts.py).  Three kinds of programs: handlers written in assembler that call ZAP procedures,
procedures with #INTERRUPT that call them, and procedures with #INTERRUPT that do the work themselves.

usage: irqfuzz.py [first-seed] [count] [compiler-dir]     a failing program stays in out/
"""
import concurrent.futures as cf, os, random, re, subprocess, sys, typing

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
ROOT = os.path.abspath(sys.argv[3]) if len(sys.argv) > 3 else REPO
sys.path.insert(0, HERE)
import loopfuzz                                                             # noqa: E402

OUT = os.path.join(HERE, 'out')
VARIANTS = ['', '-6502', '-O1', '-6502 -O1']
LIMIT = 900000          # instructions

HANDLER = '''struct IrqPoint
    byte a
    word b
    long c
end
word irq_count
long irq_sum
word irq_arr[20]
byte irq_big[300]
IrqPoint irq_p
IrqPoint irq_q[3]
word nmi_count
long nmi_sum

func long irq_mul(long x, word y)
    return x * y
end
func word irq_fun(word x, byte y)
    word res
    res = x * 3 + y
    return res / 2
end
proc irq_work()
    word i
    byte b
    long l = 70000
    irq_count += 1
    for i = 0 to 20
        irq_arr[i] = irq_arr[i] + i
    end
    i = irq_count & 255
    irq_big[i + 30] += 3
    b = i & 7
    l = irq_mul(l, b + 1) / 3
    irq_sum += l + irq_fun(i, b)
    irq_p.a = b
    irq_p.b += 5
    irq_p.c = irq_sum
    irq_q[b & 1] = irq_p
end
proc irq_handler() #keep #asm
    pha
    txa
    pha
    tya
    pha
    jsr _IRQ_WORK
    pla
    tay
    pla
    tax
    pla
    rti
end
proc nmi_work(byte n)
    long l
    byte k
    l = n * 1000
    for k = 0 to 3
        l = l * 3 + k
    end
    nmi_sum ^= l
    nmi_count += 1
end
proc nmi_handler() #keep
    asm
        pha
        txa
        pha
        tya
        pha
    end
    nmi_work(low(nmi_count))
    asm
        pla
        tay
        pla
        tax
        pla
        rti
    end
end
'''
# A handler that changes few registers and returns early.
TINY = '''word tiny_count
word tiny_sum
byte tiny_last
proc tiny_handler() #interrupt
    tiny_count += 1
    if low(tiny_count) & 1
        return
    end
    tiny_sum += 300
    if low(tiny_count) & 2
        tiny_last = low(tiny_sum)
        return
    end
end
'''


# Handlers of a program: 0 in assembler, 1 with #INTERRUPT and calls, 2 with #INTERRUPT alone.
def handlers(kind):
    if not kind:
        return HANDLER
    head, irq = HANDLER.split('proc irq_handler()')
    middle, nmi = irq.split('proc nmi_work(byte n)')
    work = nmi.split('proc nmi_handler()')[0]
    if kind == 1:
        return head + 'proc irq_handler() #interrupt\n    irq_work()\nend\nproc nmi_work(byte n)' + work + \
            'proc nmi_handler() #interrupt\n    nmi_work(low(nmi_count))\nend\n' + TINY
    return head.replace('proc irq_work()', 'proc irq_handler() #interrupt') + 'proc nmi_handler() #interrupt\n    byte n = low(nmi_count)' + \
        work + TINY


# Arithmetic with all temporaries, results in gs, gi, gj.
MATH = '''
proc heavy()
    word i
    word w = 5
    long a = 123456
    long b = 0
    byte c = 77
    S_T p
    S_T q
    for i = 1 to {n}
        a = a * 7 + i
        b = a / (i + 2)
        a = a - b % 1000
        w = w * i + (w / 3) % 7
        c = c * 3 / 2 + low(w)
        a ^= (b << 3) + (w - c)
        p.x = c
        p.y = w
        p.l = a + b * c
        q = p
        ss[i & 15] = q
        if a > b && w != 300 || (a + w) / 3 < b
            gs += c
        end
    end
    gs ^= loww(a) + highw(b)
    gi = w
    gj = c
end
'''


# Expected variables of the handlers after n interrupts, m NMIs and t calls of the tiny handler.
def handler_memory(n, m, t=None):
    arr, big, p, q, total = [0] * 20, [0] * 300, [0, 0, 0], [[0, 0, 0] for _ in range(3)], 0
    for count in range(1, n + 1):
        count &= 0xFFFF
        for i in range(20):
            arr[i] = arr[i] + i & 0xFFFF
        i = count & 255
        big[i + 30] = big[i + 30] + 3 & 255
        b = i & 7
        total = total + 70000 * (b + 1) // 3 + (i * 3 + b) // 2 & 0xFFFFFFFF
        p = [b, p[1] + 5 & 0xFFFF, total]
        q[b & 1] = list(p)
    nmi = 0
    for count in range(m):
        x = (count & 255) * 1000
        for k in range(3):
            x = x * 3 + k & 0xFFFFFFFF
        nmi ^= x

    def words(values, *sizes):
        return b''.join(v.to_bytes(s, 'little') for v, s in zip(values, sizes))
    tiny = {} if t is None else {'_TINY_COUNT': words([t & 0xFFFF], 2), '_TINY_SUM': words([t // 2 * 300 & 0xFFFF], 2),
                                 '_TINY_LAST': words([(t + 2) // 4 * 600 - 300 & 255 if t > 1 else 0], 1)}
    return tiny | {'_IRQ_COUNT': words([n & 0xFFFF], 2), '_IRQ_SUM': words([total], 4), '_IRQ_ARR': words(arr, *[2] * 20),
            '_IRQ_BIG': bytes(big), '_IRQ_P': words(p, 1, 2, 4), '_IRQ_Q': b''.join(words(x, 1, 2, 4) for x in q),
            '_NMI_COUNT': words([m & 0xFFFF], 2), '_NMI_SUM': words([nmi], 4)}


MODES = {}
for _ops, _mode in (
    ('A9LDA A2LDX A0LDY 69ADC E9SBC 29AND 09ORA 49EOR C9CMP E0CPX C0CPY 89BIT', 'imm'),
    ('A5LDA A6LDX A4LDY 85STA 86STX 84STY 64STZ 65ADC E5SBC 25AND 05ORA 45EOR C5CMP E4CPX C4CPY 24BIT E6INC C6DEC 06ASL 46LSR 26ROL 66ROR 04TSB 14TRB', 'zp'),
    ('B5LDA B4LDY 95STA 94STY 74STZ 75ADC F5SBC 35AND 15ORA 55EOR D5CMP F6INC D6DEC 16ASL 56LSR 36ROL 76ROR 34BIT', 'zpx'),
    ('B6LDX 96STX', 'zpy'),
    ('ADLDA AELDX ACLDY 8DSTA 8ESTX 8CSTY 9CSTZ 6DADC EDSBC 2DAND 0DORA 4DEOR CDCMP ECCPX CCCPY 2CBIT EEINC CEDEC 0EASL 4ELSR 2EROL 6EROR 0CTSB 1CTRB', 'abs'),
    ('BDLDA BCLDY 9DSTA 9ESTZ 7DADC FDSBC 3DAND 1DORA 5DEOR DDCMP FEINC DEDEC 1EASL 5ELSR 3EROL 7EROR 3CBIT', 'abx'),
    ('B9LDA BELDX 99STA 79ADC F9SBC 39AND 19ORA 59EOR D9CMP', 'aby'),
    ('A1LDA 81STA 61ADC E1SBC 21AND 01ORA 41EOR C1CMP', 'izx'),
    ('B1LDA 91STA 71ADC F1SBC 31AND 11ORA 51EOR D1CMP', 'izy'),
    ('B2LDA 92STA 72ADC F2SBC 32AND 12ORA 52EOR D2CMP', 'izp'),
    ('AATAX A8TAY 8ATXA 98TYA BATSX 9ATXS E8INX C8INY CADEX 88DEY 1AINA 3ADEA 0AASL 4ALSR 2AROL 6AROR 18CLC 38SEC D8CLD F8SED 58CLI 78SEI B8CLV EANOP 48PHA 68PLA 08PHP 28PLP DAPHX FAPLX 5APHY 7APLY 60RTS 40RTI 00BRK', 'imp'),
    ('4CJMP 20JSR', 'jmp'), ('6CJMP', 'jmi'),
    ('F0BEQ D0BNE 90BCC B0BCS 30BMI 10BPL 50BVC 70BVS 80BRA', 'rel'),
):
    for _x in _ops.split():
        MODES[int(_x[:2], 16)] = (_x[2:], _mode)
TAKEN = {'BEQ': ('z', 1), 'BNE': ('z', 0), 'BCC': ('c', 0), 'BCS': ('c', 1), 'BMI': ('n', 1), 'BPL': ('n', 0), 'BVC': ('v', 0), 'BVS': ('v', 1)}


# Run an Atari executable; gaps: random generator of the distances between interrupts, or None.
def emulate(image, start, vectors=(), rnd=None, often=60):
    """Returns (memory, number of interrupts per vector, instructions) or None when it does not end.
    often: the largest distance of two interrupts of the main program.  The handler 1 (NMI) sometimes
    interrupts the handler 0 (IRQ)."""
    mem = bytearray(image)
    a = x = y = 0
    sp, pc = 0xFF, start
    f = {'n': 0, 'v': 0, 'z': 0, 'c': 0, 'i': 0, 'd': 0}
    counts = [0] * len(vectors)
    nested: list = []
    registers: list = []                    # A, X, Y when the interrupts came
    wait = rnd.randrange(1, often) if rnd else 0

    def push(v):
        nonlocal sp
        mem[0x100 + sp] = v
        sp = sp - 1 & 255

    def pull():
        nonlocal sp
        sp = sp + 1 & 255
        return mem[0x100 + sp]

    def status():
        return f['n'] << 7 | f['v'] << 6 | 0x20 | f['d'] << 3 | f['i'] << 2 | f['z'] << 1 | f['c']

    def restore(v):
        f.update(n=v >> 7, v=v >> 6 & 1, d=v >> 3 & 1, i=v >> 2 & 1, z=v >> 1 & 1, c=v & 1)

    for step in range(LIMIT * (4 if rnd else 1)):
        if rnd:
            n = None
            if not nested:
                wait -= 1
                if wait <= 0:
                    wait, n = rnd.randrange(1, often), rnd.randrange(len(vectors))
            elif nested == [0] and rnd.random() < 0.0004:
                n = 1
            if n is not None:
                nested.append(n)
                counts[n] += 1
                push(pc >> 8)
                push(pc & 255)
                push(status())
                f['i'] = 1
                registers.append((a, x, y))
                pc = vectors[n]
        op, mode = MODES[mem[pc]]
        at = pc
        pc += 1
        adr: typing.Any = None
        if mode == 'imm':
            adr, pc = pc, pc + 1
        elif mode == 'imp':
            pass
        elif mode == 'rel':
            d, pc = mem[pc], pc + 1
            if op == 'BRA' or f[TAKEN[op][0]] == TAKEN[op][1]:
                pc += d - 256 if d > 127 else d
            continue
        elif mode[0] == 'z':
            adr, pc = mem[pc] + (x if mode == 'zpx' else y if mode == 'zpy' else 0) & 255, pc + 1
        elif mode[0] == 'i':
            z, pc = mem[pc] + (x if mode == 'izx' else 0) & 255, pc + 1
            adr = (mem[z] | mem[z + 1 & 255] << 8) + (y if mode == 'izy' else 0) & 0xFFFF
        else:
            adr, pc = mem[pc] | mem[pc + 1] << 8, pc + 2
            adr = adr + (x if mode == 'abx' else y if mode == 'aby' else 0) & 0xFFFF
        if mode in ('jmp', 'jmi'):
            if op == 'JSR':
                push(pc - 1 >> 8)
                push(pc - 1 & 255)
            elif mode == 'jmi':
                adr = mem[adr] | mem[adr + 1] << 8
            elif adr == at and not nested:
                return mem, counts, step                # JMP *
            pc = adr
            continue
        r = None
        if op == 'LDA':
            r = a = mem[adr]
        elif op == 'LDX':
            r = x = mem[adr]
        elif op == 'LDY':
            r = y = mem[adr]
        elif op == 'STA':
            mem[adr] = a
        elif op == 'STX':
            mem[adr] = x
        elif op == 'STY':
            mem[adr] = y
        elif op == 'STZ':
            mem[adr] = 0
        elif op in ('ADC', 'SBC'):
            m = mem[adr] ^ (255 if op == 'SBC' else 0)
            s = a + m + f['c']
            f['v'], f['c'] = (a ^ s) & (m ^ s) & 0x80 and 1, s >> 8
            r = a = s & 255
        elif op in ('CMP', 'CPX', 'CPY'):
            s = (a if op == 'CMP' else x if op == 'CPX' else y) - mem[adr]
            f['c'], r = int(s >= 0), s & 255
        elif op == 'AND':
            r = a = a & mem[adr]
        elif op == 'ORA':
            r = a = a | mem[adr]
        elif op == 'EOR':
            r = a = a ^ mem[adr]
        elif op in ('INC', 'DEC'):
            r = mem[adr] = mem[adr] + (1 if op == 'INC' else -1) & 255
        elif op in ('INX', 'DEX'):
            r = x = x + (1 if op == 'INX' else -1) & 255
        elif op in ('INY', 'DEY'):
            r = y = y + (1 if op == 'INY' else -1) & 255
        elif op in ('INA', 'DEA'):
            r = a = a + (1 if op == 'INA' else -1) & 255
        elif op in ('ASL', 'LSR', 'ROL', 'ROR'):
            v, c = a if adr is None else mem[adr], f['c']
            if op in ('ASL', 'ROL'):
                f['c'], r = v >> 7, (v << 1 | (c if op == 'ROL' else 0)) & 255
            else:
                f['c'], r = v & 1, v >> 1 | (c << 7 if op == 'ROR' else 0)
            if adr is None:
                a = r
            else:
                mem[adr] = r
        elif op in ('TAX', 'TAY', 'TXA', 'TYA', 'TSX'):
            r = {'A': a, 'X': x, 'Y': y, 'S': sp}[op[1]]
            if op[2] == 'X':
                x = r
            elif op[2] == 'Y':
                y = r
            else:
                a = r
        elif op == 'TXS':
            sp = x
        elif op == 'BIT':
            m = mem[adr]
            f['z'] = int(a & m == 0)
            if mode != 'imm':
                f['n'], f['v'] = m >> 7, m >> 6 & 1
        elif op in ('TSB', 'TRB'):
            f['z'] = int(a & mem[adr] == 0)
            mem[adr] = mem[adr] | a if op == 'TSB' else mem[adr] & ~a & 255
        elif op in ('PHA', 'PHX', 'PHY'):
            push(a if op == 'PHA' else x if op == 'PHX' else y)
        elif op == 'PLA':
            r = a = pull()
        elif op == 'PLX':
            r = x = pull()
        elif op == 'PLY':
            r = y = pull()
        elif op == 'PHP':
            push(status() | 0x10)
        elif op == 'PLP':
            restore(pull())
        elif op == 'RTS':
            pc = (pull() | pull() << 8) + 1
        elif op == 'RTI':
            restore(pull())
            pc = pull() | pull() << 8
            nested.pop()
            if registers.pop() != (a, x, y):
                raise ValueError(f'RTI at {at:04X} with other registers')
        elif op[:2] in ('CL', 'SE') and op != 'CLV':
            f[op[2].lower()] = int(op[0] == 'S')
        elif op == 'CLV':
            f['v'] = 0
        elif op != 'NOP':
            raise ValueError(f'{op} at {at:04X}')
        if r is not None:
            f['n'], f['z'] = r >> 7, int(r == 0)
    return None


# emulate() for a program that may be damaged by the interrupts.
def run(*args):
    """None also when it executes an unknown instruction, uses the stack wrongly or when a handler
    changes a register."""
    try:
        return emulate(*args)
    except (KeyError, ValueError, IndexError):
        return None


# Memory image and start address of an Atari executable.
def load(path):
    data, mem = open(path, 'rb').read(), bytearray(65536)
    start = data[2] | data[3] << 8          # one segment; its end in the header includes the BSS
    mem[start:start + len(data) - 6] = data[6:]
    return mem, start


# Source of a program; its variables that must not depend on the interrupts.
def program(seed):
    code = handlers(seed // 3 % 3)
    if seed % 3 == 0:
        head, tail = loopfuzz.HEAD, ''
        text = head + code + MATH.format(n=random.Random(seed).randrange(3, 12)) + 'proc main()\n    heavy()\nend\n'
        return text, {'_SS': 200, '_GS': 2, '_GI': 2, '_GJ': 2}
    for attempt in range(60):
        zap, py = loopfuzz.Gen(seed * 100 + attempt).program()
        want = loopfuzz.expected(py)
        if want is not None:
            return zap.replace('proc main()', code + 'proc main()'), {n: len(d) for n, d in want.items()}
    return '', {}


# One program in all variants: 'ok', 'skip' or the first difference of every variant.
def check(seed):
    text, names = program(seed)
    if not text:
        return seed, 'skip', 0
    base, errors, total = os.path.join(OUT, f'irq_{seed}'), [], 0
    open(base + '.zap', 'w').write(text)
    for v in VARIANTS:
        n, cpu = base + '_' + v.replace(' ', ''), '6502' if '6502' in v else '65c02'

        def sh(*cmd):
            return subprocess.run(cmd, capture_output=True, text=True, cwd=REPO)

        keep = ['--keep-globals'] * (seed % 4 > 0)          # (without it the compiler leaves out what the program does not read)
        c = sh(sys.executable, ROOT + '/compiler.py', *v.split(), *keep, '-ZPSTART', '0x82', base + '.zap', '-o', n + '.s')
        if c.returncode:
            errors.append(f'[{v}] COMPILER: {(c.stdout + c.stderr)[-300:]}')
            continue
        for cmd in (['ca65', '-I', 'lib', '-t', 'none', '-g', '--cpu', cpu, n + '.s', '-o', n + '.o'],
                    ['ca65', '-I', 'lib', '-t', 'none', '--cpu', cpu, 'lib/atari/exehdr.s', '-o', n + '_h.o'],
                    ['ld65', '-C', 'cfg/my_atari.cfg', '-Ln', n + '.lbl', n + '_h.o', n + '.o', '-o', n + '.com']):
            c = sh(*cmd)
            if c.returncode:
                break
        if c.returncode:
            errors.append(f'[{v}] {c.stderr[-300:]}')
            continue
        labels = {m[2]: int(m[1], 16) for m in re.finditer(r'^al ([0-9A-F]+) \.(\S+)$', open(n + '.lbl').read(), re.M)}
        image, start = load(n + '.com')
        alone = emulate(image, start)
        if alone is None:
            errors.append(f'[{v}] does not end')
            continue
        for often in (alone[2] // 40, alone[2] // 100):     # about 80 and 200 interrupts
            result = run(image, start, [labels[h] for h in ('_IRQ_HANDLER', '_NMI_HANDLER', '_TINY_HANDLER') if h in labels], random.Random(seed), max(often, 3))
            if result is None:
                errors.append(f'[{v}] crashes, loses a register or does not end with interrupts')
                break
            mem, counts, _ = result
            total += sum(counts)
            want = {name: bytes(alone[0][labels[name]:labels[name] + size]) for name, size in names.items() if name in labels}
            want |= handler_memory(*counts)
            bad = next((f'{name}+{k} = {mem[labels[name] + k]}, expected {b}' for name, data in want.items()
                        for k, b in enumerate(data) if mem[labels[name] + k] != b), None)
            if bad:
                errors.append(f'[{v}] interrupts {counts}: {bad}')
                break
    for f in os.listdir(OUT):
        if f.startswith(f'irq_{seed}_') or not errors and f.startswith(f'irq_{seed}.'):
            os.remove(os.path.join(OUT, f))
    return seed, '\n   '.join(errors) or 'ok', total


def main():
    first = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    count = int(sys.argv[2]) if len(sys.argv) > 2 else 60
    os.makedirs(OUT, exist_ok=True)
    tally, interrupts = {'ok': 0, 'skip': 0, 'bad': 0}, 0
    with cf.ProcessPoolExecutor() as ex:
        for seed, result, n in ex.map(check, range(first, first + count)):
            tally[result if result in tally else 'bad'] += 1
            interrupts += n
            if result not in tally:
                print(f'{seed}: {result}', flush=True)
    print(f"{count} programs, {interrupts} interrupts: {tally['ok']} ok, {tally['skip']} skipped, {tally['bad']} wrong")
    sys.exit(tally['bad'] > 0)


if __name__ == '__main__':
    main()
