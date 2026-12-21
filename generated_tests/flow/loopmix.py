#!/usr/bin/env python3
"""Every combination of three array elements in one statement of a loop: elements of different
sizes, with and without a pointer, need different index registers (codegen_loops.py,
CodeGen._place_operands).  The model, the arrays and the simulator come from loopfuzz.py.

usage: loopmix.py [first] [count] [compiler-dir]      (programs; 0 = all)
"""
import concurrent.futures as cf, itertools, os, sys

import loopfuzz as lf

# (ZAP, array, element bytes, distance in elements, offset of the field, width); # is the counter.
# In one page (label,X or label,Y): ws[#], wa[#], ta[#], la[#].  The used part of wa[# + 120],
# ta[# + 60] and la[# + 60] crosses a page and d is not known, so they need (pointer),Y.
ELEMENTS = [('ws[#]', 'ws', 2, 0, 0, 2), ('wa[#]', 'wa', 2, 0, 0, 2), ('wb[# + d]', 'wb', 2, 9, 0, 2),
            ('wa[# + 120]', 'wa', 2, 120, 0, 2), ('ta[#].y', 'ta', 4, 0, 1, 2), ('ta[# + 60].x', 'ta', 4, 60, 0, 1),
            ('ta[# + d].y', 'ta', 4, 9, 1, 2), ('la[#]', 'la', 4, 0, 0, 4), ('la[# + 60]', 'la', 4, 60, 0, 4),
            ('(pw + #)^', 'wa', 2, 0, 0, 2), ('sa[#].y', 'sa', 10, 0, 1, 2), ('ba[#]', 'ba', 1, 0, 0, 1)]
OPS = '+-^&|'
PER_PROGRAM = 8


# Python form of an element.
def model(e, var):
    return f"'{e[1]}', (v['{var}'] + {e[3]}) * {e[2]} + {e[4]}, {e[5]}"


# All loops: (counter, shape of the statement, three elements, operator).
def loops():
    n = 0
    for shape, var in itertools.product(('alu', 'copy', 'compare', 'update'), 'ib'):
        for d, a, b in itertools.product(ELEMENTS, repeat=3):
            if shape in ('copy', 'update') and b is not ELEMENTS[0]:
                continue
            n += 1
            yield var, shape, d, a, b, OPS[n % 5]


# One program: ZAP text and Python model.
def program(some):
    z, p = ['d = 9'], ["v['d'] = 9"]
    for name in ('wa', 'wb', 'ws', 'la', 'ba'):
        size = lf.ARRAYS[name][0]
        for at in (3, 4, 7, 12, 13):
            for far in (0, 120) if name == 'wa' else (0, 60) if name == 'la' else (0,):
                value = (at * 7919 + far + len(name + 'x') * 331 + ord(name[0]) * 77) & (0xFF if size == 1 else 0xFFFF)
                z.append(f'{name}[{at + far}] = {value}')
                p.append(f"st('{name}', {(at + far) * size}, {size}, {value})")
    for at in (4, 5, 12, 13, 21, 64, 72):
        x, y = at * 19 & 0xFF, at * 4999 & 0xFFFF       # a constant has to fit into its field
        for name, size in (('ta', 4), ('sa', 10)):
            z += [f'{name}[{at}].x = {x}', f'{name}[{at}].y = {y}']
            p += [f"st('{name}', {at * size}, 1, {x})", f"st('{name}', {at * size + 1}, 2, {y})"]
    for var, shape, d, a, b, op in some:
        dz, az, bz = (e[0].replace('#', var) for e in (d, a, b))
        dp, ap, bp = (model(e, var) for e in (d, a, b))
        z.append(f'for {var} = 3 to 14')
        p += [f"v['{var}'] = 3", f"while v['{var}'] < 14:"]
        if shape == 'alu':
            z.append(f'    {dz} = {az} {op} {bz}')
            p.append(f'    st({dp}, ld({ap}) {op} ld({bp}))')
        elif shape == 'copy':
            z.append(f'    {dz} = {az}')
            p.append(f'    st({dp}, ld({ap}))')
        elif shape == 'update':
            z.append(f'    {dz} {op}= {az}')
            p.append(f'    st({dp}, ld({dp}) {op} ld({ap}))')
        else:
            z += [f'    if {az} >= {bz}', f'        {dz} ^= 5', '    end']
            p += [f'    if ld({ap}) >= ld({bp}): st({dp}, ld({dp}) ^ 5)']
        z.append('end')
        p.append(f"    v['{var}'] += 1")
    head = lf.HEAD + 'proc main()\n    word i, j, k, n, s\n    byte b, c, d\n    base = @ba\n    pi = @gj\n    s = 0\n'
    return head + '\n'.join('    ' + x for x in z) + '\n    gs = s\nend\n', '\n'.join(p)


# Program n in all variants: 'ok' or the differences.
def check(n):
    some = list(loops())[n * PER_PROGRAM:(n + 1) * PER_PROGRAM]
    zap, py = program(some)
    want = lf.expected(py)
    if want is None:
        return n, 'the model rejects the program'
    base = os.path.join(lf.OUT, f'mix_{n}')
    with open(base + '.zap', 'w') as f:
        f.write(zap)
    errors = [e for e in (lf.run(base, o, want) for o in lf.VARIANTS) if e]
    for name in os.listdir(lf.OUT):
        if name.startswith(f'mix_{n}_') or not errors and name.startswith(f'mix_{n}.'):
            os.remove(os.path.join(lf.OUT, name))
    return n, '\n   '.join(errors) or 'ok'


def main():
    total = -(-len(list(loops())) // PER_PROGRAM)
    first = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    count = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    last = min(total, first + count) if count else total
    os.makedirs(lf.OUT, exist_ok=True)
    bad = 0
    with cf.ProcessPoolExecutor() as ex:
        for n, result in ex.map(check, range(first, last), chunksize=2):
            if result != 'ok':
                bad += 1
                print(f'{n}: {result}', flush=True)
    print(f'{last - first} programs with {PER_PROGRAM} loops, {bad} wrong')
    sys.exit(bad > 0)


if __name__ == '__main__':
    main()
