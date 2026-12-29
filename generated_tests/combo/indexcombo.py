#!/usr/bin/env python3
"""Index matrix: every form of an index x every place where the grammar has one x every use.

The index is a BYTE, WORD or LONG value (variable, constant part, arithmetic that needs the whole
width, call, element, field, data behind a pointer).  All forms have the same value, so the model is
simple: the element with this number must be read or changed, its neighbours must not change.
An index and the offset of a pointer must be BYTE or WORD (language reference, "Index type"): LONG
values are written with LOWW().
usage: indexcombo.py [--constants] [filter-substring]      (filter on "n|place|use|index")
--constants: other forms, with a constant that can be a part of the address
"""
import collections, concurrent.futures as cf, os, re, subprocess, sys
from combo import ROOT, OUT, run

M = 0xFFFFFFFF
SMALL, MID, LARGE = 13, 201, 299    # values of the index; MID: a BYTE index whose offset has a high byte
CONSTANTS = '--constants' in sys.argv


def variables(n):
    """name -> (type, initial value)."""
    v = {'b1': ('byte', 1), 'b200': ('byte', 200), 'b100': ('byte', 100), 'w1': ('word', 1), 'w2': ('word', 2), 'wi': ('word', n),
         'wm': ('word', n - 1), 'wx': ('word', n + 1), 'wa': ('word', 60000), 'wb': ('word', 30000), 'wc': ('word', n - 45000 + 65536 - 0 & 0xFFFF),
         'li': ('long', n), 'lh': ('long', 0x70000 + n), 'lhh': ('long', 0x70000), 'lm': ('long', n - 1), 'lx': ('long', n + 1), 'l1': ('long', 1),
         'l2': ('long', 2 * n), 'lr': ('long', 5000000 + n), 'lo': ('long', n & 0xF0), 'lp': ('long', n & ~0xF0), 'ly': ('long', n ^ 0x1234567),
         'lz': ('long', 0x1234567), 'ln': ('long', -n & M), 'lc': ('long', ~n & M), 'lt': ('long', n // 3), 'le': ('long', n % 3),
         'lg': ('long', n - 300 & M), 'lk': ('long', n - 45000 & M)}
    if n < 256:
        v.update(bi=('byte', n), bm=('byte', n - 1), bx=('byte', n + 1))
    if CONSTANTS:
        v.update(wq=('word', n + 3), wr=('word', n - 5), wd=('word', n // 2 - 1), vw3=('volatile word', n + 3), b3=('byte', 3))
        if n < 256:
            v.update(bq=('byte', n + 3), br=('byte', n - 5), bn=('byte', 255 - n), bd=('byte', n // 2 - 1), v3=('volatile byte', n + 3), v5=('volatile byte', n - 5))
    return v


def constant_forms(n):
    """The sum without its constants is negative, above 255 or above 65535, or it is a volatile variable, an element, a field, a call …"""
    f = ['wq - 3', 'wr + 5', 'vw3 - 3', 'cw[k1] - 1 + b1', f'wa + {n + 5536}', f'b200 * b200 + {n + 25536}', f'b1 - b200 + {n + 199}', '(wd + 1) * 2 + b1',
         '((wd + 3) << 1) - b3', 'fw(wq) - 3', 'rec.f - 3', 'rp^.f - 3', f'b200 + b100 + {n + 65236}', 'loww(lx) - 1']
    if n < 256:
        f += ['bq - 3', 'br + 5', 'v3 - 3', 'v5 + 5', 'cb[1] - 1 + b1', 'cb[k3] - 3', 'cb[3] - 3', 'fb(bq) - 3', 'low(wr) + 5', '(bd + 1) * 2 + b1', '((bd + 3) << 1) - b3',
              '((bm >> 1) - 2) * 2 + 5', '255 - bn', '(bq - 1) - 2', 'b200 + bm - 199', '(b200 + bm) - 200 + b1', '(bi & 255) + b1 - 1', 'bd * 2 + b3', 'b3 + bd * 2 + b200 - 200']
    else:
        f += [f'b200 + {n - 200}', f'b1 + {n - 1}', 'b200 + b100 + b3 - 4', f'low(wa) + {n - 96}']
    return f


def forms(n):
    """Index expressions with the value n (modulo 65536)."""
    if CONSTANTS:
        return constant_forms(n)
    f = ['wi', 'wm + 1', 'wx - w1', 'wm + b1', 'fw(wi)', 'cw[k1]', 'loww(lh)',
         'li', 'lh', 'lm + 1', '1 + lm', 'lx - 1', 'lx - l1', 'lm + b1', 'b1 + lm', 'lm + w1', 'w1 + lm', 'wm + l1', 'lh - lhh', 'lm + 5 - 4',
         'l2 / 2', 'l2 >> 1', 'l2 >> b1', 'l2 / w2', 'lr % 1000', 'lh & 1023', 'lo | lp', 'ly ^ lz', '-ln', '~lc', 'lt * 3 + le', 'li << 1 >> 1',
         'cl[1]', 'cl[k1]', 'cl[k1] + 0', 'fl(li)', 'fl(lm) + 1', 'b1 + fl(lm)', 'pl^', 'pl^ + l1 - 1', 'rec.l', 'rec.l + b1 - 1', 'rp^.l',
         '(wa + wb) / 2 + lk', 'lk + (wa + wb) / w2', 'lg + (b200 + b100)', 'lg + b200 + b100', 'lm + (b200 + b100) / b200']
    if n < 256:
        f += ['bi', 'bm + 1', 'bx - b1', 'fb(bi)', 'low(lh)', 'bm + l1', 'cb[k1]',
              'bx - 1', '4 + bm - 3', 'bm - 1 + 5 - 3', 'low(wi)', 'low(wx) - 1', 'cb[1]', '1 + cb[2] - 1']
    else:
        f += ['b200 + b100 - 1']
    return f


# An index for [ ] and the offset of a pointer.
def subscript(form):
    """LONG forms have a LONG variable (l..), element, field or function in them."""
    is_long = re.search(r'\b(l\w*|cl|fl|pl)\b', form) and not re.match(r'loww?\(', form)
    return f'loww({form})' if is_long else form


VALUE = {'b': lambda i: i * 7 + 3 & 0xFF, 'w': lambda i: i * 321 + 7 & 0xFFFF, 'l': lambda i: i * 70001 + 9}
TN = {'b': 'byte', 'w': 'word', 'l': 'long'}


def places(n):
    """text with {i} for the index -> (element type, text for the element number {k} with constant indices)."""
    p = {}
    for t in 'bwl':
        a = f's{t}' if n < 20 else f'g{t}'
        p[f'{a}[{{i}}]'] = (t, f'{a}[{{k}}]')
        if n < 20:
            p[f'g{t}[{{i}}]'] = (t, f'g{t}[{{k}}]')
        for x in (f'q{t}[{{i}}]', f'(q{t} + {{i}})^', f'({{i}} + q{t})^', f'(@g{t} + {{i}})^'):
            p[x] = (t, f'g{t}[{{k}}]')
        f = {'b': 'x', 'w': 'y', 'l': 'z'}[t]
        p[f'gr[{{i}}].{f}'] = p[f'rq[{{i}}].{f}'] = p[f'(rq + {{i}})^.{f}'] = (t, f'gr[{{k}}].{f}')
        p[f'h[1].p{t}[{{i}}]'] = (t, f'g{t}[{{k}}]')
    if n < 20:
        for x in ('rec.a[{i}]', 'rp^.a[{i}]'):
            p[x] = ('b', 'rec.a[{k}]')
        p['sr[{i}].y'] = ('w', 'sr[{k}].y')
        p['m[2][{i}]'], p['mw[{i}][3]'], p['mw[{i}][k3]'] = ('b', 'm[2][{k}]'), ('w', 'mw[{k}][3]'), ('w', 'mw[{k}][3]')
        p['pp[{i}]^'] = ('b', 'gb[{k}]')
    return p


# use -> statement(s) with {p}; the result of a load is in r, the new value is computed by the model
USES = {'load': ('r = {p}', None), 'add': ('r = {p} + 1', None), 'equal': ('if {p} == {v}', None), 'store': ('{p} = 5', lambda o: 5),
        'copy': ('{p} = v{t}', lambda o: 0x11223344), '+=': ('{p} += 3', lambda o: o + 3), 'address': ('x{t} = @{p}', None),
        'peek': ('r = peek(@gb + {i})', None), 'poke': ('poke(@gb + {i}, 99)', lambda o: 99)}


def cases(flt):
    """(n, place, use, index)"""
    out = []
    for n in (SMALL, MID, LARGE):
        for place, (t, _) in places(n).items():
            for use in USES:
                if use in ('peek', 'poke') and place != 'gb[{i}]':
                    continue
                if use == 'address' and '^' in place:
                    continue
                out += [(n, place, use, i) for i in forms(n)]
    return [c for c in out if flt in f'{c[0]}|{c[1]}|{c[2]}|{c[3]}']


def program(cs):
    """ZAP source and the line -> case map; all cases have the same n."""
    n = cs[0][0]
    P = places(n)
    L = ['struct R_T', '    byte x', '    word y', '    long z', '    byte pad[3]', 'end', 'struct RA', '    word f', '    byte a[20]', '    long l', 'end',
         'struct H_T', '    byte ^pb', '    word ^pw', '    long ^pl', 'end']
    L += [f'{t} {x} = {v}' for x, (t, v) in variables(n).items()]
    L += ['byte sb[20]', 'word sw[20]', 'long sl[20]', 'byte gb[600]', 'word gw[310]', 'long gl[310]', 'R_T gr[310]', 'R_T sr[20]', 'RA rec', 'RA ^rp',
          'H_T h[2]', 'R_T ^rq', 'byte ^qb', 'word ^qw', 'long ^ql', 'byte ^pp[20]', 'byte m[4][20]', 'word mw[20][6]', 'byte cb[4]', 'word cw[3]',
          'long cl[3]', 'long ^pl', 'byte ^xb', 'word ^xw', 'long ^xl', 'byte k1 = 1', 'byte k3 = 3', 'byte vb = $44', 'word vw = $3344', 'long vl = $11223344', 'word junk = 7',
          f'long res[{len(cs)}] @40000', f'byte ok[{len(cs)}] @{40000 + 4 * len(cs)}']
    for t in 'bwl':
        L += [f'func {TN[t]} f{t}({TN[t]} x)', '    byte k = 2', '    junk = (junk / 3) * (cb[k] + 1) + (junk << k)', '    return x', 'end']
    L += ['proc init()']
    for k in (n - 1, n, n + 1):         # everything else stays 0
        for t, arrays in (('b', ['gb[{k}]', 'gr[{k}].x']), ('w', ['gw[{k}]', 'gr[{k}].y']), ('l', ['gl[{k}]', 'gr[{k}].z'])):
            if n < 20:
                arrays += {'b': ['sb[{k}]', 'rec.a[{k}]', 'm[2][{k}]'], 'w': ['sw[{k}]', 'sr[{k}].y', 'mw[{k}][3]'], 'l': ['sl[{k}]']}[t]
            L += [f"    {x.replace('{k}', str(k))} = {VALUE[t](k)}" for x in arrays]
    L += ['    pp[%d] = @gb[%d]' % (n, n)] if n < 20 else []
    L += ['    qb = @gb', '    qw = @gw', '    ql = @gl', '    rq = @gr', '    rp = @rec', '    h[1].pb = @gb', '    h[1].pw = @gw', '    h[1].pl = @gl',
          '    pl = @li', '    rec.l = li', '    cw[1] = wi', '    cl[1] = li', f'    cb[1] = {n & 0xFF}', f'    cb[2] = {n & 0xFF}', f'    cb[3] = {n + 3 & 0xFF}', f'    rec.f = {n + 3}', 'end']
    lmap, main = {}, []
    for c, (_, place, use, index) in enumerate(cs):
        t, plain = P[place]
        q = lambda k: plain.replace('{k}', str(k))
        text = USES[use][0]
        for a, b in (('{p}', place), ('+ {i}', f'+ ({subscript(index)})'), ('({i} +', f'(({subscript(index)}) +'), ('{i}', subscript(index)), ('{t}', t), ('{v}', str(VALUE[t](n)))):
            text = text.replace(a, b)
        L += [f'proc t{c}()', '    long r = 0', f'    {text}']
        lmap[len(L)] = c
        if use == 'equal':
            L += ['        r = 1', '    end']
        if use == 'address':
            L += [f'    r = x{t}^']
        new = USES[use][1]
        L += [f'    res[{c}] = {q(n) if new else "r"}',
              f'    if {q(n - 1)} == {VALUE[t](n - 1)} && {q(n + 1)} == {VALUE[t](n + 1)}', f'        ok[{c}] = 1', '    else', f'        ok[{c}] = 2', '    end']
        if new:
            L += [f'    {q(n)} = {VALUE[t](n)}']
        L += ['end']
        main.append(f'    t{c}()')
    return '\n'.join(L + ['proc main()', '    init()'] + main + ['end']) + '\n', lmap


def model(c):
    """Expected result."""
    n, place, use, _ = c
    t = places(n)[place][0]
    old = VALUE[t](n)
    if use == 'equal':
        return 1
    if USES[use][1]:
        return USES[use][1](old) & (1 << 8 * {'b': 1, 'w': 2, 'l': 4}[t]) - 1
    return old + (use == 'add')


def build(args):
    """Compile (dropping rejected cases), run 4 variants; return failures, rejections, ok count."""
    name, cs = args
    base, rej = os.path.join(OUT, name), []
    while cs:
        src, lmap = program(cs)
        open(base + '.zap', 'w').write(src)
        r = subprocess.run([sys.executable, 'compiler.py', '-cfg', 'cfg/my_atari.cfg', base + '.zap', '-o', base + '_c.s'], cwd=ROOT, capture_output=True, text=True)
        if r.returncode == 0:
            break
        msg = (r.stdout + r.stderr).strip()
        m = re.search(r'\.zap:(\d+):\d+: error: (.*)', msg)
        if not m or int(m[1]) not in lmap:
            return [('', cs[0], name + ': ' + msg[-400:])], rej, 0
        k = lmap[int(m[1])]
        rej.append((cs[k], m[2]))
        cs = cs[:k] + cs[k + 1:]
    n, fails, ok = len(cs), [], 0
    if not n:
        return fails, rej, ok
    with open(base + '.json', 'w') as fh:
        fh.write('{"max_cycles": 9000000, "verbose": false, "dump_memory": ["0x9C40-0x%04X"]}' % (0x9C40 + 5 * n - 1))
    for v in ('', '-6502', '-O1', '-6502 -O1'):
        mem = run(name, v)
        if isinstance(mem, str):
            fails.append((v, cs[0], f'{name}: {mem}'))
            continue
        for k, c in enumerate(cs):
            got = sum(mem.get(0x9C40 + 4 * k + j, 0) << 8 * j for j in range(4))
            side = mem.get(0x9C40 + 4 * n + k, 0)
            if got != model(c) or side != 1:
                fails.append((v, c, f'got {got:X}, expected {model(c):X}' + ('' if side == 1 else ', NEIGHBOUR CHANGED')))
            else:
                ok += 1
    return fails, rej, ok


def main():
    """Run everything matching the filter."""
    flt = next((a for a in sys.argv[1:] if a != '--constants'), '')
    os.makedirs(OUT, exist_ok=True)
    cs = cases(flt)
    jobs = []
    for n in (SMALL, MID, LARGE):
        same = [c for c in cs if c[0] == n]
        jobs += [(f'ix_{n}_{k // 36}', same[k:k + 36]) for k in range(0, len(same), 36)]
    fails, rej, ok = [], [], 0
    with cf.ThreadPoolExecutor(os.cpu_count()) as ex:
        for f, r, o in ex.map(build, jobs):
            fails += f
            rej += r
            ok += o
    by = collections.defaultdict(list)
    for v, c, m in fails:
        by[c].append(f"{v or 'def'}: {m}")
    for c, v in sorted(by.items())[:60]:
        print('FAIL', '|'.join(map(str, c)), v[:2])
    for (c, m) in rej[:20]:
        print('REJ ', '|'.join(map(str, c)), '--', m)
    print(f'{ok} results ok, {len(fails)} failures in {len(by)} cases, {len(rej)} rejected, {len(cs)} cases')
    sys.exit(bool(fails))


if __name__ == '__main__':
    main()
