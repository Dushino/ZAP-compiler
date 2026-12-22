#!/usr/bin/env python3
"""memcpy / memset of lib/string.zap against a model in Python: copies forward and backward, overlapping
and not, lengths around 0, 255, 256, 512, and fills, at many offsets.  Each case starts from the same
pattern in a buffer of 1 KB and leaves a checksum of the whole buffer.  All 4 compiler variants.
usage: memcheck.py [seed]
"""
import os, random, subprocess, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'combo'))
from combo import run

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, 'generated_tests', 'memblock', 'out')
SIZE = 1024
LENGTHS = [0, 1, 2, 3, 39, 40, 127, 128, 129, 151, 152, 253, 254, 255, 256, 257, 258, 300, 511, 512, 513, 600, 767, 768, 920]


def pattern():
    return [(i * 7 + 3) & 0xFF for i in range(SIZE)]


def checksum(buf):
    c = 0
    for b in buf:
        c = ((c << 1) & 0xFFFF | c >> 15) ^ b
    return c


def cases(seed):
    rnd = random.Random(seed)
    out = []
    for n in LENGTHS:
        for _ in range(3):
            room = SIZE - n
            d, s = rnd.randint(0, room), rnd.randint(0, room)
            if rnd.random() < 0.5 and room > 0:            # overlapping, both directions
                gap = rnd.choice([1, 2, 40, 255, 256, 257, rnd.randint(1, max(1, n))])
                lo = rnd.randint(0, max(0, room - gap))
                d, s = (lo, lo + gap) if rnd.random() < 0.5 else (lo + gap, lo)
                if max(d, s) > room:
                    d, s = min(d, room), min(s, room)
            out.append(('cpy', d, s, n))
        out.append(('set', rnd.randint(0, SIZE - n), rnd.randint(0, 255), n))
    return out


def model(case):
    buf = pattern()
    op, d, x, n = case
    if op == 'cpy':
        buf[d:d + n] = buf[x:x + n]                         # memmove semantics
    else:
        buf[d:d + n] = [x] * n
    return checksum(buf)


def program(cs):
    L = [f'.include "{ROOT}/lib/string.zap"', f'byte buf[{SIZE}] @ $8000', f'word res[{len(cs)}] @ $9C40',
         'proc init()', '    word i', f'    for i = 0 to {SIZE}', '        buf[i] = LOW(i * 7 + 3)', '    end', 'end',
         'func word sum()', '    word i', '    word c = 0', f'    for i = 0 to {SIZE}',
         '        c = (c << 1 | c >> 15) ^ buf[i]', '    end', '    return c', 'end', 'proc main()']
    for k, (op, d, x, n) in enumerate(cs):
        L.append('    init()')
        L.append(f'    memcpy(@buf + {d}, @buf + {x}, {n})' if op == 'cpy' else f'    memset(@buf + {d}, {x}, {n})')
        L.append(f'    res[{k}] = sum()')
    L.append('end')
    return '\n'.join(L) + '\n'


def main():
    seed = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    cs = cases(seed)
    os.makedirs(OUT, exist_ok=True)
    name = f'mem_{seed}'
    base = os.path.join(OUT, name)
    open(base + '.zap', 'w').write(program(cs))
    with open(base + '.json', 'w') as fh:
        fh.write('{"max_cycles": 200000000, "verbose": false, "dump_memory": ["0x9C40-0x%04X"]}' % (0x9C40 + 2 * len(cs) - 1))
    import combo
    combo.OUT = OUT
    fails, ok = [], 0
    for v in ('', '-6502', '-O1', '-6502 -O1'):
        mem = run(name, v)
        if isinstance(mem, str):
            fails.append(f'{v or "def"}: {mem}')
            continue
        for k, c in enumerate(cs):
            got = mem.get(0x9C40 + 2 * k, 0) | mem.get(0x9C41 + 2 * k, 0) << 8
            if got != model(c):
                fails.append(f'{v or "def"} {c}: {got:04X} expected {model(c):04X}')
            else:
                ok += 1
    import collections
    print(collections.Counter(f.split(':')[0].split(' (')[0] for f in fails))
    for f in fails[:30]:
        print('FAIL', f)
    print(f'{len(cs)} cases, {ok} results ok, {len(fails)} failures')
    if fails:
        sys.exit(1)


if __name__ == '__main__':
    main()
