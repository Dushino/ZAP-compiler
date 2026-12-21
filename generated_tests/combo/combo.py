#!/usr/bin/env python3
"""Mixed-width expression matrix: BYTE/WORD/LONG operands x operators x contexts.

Generates ZAP programs, builds and simulates them in all 4 variants and compares every
result with a Python model of the documented rule:
  an expression is evaluated (unsigned, modulo 2^(8W)) in W = max(target width, widths of
  all its operands); the result is truncated to the target width.  A comparison is
  evaluated in the width of its wider side.
usage: combo.py [filter-substring]
       combo.py --parts [--leaves] [filter]   LOW(e), HIGH(e), LOWW(e), HIGHW(e) into every type and in a sum
       combo.py --truth [--leaves] [filter]   truth-value contexts (also with COMBO_VARS=1, 2)
       combo.py --leaves [filter-substring]   operands that are calls, elements, dereferences, fields
       combo.py --const [filter-substring]    operands that are numbers and named constants
       combo.py --shift [--parts | --truth] [filter]   shifts whose count needs more than 8 bits
       combo.py --suite [--const | --parts | --shift]   regenerate tests/pass/267-276 (318-..., 362, 390-...)
"""
import itertools, os, re, subprocess, sys, concurrent.futures as cf

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, 'generated_tests/combo/out')
WID = {'B': 1, 'W': 2, 'L': 4}
TN = {'B': 'byte', 'W': 'word', 'L': 'long'}
VARS = {'b1': ('B', 200), 'b2': ('B', 100), 'w1': ('W', 60000), 'w2': ('W', 300),
        'l1': ('L', 0x12345678), 'l2': ('L', 100000), 's': ('B', 3)}
# COMBO_VARS=1|2: values with zero bytes in various positions (for the truth contexts)
for _n, _v in {'1': {'b1': 0, 'w1': 256, 'l1': 0x10000, 'b2': 4, 'w2': 1024, 'l2': 0x1000000},
               '2': {'b1': 128, 'b2': 128, 'w1': 0, 'w2': 32768, 'l1': 0, 'l2': 1, 's': 1}}.get(os.environ.get('COMBO_VARS', ''), {}).items():
    VARS[_n] = (VARS[_n][0], _v)
# --shift: counts of shifts; b1 + cb is 257, its low byte 1
COUNTS = {'cb': ('B', 57), 'cw': ('W', 257), 'cv': ('W', 9), 'cl': ('L', 0x10002), 'cm': ('L', 5)}
X = {'B': 'b1', 'W': 'w1', 'L': 'l1'}
Y = {'B': 'b2', 'W': 'w2', 'L': 'l2'}


def lit_w(v):
    """Width of an integer literal: -128 to 255 has 8 bits, -32768 to 65535 16 bits."""
    return 1 if -128 <= v < 256 else 2 if -32768 <= v < 65536 else 4


def leafw(e):
    """Widest operand of an expression.  A constant part counts by its value (EXPR-8), a negative result of ~ by its operands."""
    value = const_exact(e) if e[0] in ('un', 'bin') else None
    if value is not None and not (value < 0 and complemented(e)) and not width_dependent(e):
        return lit_w(value)
    if e[0] == 'v':
        return WID[VARS[e[1]][0]]
    if e[0] == 'c':
        return lit_w(e[1])
    if e[0] == 'un':
        return leafw(e[2])
    return max(leafw(e[2]), leafw(e[3]))


def width_dependent(e):
    """/ % >> of a negative constant: such a part counts by its widest operand (CONST-13)."""
    if e[0] != 'bin':
        return e[0] == 'un' and width_dependent(e[2])
    if e[1] in ('/', '%', '>>') and min(const_exact(e[2]) or 0, const_exact(e[3]) or 0) < 0:
        return True
    return width_dependent(e[2]) or width_dependent(e[3])


def ev(e, w):
    """Model value of e evaluated in w bytes.  A constant part is exact (EXPR-8) and then taken in the width."""
    m = (1 << (8 * w)) - 1
    if e[0] in ('un', 'bin') and const_exact(e) is not None:
        return const_in_width(e, w) & m
    if e[0] == 'v':
        return VARS[e[1]][1] & m
    if e[0] == 'c':
        return e[1] & m
    if e[0] == 'un':
        a = ev(e[2], w)
        return (-a) & m if e[1] == '-' else (~a) & m
    a, b = ev(e[2], w), ev(e[3], w)
    op = e[1]
    r = {'+': lambda: a + b, '-': lambda: a - b, '*': lambda: a * b,
         '/': lambda: a // b, '%': lambda: a % b, '&': lambda: a & b, '|': lambda: a | b,
         '^': lambda: a ^ b, '<<': lambda: a << b if b < 64 else 0, '>>': lambda: a >> b}[op]()
    return r & m


# Operand forms of a variable: position of its value in the lookup arrays / structs.
LEAF_POS = {'b1': 0, 'b2': 1, 's': 2, 'w1': 0, 'w2': 1, 'l1': 0, 'l2': 1}
LEAF_KINDS = 'feEdDpaFGH'


def leaf_text(name, kind):
    """Source of variable `name` read in another way (same value):
    f call with math inside, e small array element (computed index), E large array element,
    d (pointer + k)^, D pointer^, p pointer^.field, a pointer[k]; index with a call:
    F small array, G pointer, H large array."""
    if kind == 'K':
        return str(VARS[name][1])
    if kind == 'k':
        return f"c_{name}"
    t, k = VARS[name][0].lower(), LEAF_POS[name]
    return {'f': f"f{t}x({name})", 'e': f"s{t}[i1 + {k}]", 'E': f"g{t}a[i9 - {k}]", 'd': f"(p{t}x + {k})^",
            'D': f"p{t}{k}^", 'p': f"sp^.{name}f", 'a': f"p{t}x[{k}]",
            'F': f"s{t}[fbx({k + 1})]", 'G': f"p{t}x[fbx({k})]", 'H': f"g{t}a[fbx({9 - k})]"}[kind]


def leaf_decls():
    """Declarations behind leaf_text() and the init procedure."""
    out, ini = ["word junk", "byte i1 = 1", "byte i9 = 9", "struct LS_T"], []
    out += [f"    {TN[t]} {n}f" for n, (t, _) in VARS.items()] + ["end", "LS_T ls", "LS_T ^sp"]
    ini += [f"    ls.{n}f = {n}" for n in VARS] + ["    sp = @ls"]
    for t in 'BWL':
        c, ns = t.lower(), [n for n in VARS if VARS[n][0] == t]
        out += [f"{TN[t]} s{c}[5]", f"{TN[t]} g{c}a[{300 // WID[t]}]", f"{TN[t]} ^p{c}x"] + [f"{TN[t]} ^p{c}{LEAF_POS[n]}" for n in ns]
        out += [f"func {TN[t]} f{c}x({TN[t]} x)", "    word w", "    byte k = 2", "    w = junk * 3 + 7", f"    junk = (w / 5) * (g{c}a[k + 1] % 7) + w", "    return x", "end"]
        for n in ns:
            k = LEAF_POS[n]
            ini += [f"    s{c}[{k + 1}] = {n}", f"    g{c}a[{9 - k}] = {n}", f"    p{c}{k} = @{n}"]
        ini += [f"    p{c}x = @s{c}[1]"]
    return "\n".join(out + ["proc linit()"] + ini + ["end"])


def with_leaves(e, kinds):
    """Copy of e with the operand forms `kinds` ('' = plain variable) assigned left to right."""
    it = iter(kinds)

    def go(x):
        if x[0] == 'v':
            k = next(it)
            return ('v', x[1], k) if k else x
        if x[0] == 'un':
            return ('un', x[1], go(x[2]))
        if x[0] == 'bin':
            a = go(x[2])
            return ('bin', x[1], a, go(x[3]))
        return x
    return go(e)


def nleaves(e):
    """Number of variable operands."""
    return 1 if e[0] == 'v' else 0 if e[0] == 'c' else nleaves(e[2]) if e[0] == 'un' else nleaves(e[2]) + nleaves(e[3])


def leaf_exprs():
    """Every expression with several combinations of operand forms."""
    out = []
    for n, e in enumerate(exprs()):
        c = nleaves(e)
        pats = set()
        for j, k in enumerate(LEAF_KINDS):
            o = LEAF_KINDS[(j + n) % len(LEAF_KINDS)]
            pats |= {(k,) * c, ('',) * (c - 1) + (k,), (k,) + ('',) * (c - 1), (k, o, k)[:c]}
        out += [with_leaves(e, p) for p in sorted(pats)]
    return out


# Constant parts of an expression.
def const_exact(e):
    """Value of a constant expression as the compiler computes it, None for a variable part."""
    if e[0] == 'v':
        return VARS[e[1]][1] if e[2:] and e[2] in 'Kk' else None
    if e[0] == 'c':
        return e[1]
    if e[0] == 'un':
        a = const_exact(e[2])
        return None if a is None else -a if e[1] == '-' else ~a
    a, b = const_exact(e[2]), const_exact(e[3])
    return None if a is None or b is None else eval(f"a {e[1].replace('/', '//')} b")


# Can the model (modulo 2^W) and the compiler (exact) be compared?
def const_fits(e):
    """False when an exact constant part needs more bits than its operands have (200 + 100):
    the compiler keeps the exact value, the model would compute it modulo 2^W."""
    if e[0] not in ('un', 'bin'):
        return True
    v = const_exact(e)
    if v is not None and not -(1 << 31) <= v < 1 << 32:
        return False                            # (above 32 bits: an error of the compiler, see EXPR-8)
    return all(const_fits(x) for x in e[2:])


# Expressions for --const.
def const_exprs():
    """Every expression with numbers (K) and named constants (k) as operands."""
    out = []
    for e in exprs():
        c = nleaves(e)
        pats = {p for p in itertools.product(('', 'K', 'k'), repeat=c) if any(p)}
        if c > 2:
            pats = {p for p in pats if len({x for x in p if x}) == 1}
        out += [x for x in (with_leaves(e, p) for p in sorted(pats)) if const_fits(x)]
    # a negated / complemented constant on either side
    for u, tx, ty, op in itertools.product('-~', 'BWL', 'BWL', ['+', '-', '*', '/', '%', '&', '|', '^', '>>', '<<']):
        c = ('un', u, ('v', Y[ty], 'K'))
        if op in ('>>', '<<'):
            out.append(B(op, c, V('s') if tx == 'B' else ('c', 1)))
        else:
            out += [B(op, c, V(X[tx])), B(op, V(X[tx]), c), B(op, c, ('v', X[tx], 'K'))]
    return [e for i, e in enumerate(out) if e not in out[:i] and const_fits(e)]     # (also the negated ones)


def text(e, top=True):
    """ZAP source of e."""
    if e[0] == 'v':
        return leaf_text(e[1], e[2]) if len(e) > 2 else e[1]
    if e[0] == 'c':
        return str(e[1])
    if e[0] == 'un':
        return f"{e[1]}{text(e[2], False)}"
    right = text(e[3], False)
    if e[1] == '^' and right[0] == '-':
        right = f"({right})"        # `a ^ -b` is a dereference followed by a minus
    s = f"{text(e[2], False)} {e[1]} {right}"
    return s if top else f"({s})"


def V(n):
    return ('v', n)


def B(op, a, b):
    return ('bin', op, a, b)


def exprs():
    """The expression set."""
    out = []
    for tx in 'BWL':
        for ty in 'BWL':
            for op in ['+', '-', '*', '/', '%', '&', '|', '^']:
                out.append(B(op, V(X[tx]), V(Y[ty])))
            # reversed operands for the non-commutative ones (small - big)
            for op in ['-']:
                out.append(B(op, V(Y[ty]), V(X[tx])))
    for tx in 'BWL':
        for op in ['<<', '>>']:
            for k in [('c', 1), ('c', 8), V('s')]:
                out.append(B(op, V(X[tx]), k))
        out.append(('un', '-', V(Y[tx])))
        out.append(('un', '~', V(Y[tx])))
    nested_types = ['BBB', 'BBW', 'BBL', 'BWB', 'WBL', 'WWL', 'BLB', 'LBB', 'WBB', 'BWL']
    pairs = [('-', '+'), ('+', '-'), ('*', '/'), ('-', '*'), ('+', '>>'), ('-', '%'), ('*', '+'), ('-', '&'),
             ('+', '/'), ('-', '>>')]
    for t in nested_types:
        a, b2, c = V(X[t[0]]), V(Y[t[1]]), V({'B': 'b2', 'W': 'w2', 'L': 'l2'}[t[2]])
        for o1, o2 in pairs:
            third = ('c', 1) if o2 == '>>' else c
            out.append(B(o2, B(o1, a, b2), third))
    return out


# Expressions for --shift.
def shift_exprs():
    """Every bit of the count matters: variables of every width, sums that exceed a byte, small values
    of a wide type; the shift alone and as a part of another expression."""
    counts = [V('cw'), V('cv'), V('cl'), V('cm'), V('s'), B('+', V('b1'), V('cb')), B('+', V('s'), V('s')),
              B('-', V('s'), V('cb')), B('&', V('cw'), ('c', 7)), B('-', V('cv'), V('s')), B('&', V('cl'), ('c', 15)),
              B('>>', V('cv'), ('c', 1)), B('/', V('cm'), V('s')), ('un', '-', V('s')), ('un', '~', V('cw')),
              B('%', V('cw'), ('c', 16)), B('*', V('s'), V('s')), B('>>', V('cl'), V('cb'))]
    out = [B(op, V(x), c) for x in ('b1', 'w1', 'l1') for op in ('<<', '>>') for c in counts]
    out += [B(op, ('c', n), c) for n in (1, 0x8000) for op in ('<<', '>>') for c in counts[:8]]
    for x, op, c in itertools.product(('b1', 'w1', 'l1'), ('<<', '>>'), counts[:8]):
        for y, outer in (('b2', '+'), ('w2', '-'), ('l2', '^')):
            out += [B(outer, B(op, V(x), c), V(y)), B(op, B(outer, V(x), V(y)), c)]
        out += [B('&', V('w2'), B(op, V(x), c)), B('>>', B(op, V(x), c), ('c', 1)), ('un', '~', B(op, V(x), c))]
    return out


LEAF_CONTEXTS = ['scalar_B', 'scalar_W', 'scalar_L', 'cmp_B', 'cmpr_W', 'cmp_L', 'vbig_W', 'deref_B', 'arg_L', 'ret_W']
CONTEXTS = []
for _t in 'BWL':
    CONTEXTS += [f'scalar_{_t}', f'elem_{_t}', f'field_{_t}', f'arg_{_t}', f'ret_{_t}', f'cmp_{_t}', f'cmpr_{_t}',
                 f'big_{_t}', f'vbig_{_t}', f'deref_{_t}']
# truth value: if e / if !e / while e / if f() with f returning e / e && x / return of a relation
TRUTH = ['if_X', 'ifn_X', 'ifz_X', 'ifnz_X', 'and_X', 'ifret_B', 'ifret_W', 'ifret_L', 'ifrel_X']

# a part of the value: tb / tw / tl = low(e), and tw = w2 + low(e) (X)
PARTS = {'low': (0, 1), 'high': (1, 1), 'loww': (0, 2), 'highw': (2, 2)}        # first byte, number of bytes
PART_CONTEXTS = [f'{_p}_{_t}' for _p in PARTS for _t in 'BWLX']


def expected(ctx, e):
    """Expected result of entry (ctx, e) as stored in the LONG result array."""
    kind, t = ctx.split('_')
    if kind in PARTS:
        at, n = PARTS[kind]
        part = ev(e, leafw(e)) >> (8 * at) & ((1 << (8 * n)) - 1)       # in the width of the operands: no target
        return (part + VARS['w2'][1] & 0xFFFF if t == 'X' else part & ((1 << (8 * WID[t])) - 1)), None
    if kind in ('if', 'ifn', 'ifz', 'ifnz', 'and', 'ifrel', 'ifret'):
        w = leafw(e) if t == 'X' else max(WID[t], leafw(e))
        v = ev(e, w) & ((1 << (8 * (w if t == 'X' else WID[t]))) - 1)
        return (1 if (v == 0) == (kind in ('ifn', 'ifz')) else 2), None
    tw = WID[t]
    if kind in ('cmp', 'cmpr'):
        w = max(leafw(e), tw)
        full = ev(e, w)
        kv = full & ((1 << (8 * tw)) - 1)
        return (1 if full == kv else 2), kv
    w = max(tw, leafw(e))
    return ev(e, w) & ((1 << (8 * tw)) - 1), None


def const_in_width(e, w):
    """Value of a constant expression computed in w bytes: exact, but / % >> work with the bit pattern of a negative number."""
    if e[0] in 'vc':
        value = const_exact(e)
        assert value is not None
        return value
    if e[0] == 'un':
        a = const_in_width(e[2], w)
        return -a if e[1] == '-' else ~a
    a, b = const_in_width(e[2], w), const_in_width(e[3], w)
    if e[1] in ('/', '%', '>>'):                # in the width of the expression, at least in that of the operands
        wide = min(max(w, leafw(e[2]), leafw(e[3])), 4)
        a, b = (x & ((1 << (8 * wide)) - 1) if x < 0 else x for x in (a, b))
    return eval(f"a {e[1].replace('/', '//')} b")


def complemented(e):
    """The result of ~ is an unsigned number in the width of the evaluation, also after + - * & | ^ <<."""
    if e[0] == 'bin':
        return e[1] in ('+', '-', '*', '&', '|', '^', '<<') and (complemented(e[2]) or complemented(e[3]))
    return e[:2] == ('un', '~')


STORES = ('scalar', 'elem', 'field', 'big', 'vbig', 'deref', 'arg', 'ret', 'ifret')      # contexts that store the value


def valid(ctx, e):
    """A wider value cannot be passed to a narrower parameter and a constant must fit into its place
    (compile errors by design)."""
    if const_exact(e) is not None and ctx.split('_')[0] in STORES:
        bits, w = 8 * WID[ctx[-1]], max(WID[ctx[-1]], leafw(e))
        exact = const_in_width(e, w)
        if complemented(e):
            exact &= (1 << (8 * w)) - 1
        return -(1 << (bits - 1)) <= exact < 1 << bits
    if ctx.split('_')[0] in PARTS:      # LOWW / HIGHW need a LONG; a constant counts by its value
        return const_exact(e) is None and (leafw(e) == 4 or not ctx.startswith(('loww', 'highw')))
    return not (ctx.startswith('arg_') and leafw(e) > WID[ctx[-1]])


def all_vars(e):
    """All variable nodes of e."""
    return [e] if e[0] == 'v' else [v for x in e[2:] for v in all_vars(x)] if e[0] in ('un', 'bin') else []


def program(entries, title):
    """ZAP source for entries [(ctx, expr)]; returns (source, expected bytes).
    Every result is stored zero-extended into `long res[]` at 40000 ($9C40)."""
    n = len(entries)
    lines = [f"; {title}",
             "; Generated by generated_tests/combo/combo.py: mixed BYTE / WORD / LONG operands,",
             "; all operators, in every context (variable, element, field, argument, return",
             "; value, comparison).  Model: evaluated (unsigned) in max(target width, widest",
             "; operand), truncated to the target; a comparison in its wider side's width."]
    for nm, (tt, v) in VARS.items():
        lines.append(f"{TN[tt]} {nm} = {v}")
    if any(len(v) > 2 and v[2] == 'k' for _, e in entries for v in all_vars(e)):
        lines += [f"const {TN[tt]} c_{nm} = {v}" for nm, (tt, v) in VARS.items()]
    lines.append(f"long res[{n}] @40000")
    lines.append("struct SS\n    byte fb\n    word fw\n    long fl\nend\nSS st")
    lines.append(f"byte eb[{n}]\nword ew[{n}]\nlong el[{n}]")
    # large arrays (> 256 bytes: pointer-based element access) and pointers into them
    lines.append(f"byte bb[{n + 300}]\nword bw[{n + 150}]\nlong bl[{n + 80}]")
    lines.append("byte^ qb\nword^ qw\nlong^ ql\nbyte iv")
    lines.append("byte gb\nword gw\nlong gl")
    leafy = any(len(v) > 2 and v[2] not in 'Kk' for _, e in entries for v in all_vars(e))
    if leafy:
        lines.append(leaf_decls())
    lines.append("proc pB(byte x)\n    gb = x\nend\nproc pW(word x)\n    gw = x\nend\nproc pL(long x)\n    gl = x\nend")
    kvals = {'B': [], 'W': [], 'L': []}
    body, funcs, exp = [], [], []
    for k, (ctx, e) in enumerate(entries):
        kind, t = ctx.split('_')
        src = text(e)
        val, kv = expected(ctx, e)
        exp += [(val >> (8 * i)) & 0xFF for i in range(4)]
        if kind in ('cmp', 'cmpr'):
            j = len(kvals[t])
            kvals[t].append(kv)
            ref = f"k{t.lower()}[{j}]"
            # parenthesised: & | ^ bind weaker than == (C precedence)
            cond = f"({src}) == {ref}" if kind == 'cmp' else f"{ref} == ({src})"
            body += [f"    if {cond}", f"        res[{k}] = 1", "    else", f"        res[{k}] = 2", "    end"]
        elif kind in ('if', 'ifn', 'ifz', 'ifnz', 'and'):
            cond = {'if': src, 'ifn': f"!({src})", 'and': f"({src}) && s", 'ifz': f"({src}) == 0", 'ifnz': f"({src}) != 0"}[kind]
            body += [f"    if {cond}", f"        res[{k}] = 1", "    else", f"        res[{k}] = 2", "    end"]
        elif kind in ('ifret', 'ifrel'):
            ty, ret = (TN[t], src) if kind == 'ifret' else ('byte', f"({src}) != 0")
            funcs.append(f"func {ty} f{k}()\n    return {ret}\nend")
            body += [f"    if f{k}()", f"        res[{k}] = 1", "    else", f"        res[{k}] = 2", "    end"]
        elif kind in PARTS:
            var = 'w' if t == 'X' else t.lower()
            body += [f"    t{var} = {'w2 + ' if t == 'X' else ''}{kind}({src})", f"    res[{k}] = t{var}"]
        elif kind == 'scalar':
            body += [f"    t{t.lower()} = {src}", f"    res[{k}] = t{t.lower()}"]
        elif kind == 'elem':
            arr = {'B': 'eb', 'W': 'ew', 'L': 'el'}[t]
            body += [f"    {arr}[{k}] = {src}", f"    res[{k}] = {arr}[{k}]"]
        elif kind == 'field':
            f = {'B': 'fb', 'W': 'fw', 'L': 'fl'}[t]
            body += [f"    st.{f} = {src}", f"    res[{k}] = st.{f}"]
        elif kind == 'big':
            arr = 'b' + t.lower()
            body += [f"    {arr}[{k}] = {src}", f"    res[{k}] = {arr}[{k}]"]
        elif kind == 'vbig':
            arr = 'b' + t.lower()
            body += [f"    iv = {k}", f"    {arr}[iv] = {src}", f"    res[{k}] = {arr}[iv]"]
        elif kind == 'deref':
            arr, ptr = 'b' + t.lower(), 'q' + t.lower()
            body += [f"    {ptr} = @{arr}[{k}]", f"    {ptr}^ = {src}", f"    res[{k}] = {ptr}^"]
        elif kind == 'arg':
            g = {'B': 'gb', 'W': 'gw', 'L': 'gl'}[t]
            body += [f"    p{t}({src})", f"    res[{k}] = {g}"]
        elif kind == 'ret':
            funcs.append(f"func {TN[t]} f{k}()\n    return {src}\nend")
            body += [f"    res[{k}] = f{k}()"]
    for t, vals in kvals.items():
        if vals:
            lines.append(f"{TN[t]} k{t.lower()}[{len(vals)}] = {{{', '.join(str(v) for v in vals)}}}")
    lines += funcs
    lines.append("proc main()")
    lines.append("    byte tb\n    word tw\n    long tl")
    if leafy:
        lines.append("    linit()")
    lines += body
    lines.append("end")
    return "\n".join(lines) + "\n", exp


def json_for(n):
    """Simulator config dumping n LONG results at $9C40."""
    return '{"max_cycles": 5000000, "verbose": false, "dump_memory": ["0x9C40-0x%04X"]}' % (0x9C40 + 4 * n - 1)


def gen_file(ctx_entries, name):
    """Write one matrix file; return (name, rw=4, [(k, expr, ctx, expected bytes)])."""
    src, exp = program(ctx_entries, f"matrix file {name}")
    with open(os.path.join(OUT, name + '.zap'), 'w') as fh:
        fh.write(src)
    with open(os.path.join(OUT, name + '.json'), 'w') as fh:
        fh.write(json_for(len(ctx_entries)))
    return name, [(k, e, c, exp[4 * k:4 * k + 4]) for k, (c, e) in enumerate(ctx_entries)]


def run(name, variant):
    """Build + simulate; return dict addr->byte or error string."""
    base = os.path.join(OUT, name)
    tag = variant.replace(' ', '').replace('-', '') or 'def'
    cpu = '6502' if '6502' in variant else '65c02'
    s, o, com, txt = f"{base}_{tag}.s", f"{base}_{tag}.o", f"{base}_{tag}.com", f"{base}_{tag}.txt"
    r = subprocess.run(['python3', 'compiler.py'] + variant.split() + ['-cfg', 'cfg/my_atari.cfg', base + '.zap', '-o', s],
                       cwd=ROOT, capture_output=True, text=True)
    if r.returncode:
        return f"COMPILE: {(r.stdout + r.stderr).strip().splitlines()[-1]}"
    r = subprocess.run(['ca65', '-I', 'lib', '-t', 'none', '--cpu', cpu, s, '-o', o], cwd=ROOT, capture_output=True, text=True)
    if r.returncode:
        return f"CA65: {r.stderr.strip()[:300]}"
    hdr = f"{base}_{tag}_hdr.o"
    subprocess.run(['ca65', '-I', 'lib', '-t', 'none', '--cpu', cpu, 'lib/atari/exehdr.s', '-o', hdr], cwd=ROOT)
    r = subprocess.run(['ld65', '-C', 'cfg/my_atari.cfg', hdr, o, '-o', com], cwd=ROOT, capture_output=True, text=True)
    if r.returncode:
        return f"LD65: {r.stderr.strip()[:300]}"
    # Atari .com: $FFFF, then blocks (start, end, data); code must stay below the result area
    data, at = open(com, 'rb').read(), 2
    while at + 4 <= len(data):
        lo, hi = data[at] | data[at + 1] << 8, data[at + 2] | data[at + 3] << 8
        if lo == 0xFFFF:
            at += 2
            continue
        if lo < 0x9C40 <= hi:
            return f"OVERLAP: program reaches ${hi:04X}"
        at += 4 + hi - lo + 1
    if os.path.exists(txt):
        os.remove(txt)
    r = subprocess.run(['6502_simulator', '--cpu', cpu, '--config', base + '.json', '--verbose', '--dump-file', txt, com],
                       cwd=ROOT, capture_output=True, text=True)
    if 'Maximum cycles' in r.stdout + r.stderr or not os.path.exists(txt):
        return "SIM: no result (max cycles?)"
    mem = {}
    for line in open(txt):
        m = re.match(r'([0-9A-Fa-f]{4}):\s*(.*)', line.strip())
        if m:
            a = int(m.group(1), 16)
            for i, b in enumerate(m.group(2).split()):
                mem[a + i] = int(b, 16)
    for f in (o, hdr):
        if os.path.exists(f):
            os.remove(f)
    return mem


# Expressions that exposed bugs (kept in the permanent suite besides every 4th one).
REGRESSION = ['(b1 - b2) >> 1', '(w1 + b2) >> 1', '(b1 * b2) + l2', '(w1 * w2) + l2', '(b1 - w2) % l2',
              '(b1 - w2) & b2', '(w1 * b2) / l2', '(b1 * b2) / w2', '(w1 + b2) / b2', '(b1 - b2) + l2',
              '(b1 - b2) % l2', '(b1 - b2) & l2', '-b2', '~b2', '-w2', '~w2', 'b1 << 1', 'b1 << 8',
              'b1 << s', 'w1 << s', 'b1 >> 1', 'b1 ^ w2', 'b1 * b2', 'b2 - b1', 'l1 + b2', 'b1 ^ l2']


def suite(const=False, parts=False, shift=False):
    """Write the permanent regression tests tests/pass/267.. (model-generated .ref); with const
    tests/pass/318.. with constant operands, with parts 362 with LOW / HIGH / LOWW / HIGHW, with shift 390 with wide counts.

    Subset: the REGRESSION expressions plus every 16th one, in every context; at most
    CHUNK results per test so that each program fits below the result area ($9C40)."""
    CHUNK = 120
    ex = exprs()
    pick = [e for i, e in enumerate(ex) if i % 16 == 0 or text(e) in REGRESSION]
    groups = [('mixed-width-variables', ['scalar_B', 'scalar_W', 'scalar_L']),
              ('mixed-width-elements-fields', ['elem_B', 'elem_W', 'elem_L', 'field_B', 'field_W', 'field_L']),
              ('mixed-width-args-returns', ['arg_B', 'arg_W', 'arg_L', 'ret_B', 'ret_W', 'ret_L']),
              ('mixed-width-compare', ['cmp_B', 'cmp_W', 'cmp_L', 'cmpr_B', 'cmpr_W', 'cmpr_L']),
              ('mixed-width-large-arrays-pointers', ['big_B', 'big_W', 'big_L', 'vbig_B', 'vbig_W', 'vbig_L',
                                                     'deref_B', 'deref_W', 'deref_L'])]
    num = 267
    if const:
        num, pick = 318, const_exprs()[::40]
        groups = [('constant-operands-targets', ['scalar_B', 'scalar_W', 'scalar_L', 'field_W', 'arg_L', 'ret_W']),
                  ('constant-operands-compare', ['cmp_B', 'cmp_W', 'cmp_L', 'cmpr_W', 'if_X', 'ifn_X'])]
    if parts:
        num, pick = 362, [e for e in ex if leafw(e) == 4][::16] + [e for e in ex if leafw(e) == 2][::24]
        groups = [('parts-of-expressions', ['low_B', 'low_X', 'high_W', 'loww_B', 'loww_W', 'loww_X', 'highw_W', 'highw_L'])]
    if shift:
        num, pick = 390, shift_exprs()[::11]
        groups = [('shift-counts', ['scalar_B', 'scalar_W', 'scalar_L', 'cmp_W', 'if_X', 'low_B'])]
    for gname, ctxs in groups:
        entries = [(c, e) for c in ctxs for e in pick if valid(c, e)]
        chunks = [entries[i:i + CHUNK] for i in range(0, len(entries), CHUNK)]
        for ci, chunk in enumerate(chunks):
            base = gname if len(chunks) == 1 else f"{gname}-{ci + 1}"
            d = os.path.join(ROOT, 'tests/pass', f"{num}-{base}")
            num += 1
            os.makedirs(d, exist_ok=True)
            used = sorted({c for c, _ in chunk})
            src, exp = program(chunk, f"Test: {base} ({', '.join(used)}; {len(chunk)} results)")
            with open(os.path.join(d, base + '.zap'), 'w') as fh:
                fh.write(src)
            with open(os.path.join(d, base + '.json'), 'w') as fh:
                fh.write(json_for(len(chunk)))
            with open(os.path.join(d, base + '.ref'), 'w') as fh:
                for i in range(0, len(exp), 8):
                    fh.write("%04X: %s\n" % (0x9C40 + i, ' '.join(f"{b:02X}" for b in exp[i:i + 8])))
            print(os.path.basename(d), len(chunk), 'results')


def main():
    shift = '--shift' in sys.argv
    if shift:
        VARS.update(COUNTS)
    if sys.argv[1:2] == ['--suite']:
        suite('--const' in sys.argv, '--parts' in sys.argv, shift)
        return
    leaves = '--leaves' in sys.argv
    flt = next((a for a in sys.argv[1:] if not a.startswith('--')), '')
    os.makedirs(OUT, exist_ok=True)
    const = '--const' in sys.argv
    ex = leaf_exprs() if leaves else const_exprs() if const else shift_exprs() if shift else exprs()
    CH = 40 if leaves else 45
    files = []
    for ctx in (TRUTH if '--truth' in sys.argv else PART_CONTEXTS if '--parts' in sys.argv else LEAF_CONTEXTS if leaves else CONTEXTS):
        if flt and flt not in ctx:
            continue
        cex = [e for e in ex if valid(ctx, e)]
        for i in range(0, len(cex), CH):
            files.append((ctx,) + gen_file([(ctx, e) for e in cex[i:i + CH]], f"{'lf_' if leaves else 'cn_' if const else 'sh_' if shift else ''}{ctx}_{i // CH}"))
    variants = ['', '-6502', '-O1', '-6502 -O1']
    jobs = {}
    with cf.ThreadPoolExecutor(max_workers=os.cpu_count()) as pool:
        for ctx, name, exp in files:
            for v in variants:
                jobs[pool.submit(run, name, v)] = (name, exp, v)
        fails = {}
        errors = []
        total = 0
        for fut in cf.as_completed(jobs):
            name, exp, v = jobs[fut]
            mem = fut.result()
            if isinstance(mem, str):
                errors.append(f"{name} [{v or 'default'}]: {mem}")
                continue
            for k, e, ctx, want in exp:
                total += 1
                got = [mem.get(0x9C40 + k * 4 + i, -1) for i in range(4)]
                if got != want:
                    fails.setdefault((ctx, text(e)), []).append((v or 'default', want, got))
    print(f"checked {total} results, {len(fails)} failing (context, expression), {len(errors)} build errors")
    for e in sorted(errors):
        print("ERR", e)

    def hx(bs):
        return '$' + ''.join(f"{b:02X}" for b in reversed(bs))
    for (ctx, src), lst in sorted(fails.items()):
        vs = ','.join(sorted(set(x[0] for x in lst)))
        print(f"{ctx:10s} {src:28s} want {hx(lst[0][1]):11s} got {hx(lst[0][2]):11s} [{vs}]")


if __name__ == '__main__':
    main()
