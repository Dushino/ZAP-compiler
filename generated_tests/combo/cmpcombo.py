#!/usr/bin/env python3
"""Comparison matrix: kind of the left side x operator x constant (limits of bytes and words,
multiples of 256) x values around it x use (if, value, while, both orders), also with a variable on
the right, and 0 as `high(byte)`, whose bytes are constants in the code although it is not folded.
Results are computed in Python.

usage: cmpcombo.py [filter] [compiler-dir]        (filter on "kind op constant use")
"""
import concurrent.futures as cf, operator, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
ROOT = os.path.abspath(sys.argv[2]) if len(sys.argv) > 2 else REPO
OUT = os.path.join(HERE, 'out')
VARIANTS = ['', '-6502', '-O1', '-6502 -O1']
OPS = {'==': operator.eq, '!=': operator.ne, '<': operator.lt, '<=': operator.le, '>': operator.gt, '>=': operator.ge}
SWAP = {'==': '==', '!=': '!=', '<': '>', '<=': '>=', '>': '<', '>=': '<='}
CONSTS = [0, 1, 2, 127, 128, 255, 256, 257, 511, 512, 513, 0x1000, 0x7FFF, 0x8000, 0xFF00, 0xFFFF,
          0x10000, 0x10001, 0x12300, 0x80000000, 0xFFFF0000, 0xFFFFFF00, 0xFFFFFFFF]
TYPES = {'b': 'byte', 'w': 'word', 'l': 'long'}
WIDTH = {'b': 1, 'w': 2, 'l': 4}
# kind of the left side: (text, statement that gives it the value of x)
KINDS = {'var': ('x', ''), 'global': ('g', 'g = x'), 'element': ('a[i]', 'a[i] = x'), 'big': ('e[w0]', 'e[w0] = x'),
         'field': ('s.f', 's.f = x'), 'deref': ('p^', 'g = x'), 'sum': ('(x + z)', ''), 'call': ('fn(x)', '')}
USES = ['if', 'value', 'while', 'swapped', 'variable', 'not', 'high', 'swapped-high']      # the last two: only for 0


# Values around a constant that fit into the type.
def values(t, c):
    top = (1 << 8 * WIDTH[t]) - 1
    near = [c - 257, c - 256, c - 255, c - 1, c, c + 1, c + 255, c + 256, c + 257, 0, 1, 255, top]
    return sorted({v for v in near if 0 <= v <= top})[:16]


def program(t, kind, use, cases):
    ty = TYPES[t]
    text, setup = KINDS[kind]
    lines = [f'word r[{len(cases)}] @$9000', 'struct S_T', f'    {ty} f', 'end', f'{ty} g', f'{ty} a[5]', f'{ty} e[300]', 'S_T s',
             f'{ty} ^p = @g', f'func {ty} fn({ty} q)', '    return q', 'end']
    for n, (op, c, vals) in enumerate(cases):
        lines += [f'const {ty} v{n}[{len(vals)}] = {{{", ".join(map(str, vals))}}}',
                  f'proc t{n}()', f'    {ty} x', f'    {ty} z = 0', '    word bits = 0', '    word mask = 1', '    word w0 = 280',
                  f'    byte i = 3', '    byte k', '    byte y', f'    {"long" if c > 65535 else "word" if c > 255 else "byte"} m = {c}',
                  f'    for k = 0 to {len(vals)}', f'        x = v{n}[k]'] + ([f'        {setup}'] if setup else [])
        cond = f'{text} {op} {c}'
        if use == 'value':
            lines += [f'        y = {cond}', '        if y == 1', '            bits |= mask', '        end']
        elif use == 'while':
            lines += [f'        while {cond}', '            bits |= mask', '            break', '        end']
        else:
            cond = {'if': cond, 'swapped': f'{c} {SWAP[op]} {text}', 'variable': f'{text} {op} m', 'not': f'!({cond})',
                    'high': f'{text} {op} high(k)', 'swapped-high': f'high(k) {SWAP[op]} {text}'}[use]
            lines += [f'        if {cond}', '            bits |= mask', '        end']
        lines += ['        mask = mask << 1', '    end', f'    r[{n}] = bits', 'end']
    return '\n'.join(lines + ['proc main()'] + [f'    t{n}()' for n in range(len(cases))] + ['end', ''])


# Compile and run one batch in all variants; returns the wrong cases.
def check(job):
    t, kind, use, cases, number = job
    base = os.path.join(OUT, f'cmp_{number}')
    open(base + '.zap', 'w').write(program(t, kind, use, cases))
    end = 0x9000 + 2 * len(cases) - 1
    open(base + '.json', 'w').write(f'{{"max_cycles": 3000000, "verbose": false, "dump_memory": ["0x9000-0x{end:04X}"]}}')
    bad = []
    for v in VARIANTS:
        n, cpu = base + '_' + v.replace(' ', ''), '6502' if '6502' in v else '65c02'
        steps = [[sys.executable, ROOT + '/compiler.py', *v.split(), base + '.zap', '-o', n + '.s'],
                 ['ca65', '-I', 'lib', '-t', 'none', '--cpu', cpu, n + '.s', '-o', n + '.o'],
                 ['ca65', '-I', 'lib', '-t', 'none', '--cpu', cpu, 'lib/atari/exehdr.s', '-o', n + '_h.o'],
                 ['ld65', '-C', 'cfg/my_atari.cfg', n + '_h.o', n + '.o', '-o', n + '.com'],
                 ['6502_simulator', '--cpu', cpu, '--config', base + '.json', '--dump-file', n + '.txt', n + '.com']]
        for s in steps:
            c = subprocess.run(s, capture_output=True, text=True, cwd=REPO)
            if c.returncode and s[0] != '6502_simulator':
                return [f'{t} {kind} {use} [{v}]: {(c.stdout + c.stderr)[-300:]}'], len(cases)
        data = []
        for m in re.finditer(r'^([0-9A-F]{4}): (.*)$', open(n + '.txt').read(), re.M):
            data += [int(x, 16) for x in m[2].split()]
        for k, (op, c, vals) in enumerate(cases):
            want = sum(1 << b for b, x in enumerate(vals) if OPS[op](x, c) != (use == 'not'))
            got = data[2 * k] | data[2 * k + 1] << 8
            if got != want:
                wrong = [x for b, x in enumerate(vals) if (got ^ want) >> b & 1]
                bad.append(f'{t} {kind} {op} {c} {use} [{v}]: wrong for {wrong}')
    for f in os.listdir(OUT):
        if f.startswith(f'cmp_{number}_') or not bad and f.startswith(f'cmp_{number}.'):
            os.remove(os.path.join(OUT, f))
    return bad, len(cases)


def main():
    flt = sys.argv[1] if len(sys.argv) > 1 else ''
    os.makedirs(OUT, exist_ok=True)
    jobs = []
    for t in TYPES:
        for kind in KINDS:
            for use in USES:
                cases = [(op, c, values(t, c)) for c in (CONSTS if 'high' not in use else [0]) if c < 1 << 8 * WIDTH[t] for op in OPS
                         if flt in f'{t} {kind} {op} {c} {use}']
                for k in range(0, len(cases), 40):
                    jobs.append((t, kind, use, cases[k:k + 40], len(jobs)))
    total = wrong = 0
    with cf.ProcessPoolExecutor() as ex:
        for bad, n in ex.map(check, jobs):
            total += n
            wrong += len(bad)
            for line in bad[:6]:
                print(line, flush=True)
    print(f'checked {total} comparisons x {len(VARIANTS)} variants: {wrong} wrong')
    sys.exit(wrong > 0)


if __name__ == '__main__':
    main()
