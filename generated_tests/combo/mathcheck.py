#!/usr/bin/env python3
"""Value matrix of the arithmetic routines: every operator x operand widths x target width with
limit values of both operands (0, 1, 127, 128, 129, 255, 256, 32767 ... and some ordinary ones).

combo.py checks many expression shapes with a few values, this tool few shapes with many values
(it found DIV16_8 / MOD16_8 wrong for divisors above 128).
usage: mathcheck.py [filter-substring]      (filter on "BWL_div" = left, right, target, operator)
"""
import concurrent.futures as cf, itertools, os, re, subprocess, sys
from combo import ROOT, OUT, run

TN = {'B': 'byte', 'W': 'word', 'L': 'long'}
WID = {'B': 1, 'W': 2, 'L': 4}
VAL = {'B': [0, 1, 2, 3, 7, 10, 100, 127, 128, 129, 200, 251, 255],
       'W': [0, 1, 3, 10, 127, 128, 255, 256, 257, 1000, 32767, 32768, 32769, 60001, 65436, 65535],
       'L': [0, 1, 3, 255, 256, 1000, 65535, 65536, 65537, 100000, 0x1000000, 0x7FFFFFFF, 0x80000000, 0x80000001, 0xFEDCBA98, 0xFFFFFFFF]}
OPS = {'add': '+', 'sub': '-', 'mul': '*', 'div': '/', 'mod': '%', 'and': '&', 'or': '|', 'xor': '^', 'shl': '<<', 'shr': '>>',
       'eq': '==', 'lt': '<', 'le': '<=', 'gt': '>', 'ge': '>='}
SHIFTS = [0, 1, 2, 4, 7, 8, 9, 15, 16, 17, 24, 31]


def model(op, a, b, w, t):
    """Result of a op b computed in w bytes, stored in t bytes."""
    m = (1 << (8 * w)) - 1
    f = {'+': lambda: a + b, '-': lambda: a - b, '*': lambda: a * b, '/': lambda: a // b, '%': lambda: a % b, '&': lambda: a & b,
         '|': lambda: a | b, '^': lambda: a ^ b, '<<': lambda: a << b, '>>': lambda: a >> b, '==': lambda: a == b, '<': lambda: a < b,
         '<=': lambda: a <= b, '>': lambda: a > b, '>=': lambda: a >= b}
    return int(f[op]()) & m & ((1 << (8 * t)) - 1)


def case(lt, rt, tt, name):
    """Write one program; returns (name, pairs, expected)."""
    op = OPS[name]
    shift, relation = name in ('shl', 'shr'), name in ('eq', 'lt', 'le', 'gt', 'ge')
    left, right = VAL[lt], SHIFTS if shift else [v for v in VAL[rt] if v or name not in ('div', 'mod')]
    pairs = list(itertools.product(left, right))
    w = max(WID[lt], WID[rt]) if relation else max(WID[lt], WID[rt], WID[tt])
    exp = [model(op, a, b, w, WID[tt]) for a, b in pairs]
    base = f"mc_{lt}{rt}{tt}_{name}"
    src = [f"{TN[lt]} a[{len(left)}] = {{{', '.join(map(str, left))}}}", f"{TN[rt]} b[{len(right)}] = {{{', '.join(map(str, right))}}}",
           f"{TN[tt]} r[{len(pairs)}] @$9C40", "word k = 0", "proc main()", "    byte i", "    byte j", f"    {TN[lt]} x", f"    {TN[rt]} y",
           f"    for i = 0 to {len(left)}", "        x = a[i]", f"        for j = 0 to {len(right)}", "            y = b[j]",
           f"            r[k] = x {op} y", "            k = k + 1", "        end", "    end", "end"]
    open(os.path.join(OUT, base + '.zap'), 'w').write('\n'.join(src) + '\n')
    open(os.path.join(OUT, base + '.json'), 'w').write(
        '{"max_cycles": 9000000, "verbose": false, "dump_memory": ["0x9C40-0x%04X"]}' % (0x9C40 + len(pairs) * WID[tt] - 1))
    return base, pairs, exp


def main():
    flt = next((a for a in sys.argv[1:] if not a.startswith('-')), '')
    os.makedirs(OUT, exist_ok=True)
    cases = []
    for lt, rt, tt, name in itertools.product('BWL', 'BWL', 'BWL', OPS):
        if flt in f"{lt}{rt}{tt}_{name}" and not (name in ('shl', 'shr') and rt != 'B'):
            cases.append((case(lt, rt, tt, name), WID[tt]))
    total, bad, errors = 0, 0, 0
    with cf.ThreadPoolExecutor(os.cpu_count()) as pool:
        jobs = {pool.submit(run, c[0], v): (c, tw, v) for c, tw in cases for v in ('', '-6502', '-O1', '-6502 -O1')}
        for fut in cf.as_completed(jobs):
            (base, pairs, exp), tw, v = jobs[fut]
            mem = fut.result()
            if isinstance(mem, str):
                errors += 1
                print("ERR", base, v, mem[:150])
                continue
            wrong = []
            for k, (a, b) in enumerate(pairs):
                total += 1
                got = int.from_bytes(bytes(mem.get(0x9C40 + k * tw + i, 0) for i in range(tw)), 'little')
                if got != exp[k]:
                    wrong.append(f"{a}, {b}: {got} (expected {exp[k]})")
            if wrong:
                bad += len(wrong)
                print(f"{base} [{v or 'default'}] {len(wrong)} wrong, e.g. {'; '.join(wrong[:3])}")
    print(f"checked {total} results, {bad} wrong, {errors} build errors")
    if bad or errors:
        sys.exit(1)


if __name__ == '__main__':
    main()
