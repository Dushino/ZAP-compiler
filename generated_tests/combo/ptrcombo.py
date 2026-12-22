#!/usr/bin/env python3
"""Pointer matrix: every pointer source x every sink for byte ^ / word ^ / long ^ / struct ^.

A pointer is a 16-bit value whatever it points to, so each case must move exactly two bytes.
Every sink is checked for the value (byte offset of the pointer from the data array) and for
untouched guard bytes around it.  All 4 compiler variants are built and simulated.
Cases the compiler rejects are listed separately (once per message).
usage: ptrcombo.py [--fresh] [filter-substring]     (filter on "T|source|sink")
Rejected cases are remembered in out/ptr_rejected.json; --fresh tries them again.
"""
import collections, concurrent.futures as cf, json, os, re, subprocess, sys
import combo
from combo import ROOT, OUT, run

SZ = {'byte': 1, 'word': 2, 'long': 4, 'SS': 6}
# source expression -> element index it must point to (i = 3, every plain pointer = element 2)
SOURCES = {'@a': 0, '@a[2]': 2, '@a[i]': 3, 'gp': 2, 'lp': 2, 'vp': 2, 'pw': 2, 'h.f': 2, 'hs[1].f': 2,
           'hs[i].f': 3, 'hp^.f': 2, 'nn.inn.f': 2, 'pa[1]': 2, 'pa[i]': 3, 'h.fa[1]': 2, 'h.fa[i]': 3,
           'hp^.fa[1]': 2, 'hp^.fa[i]': 3, 'gp + 1': 3, 'gp + i': 5, 'gp - 1': 1, 'lp + i': 5, 'fn()': 4,
           'h.f + 1': 3, 'pa[i] + 1': 4, '(gp)': 2, 'bigpa[i]': 3, 'bighs[i].f': 3, 'gp + i + 1': 6, 'gp + 1 + i': 6, 'gp - i + 2': 1, 'gp + wi': 5, 'gp + one()': 3, 'gp + one() + i': 6, 'gp + mul(i) + 1': 9, 'a': 0, 'a + 2': 2, 'a + i': 3, 'a + i + 1': 4,
           'np^.inn.f': 2, 'np^.inn.fa[i]': 3, 'ns[1].inn.f': 2, 'ns[i].inn.fa[1]': 2, 'ns[i].inn.fa[i]': 3, 'nn.inn.fa[i]': 3,
           'fn() + 1': 5, 'fn() + i': 7, 'inner(np)^.f': 2, 'inner(@ns[i])^.fa[i]': 3}
SINKS = ['gq', 'lq', 'vq', 'qw', 'ql', 'k.f', 'ks[1].f', 'ks[i].f', 'kp^.f', 'kp1^.f', 'mm.inn.f', 'mm.inn.fa[i]', 'mp^.inn.f', 'mp^.inn.fa[i]', 'ms[i].inn.f', 'ms[i].inn.fa[i]', 'qa[1]', 'qa[i]',
         'k.fa[1]', 'k.fa[i]', 'kp^.fa[1]', 'kp^.fa[i]', 'bigqa[i]', 'bigks[i].f', 'ARG1', 'ARG2', 'ARGL', 'RET', 'RETW',
         'INIT', 'INITW', 'CMP', 'CMPR', 'NE', 'DEREF', 'DEREFW', 'SUBS', 'SWITCH', 'COND', 'inner(mp)^.f', 'inner(@ms[i])^.fa[i]']


# sink prefix -> guard expression that must be 0 after the store
GUARDS = [('inner(mp)', 'gbad(inner(@ms[1]))'), ('inner(@ms[i])', 'gbad(inner(@ms[3]))'), ('kp1', 'gbad(@ks[2])'), ('kp', 'gbad(@k)'), ('k.', 'gbad(@k)'), ('ks[1]', 'gbad(@ks[1])'), ('ks[i]', 'gbad(@ks[3])'),
          ('mm', 'gbad(@mm.inn)'), ('mp', 'gbad(inner(@ms[1]))'), ('ms', 'gbad(inner(@ms[3]))'), ('bigks', 'gbad(@bigks[3])')]


def case(n, t, src, sink):
    """Return the ZAP procedure testing one case (result offset in res[n], guards in gok[n])."""
    el = SOURCES[src]
    dv = f"({src})^" if any(c in src for c in '+- @') else f"{src}^"       # (@a^ is the address of a^)
    body, loc, extra = [], [], []
    rd = None
    if sink == 'ARG1':
        body, rd = [f"arg1({src})"], 'gq'
    elif sink == 'ARG2':
        body, rd = [f"arg2(i, {src})"], 'gq'
    elif sink == 'ARGL':
        body, rd = [f"argl(70000, 7, {src}, 9)"], 'gq'
    elif sink in ('RET', 'RETW'):
        ty, v = (f"{t} ^", 'gq') if sink == 'RET' else ('word ', 'qw')
        extra = [f"func {ty}r{n}()", "    byte i = 3", f"    {t} ^lp = gp", f"    return {src}", "end"]
        body, rd = [f"{v} = r{n}()"], v
    elif sink in ('INIT', 'INITW'):
        loc = [f"{t} ^li = {src}" if sink == 'INIT' else f"word li = {src}"]
        rd = 'li'
    elif sink in ('CMP', 'CMPR', 'NE', 'SWITCH', 'COND'):
        body = [f"gq = @a[{el}]"]
        ok = [f"        qw = @a[{el}]", "    end"]
        if sink == 'CMP':
            body += [f"if {src} == gq"] + [x.strip() for x in ok]
        elif sink == 'CMPR':
            body += [f"if gq == {src}"] + [x.strip() for x in ok]
        elif sink == 'NE':
            body += [f"if {src} != gq", "qw = 1", "else"] + [x.strip() for x in ok]
        elif sink == 'COND':
            body += [f"if {src}"] + [x.strip() for x in ok]
        else:
            body += [f"tw = gq", f"switch {src}", "case 1", "qw = 1", "default", f"qw = @a[{el}]", "end"]
        rd = 'qw'
    elif sink == 'DEREF':
        body = [f"    {'stv' if t == 'SS' else 'tv'} = {dv}"]
        body += [f"if {'stv.x' if t == 'SS' else 'tv'} == {100 + el}", f"qw = @a[{el}]", "end"]
        rd = 'qw'
    elif sink == 'DEREFW':
        if t == 'SS':
            body = [f"{src}^.x = 55" if dv[0] != '(' else f"({src})^.x = 55", f"if a[{el}].x == 55 && a[{el}].y == 1000 && a[{el+1}].x == {101+el}"]
        else:
            body = [f"{dv} = 55", f"if a[{el}] == 55 && a[{el+1}] == {101+el}"]
        body += [f"qw = @a[{el}]", "end"]
        rd = 'qw'
    elif sink == 'SUBS':
        fld = '.x' if t == 'SS' else ''
        body = [f"if {src}[1]{fld} == {101 + el}", f"qw = @a[{el}]", "end"]
        rd = 'qw'
    else:
        body, rd = [f"{sink} = {src}"], sink
    if sink == 'ql':
        tail = ["tl = ql", "tw = tl", "if tl >= $10000", "    gok[%d] = 7" % n, "end"]
    else:
        tail = [f"tw = {rd}"]
    out = extra + [f"proc t{n}()", "    byte i = 3", f"    {t} ^lp = gp", f"    {t} ^lq"] + ["    " + x.strip() for x in loc]
    out += ["    word tw\n    word tb\n    long tl", f"    {t} tv" if t != 'SS' else "    SS stv"]
    guard = next((g for pre, g in GUARDS if sink.startswith(pre)), None)
    if rd != 'li':
        out += [f"    {rd} = 0"]
    out += ["    " + x.strip() for x in body] + ["    " + x for x in tail]
    out += ["    tb = @a", f"    res[{n}] = tw - tb", f"    gok[{n}] = gok[{n}] + 1"]
    if guard:
        out += [f"    if {guard} != 0", f"        gok[{n}] = 9", "    end"]
    if sink == 'DEREFW':
        out += [f"    a[{el}]{'.x' if t == 'SS' else ''} = {100 + el}"]
    out += ["end"]
    return out


def program(t, cases):
    """ZAP source for a list of (source, sink); returns (source, line->case map)."""
    n = len(cases)
    L = ["struct SS\n    word x\n    long y\nend", "struct HH\n    byte g1\n    %s ^f\n    long g2\n    %s ^fa[4]\n    word g3\nend" % (t, t),
         "struct NN_T\n    byte n1\n    HH inn\n    byte n2\nend"]
    L += [f"{t} a[12]", f"{t} ^gp, ^gq", f"volatile {t} ^vp, ^vq", "word pw, qw", "long ql", "HH h, k", "HH hs[4], ks[4]",
          "HH ^hp, ^kp, ^kp1, ^hq", "NN_T nn, mm", "NN_T ns[4], ms[4]", "NN_T ^np, ^mp", "word wi", f"{t} ^pa[4]", f"{t} ^qa[4]", "word gq1 = $5AA5", f"{t} ^bigpa[200]", f"{t} ^bigqa[200]",
          "HH bighs[20], bigks[20]", "byte i", f"word res[{n + 1}] @40000", f"byte gok[{n + 1}] @{40000 + 2 * n + 2}"]
    L += ["func byte one()\n    return 1\nend", "func byte mul(byte x)\n    word w\n    w = x\n    w = w * w * 100 / 150\n    return w\nend",
          "; HH inside NN_T (1 byte behind its start)\nfunc HH ^inner(NN_T ^p)\n    word w\n    w = p\n    return w + 1\nend"]
    L += [f"func {t} ^fn()\n    return @a[4]\nend", f"proc arg1({t} ^p)\n    gq = p\nend", f"proc arg2(byte x, {t} ^p)\n    if x == 3\n        gq = p\n    end\nend",
          f"proc argl(long x, byte y, {t} ^p, byte z)\n    if x == 70000 && y == 7 && z == 9\n        gq = p\n    end\nend"]
    L += ["proc gset(HH ^p)\n    p^.g1 = $5A\n    p^.g2 = $12345678\n    p^.g3 = $BEEF\n    p^.f = 0\n    p^.fa[0] = 0\n    p^.fa[1] = 0\n    p^.fa[2] = 0\n    p^.fa[3] = 0\nend",
          "func byte gbad(HH ^p)\n    if p^.g1 != $5A || p^.g2 != $12345678 || p^.g3 != $BEEF || p^.fa[0] != 0 || p^.fa[2] != 0\n        return 1\n    end\n    return 0\nend"]
    init = ["proc init()", "    byte j"]
    init += ["    for j = 0 to 12"] + (["        a[j].x = 100 + j", "        a[j].y = 1000"] if t == 'SS' else ["        a[j] = 100 + j"]) + ["    end"]
    init += ["    gset(@h)\n    gset(@k)\n    gset(@nn.inn)\n    gset(@mm.inn)", "    for j = 0 to 4\n        gset(@hs[j])\n        gset(@ks[j])\n        gset(inner(@ns[j]))\n        gset(inner(@ms[j]))\n        qa[j] = 0\n        pa[j] = 0\n        bigqa[j] = 0\n        gset(@bigks[j])\n    end",
             "    gp = @a[2]\n    vp = @a[2]\n    pw = @a[2]\n    gq = 0\n    vq = 0\n    qw = 0\n    ql = 0\n    i = 3",
             "    hp = @h\n    kp = @k\n    kp1 = @ks[2]",
             "    h.f = gp\n    hs[1].f = gp\n    hs[3].f = @a[3]\n    nn.inn.f = gp\n    pa[1] = gp\n    pa[3] = @a[3]\n    h.fa[1] = gp\n    h.fa[3] = @a[3]",
             "    np = @ns[1]\n    mp = @ms[1]\n    wi = 3\n    ns[1].inn.f = gp",
             "    hq = inner(@ns[1])\n    hq^.fa[3] = @a[3]\n    hq = inner(@ns[3])\n    hq^.fa[1] = gp\n    hq^.fa[3] = @a[3]\n    nn.inn.fa[3] = @a[3]",
             "    bigpa[3] = @a[3]\n    bighs[3].f = @a[3]\n    mm.n1 = $77\n    mm.n2 = $88", "end"]
    g = ["func byte guards()", "    byte j", "    byte bad = 0", "    bad = gbad(@k) + gbad(@mm.inn) + gbad(@h) + gbad(@hs[1]) + gbad(@hs[3])", "    for j = 0 to 4", "        bad += gbad(@ks[j]) + gbad(@bigks[j]) + gbad(inner(@ms[j]))", "    end",
         "    if mm.n1 != $77 || mm.n2 != $88 || gq1 != $5AA5 || qa[0] != 0 || qa[2] != 0 || bigqa[2] != 0 || bigqa[0] != 0 || pa[1] != gp", "        bad += 1", "    end", "    return bad", "end"]
    L += init + g
    text = "\n".join(L).split("\n")
    lmap = {}
    for k, (s, d) in enumerate(cases):
        for ln in "\n".join(case(k, t, s, d)).split("\n"):
            text.append(ln)
            lmap[len(text)] = k
    text += ["proc main()", "    init()"] + [f"    t{k}()" for k in range(n)]
    # the last element: guards of everything (value 0), expected like a case with index 0
    text += [f"    res[{n}] = guards()", f"    gok[{n}] = 1", "end"]
    return "\n".join(text) + "\n", lmap


REJ = os.path.join(OUT, 'ptr_rejected.json')


def build(args):
    """Drop rejected cases, then run the rest in 4 variants; return (failures, rejections, ok count)."""
    name, t, cases = args
    rej, fails, ok = [], [], 0
    base = os.path.join(OUT, name)
    while cases:
        src, lmap = program(t, cases)
        open(base + '.zap', 'w').write(src)
        r = subprocess.run(['python3', 'compiler.py', '-cfg', 'cfg/my_atari.cfg', base + '.zap', '-o', base + '_c.s'], cwd=ROOT, capture_output=True, text=True)
        if r.returncode == 0:
            break
        msg = (r.stdout + r.stderr).strip()
        m = re.search(r'\.zap:(\d+):\d+: error: (.*)', msg)
        if not m or int(m.group(1)) not in lmap:
            return [(name, t, '?', '?', msg[-600:])], rej, ok
        k = lmap[int(m.group(1))]
        rej.append((t,) + cases[k] + (m.group(2),))
        cases = cases[:k] + cases[k + 1:]
    n = len(cases)
    if not n:
        return fails, rej, ok
    with open(base + '.json', 'w') as fh:
        fh.write('{"max_cycles": 9000000, "verbose": false, "dump_memory": ["0x9C40-0x%04X"]}' % (0x9C40 + 3 * n + 2))
    for v in ('', '-6502', '-O1', '-6502 -O1'):
        mem = run(name, v)
        if isinstance(mem, str):
            fails.append((v, t, '?', '?', mem + ' ' + name))
            continue
        for k, (s, d) in enumerate(cases + [('@a', '(all guards)')]):
            got = mem.get(0x9C40 + 2 * k, 0) | mem.get(0x9C41 + 2 * k, 0) << 8
            gk = mem.get(0x9C42 + 2 * n + k, 0)
            exp = SOURCES[s] * SZ[t]
            if got != exp or gk != 1:
                fails.append((v, t, s, d, f"offset {got} expected {exp}" + ("" if gk == 1 else f" GUARD {gk}")))
            else:
                ok += 1
    return fails, rej, ok


def main():
    """Run the matrix (optionally filtered) and print failures grouped by case."""
    flt = next((a for a in sys.argv[1:] if not a.startswith('--')), '')
    os.makedirs(OUT, exist_ok=True)
    known = {}
    if '--fresh' not in sys.argv and os.path.exists(REJ):
        known = {tuple(x[:3]): x for x in json.load(open(REJ))}
    jobs = []
    for t in SZ:
        cs = [(s, d) for d in SINKS for s in SOURCES if flt in f"{t}|{s}|{d}" and (t, s, d) not in known]
        for q in range(0, len(cs), 40):
            jobs.append((f"ptr_{t.lower()}_{q // 40}", t, cs[q:q + 40]))
    fails, rej, ok = [], [], 0
    with cf.ThreadPoolExecutor(os.cpu_count()) as ex:
        for f, r, o in ex.map(build, jobs):
            fails += f
            rej += r
            ok += o
    with open(REJ, 'w') as fh:
        json.dump(sorted(set(map(tuple, known.values())) | set(rej)), fh)
    rej += [tuple(x) for k, x in known.items() if flt in "|".join(k)]
    by = collections.defaultdict(list)
    for v, t, s, d, m in fails:
        by[(t, d, s)].append(f"{v or 'def'}: {m}")
    for k, v in sorted(by.items()):
        print("FAIL", "|".join(k), v)
    rs = collections.defaultdict(set)
    for t, s, d, m in rej:
        rs[(d, m)].add(f"{t}:{s}")
    for (d, m), v in sorted(rs.items()):
        print("REJ ", d, "--", m, "--", len(v), ", ".join(sorted(v)[:14]))
    print(f"{ok} results ok, {len(fails)} failures in {len(by)} cases, {len(rej)} cases rejected")
    if fails:
        sys.exit(1)


if __name__ == '__main__':
    main()
