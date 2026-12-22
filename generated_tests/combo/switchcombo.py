#!/usr/bin/env python3
"""SWITCH matrix: random case values (close together for jump tables, far apart, across a high byte, ranges in a case), with and
without default (also in the middle), fall-through, BYTE / WORD / LONG / pointer selectors from a variable, an
expression, an element and a call.  Every switch is run with its case values, their neighbours and the limits;
the result is compared with a model in Python.  All 4 compiler variants are built and simulated, and -O1 with a
small zero page (the code is generated on trial first).
usage: switchcombo.py [seed] [count]      (count switches, default 400)
"""
import concurrent.futures as cf, os, random, sys
from combo import OUT, run

TYPES = {'byte': 1, 'word': 2, 'long': 4, 'ptr': 2}
DECL = {'byte': 'byte', 'word': 'word', 'long': 'long', 'ptr': 'byte ^'}
PER_PROGRAM = 25


def case_values(rnd, t):
    """Distinct values that fit the selector."""
    top = (1 << 8 * TYPES[t]) - 1
    kind = rnd.choice(['dense', 'dense', 'holes', 'sparse', 'groups', 'edge'])
    n = rnd.randint(2, 24)
    if kind == 'sparse':
        vals = {rnd.randint(0, top) for _ in range(n)}
    elif kind == 'edge':                    # around 0 and the top, and around a multiple of 256
        base = rnd.choice([0, top - n, 0x100 * rnd.randint(1, 3) - n // 2 if top > 0xFF else 0, top - 0x80])
        vals = {(base + k) & top for k in range(n)}
    elif kind == 'groups' and top > 0xFF:   # two runs with different high bytes
        a, b = rnd.randint(0, top - 40), rnd.randint(0, top - 40)
        vals = {a + k for k in range(n // 2)} | {b + k for k in range(n - n // 2)}
    else:
        base = rnd.randint(0, min(top, 0x3FF) - 30) if rnd.random() < 0.7 else rnd.randint(0, top - 30)
        vals = {base + k for k in range(n)}
        if kind == 'holes':
            vals = {v for v in vals if rnd.random() < 0.7} or {base}
    return sorted(vals)


def shape(rnd, n):
    """One switch: (type, form, clauses, default position, test values); a clause is (labels, breaks)."""
    t = rnd.choice(list(TYPES))
    vals = case_values(rnd, t)
    consecutive = rnd.random() < 0.4           # cases with ranges of values
    if not consecutive:
        rnd.shuffle(vals)
    clauses = []
    while vals:
        k = 1 if rnd.random() < 0.6 else min(len(vals), rnd.randint(2, 6 if consecutive else 3))
        clauses.append((vals[:k], rnd.random() < 0.75))
        vals = vals[k:]
    default = rnd.choice([None, len(clauses), rnd.randint(0, len(clauses))])
    if default is not None:
        clauses.insert(default, (None, rnd.random() < 0.75))
    labels = sorted(v for c, _ in clauses if c for v in c)
    top = (1 << 8 * TYPES[t]) - 1
    tests = set(labels[:6] + labels[-4:]) | {labels[0] - 1 & top, labels[-1] + 1 & top, 0, top}
    tests |= {rnd.choice(labels) for _ in range(4)} | {rnd.randint(0, top) for _ in range(2)}
    form = rnd.choice(['var', 'expr', 'elem', 'call'])
    return t, form, clauses, default, sorted(tests)


def model(clauses, value):
    """r after the switch (start 1, each body r = r * 3 + its number, byte arithmetic)."""
    start = next((i for i, (labels, _) in enumerate(clauses) if labels and value in labels), None)
    if start is None:
        start = next((i for i, (labels, _) in enumerate(clauses) if labels is None), None)
    r = 1
    if start is None:
        return r
    for i in range(start, len(clauses)):
        r = (r * 3 + i) & 0xFF
        if clauses[i][1]:
            break
    return r


def program(shapes):
    """ZAP source: a function per switch, main calls it with every test value; res[k] = result."""
    L = ['byte zero', 'byte gb[4]', 'word gw[4]', 'long gl[4]', 'byte ^gp[4]']
    for t in TYPES:
        L += [f'func {DECL[t]} id_{t}({DECL[t]} x)', '    return x', 'end']
    calls = []
    for n, (t, form, clauses, default, tests) in enumerate(shapes):
        sel = {'var': 'x', 'expr': {'byte': 'x + zero', 'word': 'x + zero', 'long': 'x + zero', 'ptr': 'x + zero'}[t],
               'elem': f"g{t[0]}[2]", 'call': f'id_{t}(x)'}[form]
        L += [f'func byte s{n}({DECL[t]} x)', '    byte r = 1']
        if form == 'elem':
            L += [f"    g{t[0]}[2] = x"]
        L += [f'    switch {sel}']
        for i, (labels, brk) in enumerate(clauses):
            L += ['    default'] if labels is None else [f'    case {v}' for v in labels]
            L += [f'        r = r * 3 + {i}'] + (['        break'] if brk else [])
        L += ['    end', '    return r', 'end']
        calls += [(n, v) for v in tests]
    L += [f'byte res[{len(calls)}] @40000', 'proc main()']
    L += [f'    res[{k}] = s{n}({v})' for k, (n, v) in enumerate(calls)]
    L += ['end']
    return '\n'.join(L) + '\n', calls


def build(args):
    """Build and run one program in 4 variants; returns (failures, ok count)."""
    name, shapes = args
    src, calls = program(shapes)
    base = os.path.join(OUT, name)
    open(base + '.zap', 'w').write(src)
    with open(base + '.json', 'w') as fh:
        fh.write('{"max_cycles": 9000000, "verbose": false, "dump_memory": ["0x9C40-0x%04X"]}' % (0x9C40 + len(calls)))
    fails, ok = [], 0
    # with a small zero page the code is generated on trial first (temporaries), then again
    for variant in ('', '-6502', '-O1', '-6502 -O1', '-O1 -ZPSTART 205'):
        mem = run(name, variant)
        if isinstance(mem, str):
            fails.append(f"{name} {variant or 'def'}: {mem}")
            continue
        for k, (n, v) in enumerate(calls):
            want = model(shapes[n][2], v)
            got = mem.get(0x9C40 + k, 0)
            if got != want:
                t, form, clauses, default, _ = shapes[n]
                fails.append(f"{name} {variant or 'def'} s{n} {t} {form} value {v}: {got} expected {want}")
            else:
                ok += 1
    return fails, ok


def main():
    """Random switches in programs of PER_PROGRAM, in parallel."""
    seed = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    count = int(sys.argv[2]) if len(sys.argv) > 2 else 400
    rnd = random.Random(seed)
    os.makedirs(OUT, exist_ok=True)
    shapes = [shape(rnd, n) for n in range(count)]
    jobs = [(f'sw_{seed}_{k // PER_PROGRAM}', shapes[k:k + PER_PROGRAM]) for k in range(0, count, PER_PROGRAM)]
    fails, ok = [], 0
    with cf.ThreadPoolExecutor(os.cpu_count()) as ex:
        for f, o in ex.map(build, jobs):
            fails += f
            ok += o
    for f in fails[:40]:
        print('FAIL', f)
    print(f"{count} switches, {ok} results ok, {len(fails)} failures")
    if fails:
        sys.exit(1)


if __name__ == '__main__':
    main()
