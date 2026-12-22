#!/usr/bin/env python3
"""Store matrix: every kind of assignment target x right-hand side x (compound) operator.

Targets: scalars, small / large array elements, pointer dereferences and subscripts, pointer
arrays, struct fields (direct, via pointer, in arrays, array fields) with plain, computed and
function-call indices.  The stored value is compared with a model (evaluated unsigned in
max(target width, operand widths), truncated), the neighbours of the target must not change
and a function used in the target must be called once.  MOVING targets: fx() on the right side changes
their index or pointer; the element that is read must be written.
usage: storecombo.py [filter-substring]      (filter on "T|lhs|op|rhs")
"""
import collections, concurrent.futures as cf, os, re, subprocess, sys
from combo import ROOT, OUT, run

TN = {'b': 'byte', 'w': 'word', 'l': 'long'}
WID = {'b': 1, 'w': 2, 'l': 4}
INIT = {'b': 203, 'w': 51234, 'l': 0x87654321}
# target -> plain expression reading the same location, its neighbours
T3 = ('s{t}[3]', ['s{t}[2]', 's{t}[4]'])
G3 = ('g{t}[3]', ['g{t}[2]', 'g{t}[4]'])
F = ('st.f{t}', ['st.x1', 'st.x2'])
A = ('st.a{t}[1]', ['st.a{t}[0]', 'st.a{t}[2]'])
E = ('ss[1].f{t}', ['ss[1].x1', 'ss[1].x2'])
B = ('bs[1].f{t}', ['bs[1].x1', 'bs[1].x2'])
LHS = {'v{t}': ('v{t}', ['n1', 'n2']), 'lv{t}': ('lv{t}', ['n1', 'n2']),
       's{t}[3]': T3, 's{t}[i + 2]': T3, 's{t}[fi(3)]': T3, 's{t}[ix[1]]': T3, 's{t}[wi]': T3,
       'g{t}[3]': G3, 'g{t}[i3]': G3, 'g{t}[i + 2]': G3, 'g{t}[fi(3)]': G3, 'g{t}[ix[1]]': G3, 'g{t}[wi]': G3, 'g{t}[wi * 2 - 3]': G3,
       'p{t}^': T3, '(q{t} + 3)^': T3, '(q{t} + i + 2)^': T3, '(q{t} + fi(3))^': T3,
       'q{t}[3]': T3, 'q{t}[i + 2]': T3, 'q{t}[fi(3)]': T3, 'q{t}[wi]': T3, 'pp{t}[1]^': T3, 'pp{t}[i]^': T3, 'pp{t}[fi(1)]^': T3,
       'st.f{t}': F, 'sp^.f{t}': F, 'ss[1].f{t}': E, 'ss[i].f{t}': E, 'ss[fi(1)].f{t}': E, 'bs[i].f{t}': B, 'bs[fi(1)].f{t}': B,
       '(sq + 1)^.f{t}': E, '(sq + fi(1))^.f{t}': E,
       'st.a{t}[1]': A, 'st.a{t}[i]': A, 'st.a{t}[fi(1)]': A, 'sp^.a{t}[i]': A, 'sp^.a{t}[fi(1)]': A,
       'ss[i].a{t}[i]': ('ss[1].a{t}[1]', ['ss[1].a{t}[0]', 'ss[1].a{t}[2]']),
       'ss[fi(1)].a{t}[fi(1)]': ('ss[1].a{t}[1]', ['ss[1].a{t}[0]', 'ss[1].a{t}[2]'])}
# targets that depend on variables which fx() changes; all other right sides are used, too
MOVING = {'s{t}[m3]': T3, 'g{t}[m3]': G3, 'g{t}[mw + 1]': G3, '(q{t} + m3)^': T3, 'q{t}[m3]': T3, 'pm{t}^': T3, 'pp{t}[m1]^': T3, 's{t}[mx[1]]': T3,
          'st.a{t}[m1]': A, 'sp^.a{t}[m1]': A, 'ss[m1].f{t}': E, 'bs[m1].f{t}': B, '(sq + m1)^.f{t}': E, 'g{t}[fi(m1) + 2]': G3,
          'ss[m1].a{t}[fi(m1)]': ('ss[1].a{t}[1]', ['ss[1].a{t}[0]', 'ss[1].a{t}[2]']), 'g{t}[peek(@m3)]': G3, 's{t}[mv]': T3}
LHS.update(MOVING)
# right-hand side -> (value, width)
RHS = {'5': (5, 1), '0': (0, 1), '1000': (1000, 2), '300000': (300000, 4), 'b': (200, 1), 'w': (40000, 2), 'l': (0x12345678, 4),
       'fb(b)': (200, 1), 'fw(w)': (40000, 2), 'fl(l)': (0x12345678, 4), 'cb[i + 1]': (77, 1), 'cw[i + 1]': (5000, 2), 'cl[i + 1]': (900000, 4),
       '(pcw + i)^': (4000, 2)}
OPS = {'+=': lambda a, b: a + b, '-=': lambda a, b: a - b, '*=': lambda a, b: a * b, '/=': lambda a, b: a // b, '%=': lambda a, b: a % b,
       '&=': lambda a, b: a & b, '|=': lambda a, b: a | b, '^=': lambda a, b: a ^ b, '<<=': lambda a, b: a << b, '>>=': lambda a, b: a >> b}


def cases(flt):
    """(type, lhs, op, rhs) list."""
    out = []
    for t in 'bwl':
        for lhs in LHS:
            for r in RHS:
                if not r.isdigit() or RHS[r][1] <= WID[t]:          # a constant must fit
                    out.append((t, lhs, '=', r))
            for op in OPS:
                for r in (['1', '3', 'sh', 'fb(sh)'] if op in ('<<=', '>>=') else ['1', '5', 'b', 'w', 'l', 'fb(b)', 'fw(w)']) + (
                        ['fx(sh)', 'fx(sh) + sh'] if lhs in MOVING else []):
                    out.append((t, lhs, op, r))
    return [c for c in out if flt in '|'.join(c)]


def model(t, op, r):
    """Expected value of the target."""
    val, w = RHS[r] if r in RHS else (int(r), 1) if r.isdigit() and op == '=' else {'1': (1, 1), '3': (3, 1), 'sh': (2, 1), 'fb(sh)': (2, 1), 'fx(sh)': (2, 1), 'fx(sh) + sh': (4, 1)}[r]
    if op == '=':
        return val & ((1 << 8 * WID[t]) - 1)
    m = (1 << 8 * max(WID[t], w)) - 1
    return OPS[op](INIT[t], val) & m & ((1 << 8 * WID[t]) - 1)


def program(cs):
    """ZAP source and the line -> case map."""
    n = len(cs)
    L = ["struct SS_T", "    word x1"] + [f"    {TN[t]} f{t}" for t in 'bwl'] + ["    word x2"] + [f"    {TN[t]} a{t}[3]" for t in 'bwl'] + ["end"]
    for t in 'bwl':
        T = TN[t]
        L += [f"{T} v{t}", f"{T} s{t}[6]", f"{T} g{t}[{300 // WID[t]}]", f"{T} ^p{t}, ^q{t}", f"{T} ^pp{t}[3]", f"{T} iv{t} = {INIT[t]}",
              f"{T} c{t}[4]", f"func {T} f{t}({T} x)", "    byte k = 2", "    junk = (junk / 5) * (gb[k + 1] % 7) + (junk << k)", "    return x", "end"]
    L[0:0] = ["word junk = 12345", "word n1 = 111", "word n2 = 222", "byte calls", "byte b = 200", "word w = 40000", "long l = $12345678", "byte sh = 2",
              "word wi = 3", "byte i = 1", "byte i3 = 3", "byte ix[3] = {9, 3, 9}", "word ^pcw"]
    L += ["SS_T st", "SS_T ss[3]", "SS_T bs[20]", "SS_T ^sp, ^sq", f"long res[{n}] @40000", f"byte ok[{n}] @{40000 + 4 * n}",
          "func byte fi(byte x)", "    byte k = 2", "    calls += 1", "    junk = (junk / 3) * (gb[k] + 1) + (junk << k)", "    return x", "end"]
    L += ["byte m1, m3, mx[2]", "volatile byte mv", "word mw", "byte ^pmb", "word ^pmw", "long ^pml", "func byte fx(byte x)", "    m1 = 0", "    m3 = 5", "    mx[1] = 0", "    mw += 2",
          "    mv = 1", "    pmb -= 1", "    pmw += 1", "    pml = @junk", "    return x", "end"]
    L += ["proc init()"]
    for t in 'bwl':
        L += [f"    p{t} = @s{t}[3]", f"    q{t} = @s{t}", f"    pp{t}[1] = @s{t}[3]", f"    v{t} = iv{t}"]
        L += [f"    s{t}[{k}] = {11 * k}" for k in (2, 4)] + [f"    g{t}[{k}] = {11 * k}" for k in (2, 4)]
        L += [f"    st.a{t}[0] = 33", f"    st.a{t}[2] = 44", f"    ss[1].a{t}[0] = 33", f"    ss[1].a{t}[2] = 44"]
        L += [f"    {x} = iv{t}" for x in (f"s{t}[3]", f"g{t}[3]", f"st.f{t}", f"st.a{t}[1]", f"ss[1].f{t}", f"ss[1].a{t}[1]", f"bs[1].f{t}")]
    L += ["    cb[2] = 77", "    cw[2] = 5000", "    cw[1] = 4000", "    cl[2] = 900000", "    pcw = @cw", "    sp = @st", "    sq = @ss"]
    L += [f"    {s}.x{k} = {111 * k}" for s in ('st', 'ss[1]', 'bs[1]') for k in (1, 2)] + ["end"]
    lmap = {}
    main = []
    for k, (t, lhs, op, r) in enumerate(cs):
        plain, nb = LHS[lhs]
        f = lambda x: x.replace('{t}', t)
        L += [f"proc t{k}()", f"    {TN[t]} lv{t}"]
        if lhs == 'lv{t}':
            L += [f"    lv{t} = iv{t}"]
        if lhs in MOVING:
            L += ["    m1 = 1", "    m3 = 3", "    mx[1] = 3", "    mw = 2", "    mv = 3", f"    pm{t} = @s{t}[3]"]
        L += ["    calls = 0", f"    {f(lhs)} {op} {r}"]
        lmap[len(L)] = k
        good = {'n1': 111, 'n2': 222}
        conds = []
        for j, x in enumerate(nb):
            v = good.get(x) or (111 * int(x[-1]) if '.x' in x else (33 if '[0]' in x.split('.')[-1] else 44) if '.a' in x else 11 * int(re.search(r'\[(\d)\]$', x).group(1)))
            conds.append(f"{f(x)} == {v}")
        conds.append(f"calls == {lhs.count('fi(')}")        # the target is evaluated once, also by op=
        L += [f"    res[{k}] = {f(plain)}", f"    if {' && '.join(conds)}", f"        ok[{k}] = 1", "    else", f"        ok[{k}] = 2 + calls", "    end"]
        if lhs != 'lv{t}':
            L += [f"    {f(plain)} = iv{t}"]
        L += ["end"]
        main.append(f"    t{k}()")
    L += ["proc main()", "    init()"] + main + ["end"]
    return "\n".join(L) + "\n", lmap


def build(args):
    """Compile (dropping rejected cases), run 4 variants; return failures, rejections, ok count."""
    name, cs = args
    base, rej = os.path.join(OUT, name), []
    while cs:
        src, lmap = program(cs)
        open(base + '.zap', 'w').write(src)
        r = subprocess.run(['python3', 'compiler.py', '-cfg', 'cfg/my_atari.cfg', base + '.zap', '-o', base + '_c.s'], cwd=ROOT, capture_output=True, text=True)
        if r.returncode == 0:
            break
        msg = (r.stdout + r.stderr).strip()
        m = re.search(r'\.zap:(\d+):\d+: error: (.*)', msg)
        if not m or int(m.group(1)) not in lmap:
            return [('', ('?',) * 4, name + ': ' + msg[-500:])], rej, 0
        k = lmap[int(m.group(1))]
        rej.append((cs[k], m.group(2)))
        cs = cs[:k] + cs[k + 1:]
    n, fails, ok = len(cs), [], 0
    if not n:
        return fails, rej, ok
    with open(base + '.json', 'w') as fh:
        fh.write('{"max_cycles": 9000000, "verbose": false, "dump_memory": ["0x9C40-0x%04X"]}' % (0x9C40 + 5 * n - 1))
    for v in ('', '-6502', '-O1', '-6502 -O1'):
        mem = run(name, v)
        if isinstance(mem, str):
            fails.append((v, ('?',) * 4, f"{name}: {mem}"))
            continue
        for k, c in enumerate(cs):
            got = sum(mem.get(0x9C40 + 4 * k + j, 0) << 8 * j for j in range(4))
            g = mem.get(0x9C40 + 4 * n + k, 0)
            exp = model(c[0], c[2], c[3])
            if got != exp or g != 1:
                fails.append((v, c, (f"got {got:X} expected {exp:X}" if got != exp else "value ok") + ("" if g == 1 else f" SIDE({g})")))
            else:
                ok += 1
    return fails, rej, ok


def main():
    """Run everything matching the filter."""
    flt = sys.argv[1] if len(sys.argv) > 1 else ''
    os.makedirs(OUT, exist_ok=True)
    cs = cases(flt)
    CH = 24
    jobs = [(f"st_{k // CH}", cs[k:k + CH]) for k in range(0, len(cs), CH)]
    fails, rej, ok = [], [], 0
    with cf.ThreadPoolExecutor(os.cpu_count()) as ex:
        for f, r, o in ex.map(build, jobs):
            fails += f
            rej += r
            ok += o
    by = collections.defaultdict(list)
    for v, c, m in fails:
        by[c if c[0] != '?' else c + (m,)].append(f"{v or 'def'}: {m}")
    for c, v in sorted(by.items()):
        print("FAIL", "|".join(c), v)
    rs = collections.defaultdict(list)
    for c, m in rej:
        rs[(c[1], m)].append(c[0] + c[2] + c[3])
    for (l, m), v in sorted(rs.items()):
        print("REJ ", l, "--", m, "--", len(v), v[:6])
    print(f"{ok} results ok, {len(fails)} failures in {len(by)} cases, {len(rej)} rejected, {len(cs)} cases")
    if fails:
        sys.exit(1)


if __name__ == '__main__':
    main()
