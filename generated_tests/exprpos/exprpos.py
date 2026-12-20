#!/usr/bin/env python3
"""Is <expression> handled the same way in every place where the grammar allows it?

Every expression shape is compiled in every position.  Printed: where a shape is rejected,
although the plain assignment accepts it, and where the value differs from the model.
Values: own = value in the width of the expression itself, word = value in 16-bit context.
usage: exprpos.py [-v]        (-v keeps the generated sources in out/)
The places that need a constant (case, array size, address, enum value, const) are tested only with
constant shapes.
Note: "the program does not end" is right for `step 0` and a bound above 65535.
"""
import collections, concurrent.futures as cf, os, re, subprocess, sys
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, 'generated_tests/exprpos/out')
DECL = '''const byte CB = 7
const word CW = 1234
const long CL = 200000
enum E
    ONE = 1
    SIX = 6
end
struct ST_T
    byte b
    word w
    byte arr[3]
    byte ^p
end
byte b1 = 200
byte b2 = 100
byte b3 = 3
word w1 = 40000
word w2 = 300
long l1 = 70003
byte arr[4] = {9, 8, 7, 6}
word warr[4] = {900, 800, 700, 600}
ST_T st = {5, 500, {1, 2, 3}, 0}
byte ^ptr = @arr
ST_T ^sp = @st
word r[4] @40000
word t
byte cnt
func byte fb(byte x)
    return x + 1
end
func word fw(word x)
    return x + 1
end
proc setr(word x)
    r[0] = x
end
'''
# name: (source, own value, value in WORD context, own width)
SHAPES = {
    'literal': ('5', 5, 5, 1), 'word literal': ('1000', 1000, 1000, 2), 'const': ('CB', 7, 7, 1), 'const word': ('CW', 1234, 1234, 2),
    'const expr': ('CB * 2 + 1', 15, 15, 1), 'enum member': ('E.SIX', 6, 6, 1), 'SIZEOF': ('SIZEOF(ST_T)', 8, 8, 2),
    'const shift': ('CB << 2', 28, 28, 1), 'const bits': ('CW & 255 | 32 ^ 1', 243, 243, 2), '~const': ('~CB', 248, 65528, 1), 'LOW(const)': ('LOW(CW)', 210, 210, 1),
    'HIGHW(const)': ('HIGHW(CL)', 3, 3, 2), 'const relation': ('(CW > CB) + 1', 2, 2, 1),
    'byte var': ('b3', 3, 3, 1), 'word var': ('w2', 300, 300, 2), 'LOWW(long)': ('LOWW(l1)', 4467, 4467, 2), 'HIGH(word)': ('HIGH(w2)', 1, 1, 1),
    'byte + byte (carry)': ('b1 + b2', 44, 300, 1), 'byte - byte (borrow)': ('b3 - b2', 159, 65439, 1), 'byte * byte': ('b2 * b3', 44, 300, 1),
    'byte + word': ('b1 + w2', 500, 500, 2), 'word / byte': ('w2 / b3', 100, 100, 2), 'shift': ('b3 << 2', 12, 12, 1), 'parenthesised': ('(b3)', 3, 3, 1),
    'unary -': ('-b3', 253, 65533, 1), 'unary ~': ('~b3', 252, 65532, 1), '!x': ('!b3', 0, 0, 1),
    'relation': ('b1 > b2', 1, 1, 1), '&& / ||': ('b1 && b3 || b2', 1, 1, 1), 'relation in arithmetic': ('(b1 > b2) + 1', 2, 2, 1),
    'array element': ('arr[1]', 8, 8, 1), 'element, computed index': ('arr[b3 - 1]', 7, 7, 1), 'word element': ('warr[b3]', 600, 600, 2),
    'field': ('st.b', 5, 5, 1), 'word field': ('st.w', 500, 500, 2), 'field via pointer': ('sp^.w', 500, 500, 2),
    'ptr^': ('ptr^', 9, 9, 1), '(ptr + n)^': ('(ptr + b3)^', 6, 6, 1), 'ptr[i]': ('ptr[b3]', 6, 6, 1), 'call': ('fb(b3)', 4, 4, 1), 'word call': ('fw(w2)', 301, 301, 2),
    'call in expression': ('fb(b3) * 2 + arr[0]', 17, 17, 1), 'PEEK': ('PEEK(@arr[1])', 8, 8, 1),
    'PEEK(word)': ('PEEK(t)', None, None, 1), 'pointer': ('ptr', None, None, 2), '@variable': ('@arr', None, None, 2), 'pointer - pointer': ('@arr[3] - ptr', 3, 3, 2),
    'long expr / n': ('l1 / 1000', 70, 70, 4), 'long var': ('l1', 70003, 4467, 4),
}


def truth(v):
    return None if v is None else 1 if v else 0


# name: (declarations before main, locals, statements, expected result(own, word, width), applies)
POSITIONS = {
    'word = e (reference)': ('', '', '    t = {e}\n    r[0] = t', lambda o, w, n: w),
    'word element = e': ('', '', '    r[0] = {e}', lambda o, w, n: w),
    'field = e': ('', '', '    st.w = {e}\n    r[0] = st.w', lambda o, w, n: w),
    'ptr^ = e': ('', '    word ^q = @t', '    q^ = {e}\n    r[0] = t', lambda o, w, n: w),
    'local initializer': ('', '    word x = {e}', '    r[0] = x', lambda o, w, n: w),
    'static initializer': ('proc p1()\n    static word x = {e}\n    r[0] = x\nend\n', '', '    p1()', lambda o, w, n: w),
    'global initializer': ('word gx = {e}\n', '', '    r[0] = gx', lambda o, w, n: w),
    'array initializer': ('word gx[2] = {{ {e}, 5 }}\n', '', '    r[0] = gx[0]', lambda o, w, n: w),
    'struct initializer': ('ST_T gs = {{ 1, {e}, {{1, 2, 3}}, 0 }}\n', '', '    r[0] = gs.w', lambda o, w, n: w),
    'argument': ('', '', '    setr({e})', lambda o, w, n: w),
    'default parameter': ('proc pd(word x = {e})\n    r[0] = x\nend\n', '', '    pd()', lambda o, w, n: w),
    'return e': ('func word fr()\n    return {e}\nend\n', '', '    r[0] = fr()', lambda o, w, n: w),
    'operand (e) + word': ('', '', '    t = ({e}) + w2\n    r[0] = t - w2', lambda o, w, n: w),
    'if e': ('', '', '    r[0] = 0\n    if {e}\n        r[0] = 1\n    end', lambda o, w, n: truth(o)),
    'elseif e': ('', '', '    r[0] = 0\n    if b3 == 9\n        r[0] = 5\n    elseif {e}\n        r[0] = 1\n    end', lambda o, w, n: truth(o)),
    'while e': ('', '', '    r[0] = 0\n    while {e}\n        r[0] = 1\n        break\n    end', lambda o, w, n: truth(o)),
    'repeat until e': ('', '', '    r[0] = 1\n    cnt = 0\n    repeat\n        cnt += 1\n        if cnt == 3\n            r[0] = 0\n            break\n        end\n    until {e}', lambda o, w, n: truth(o)),
    'e == word': ('', '', '    t = {W}\n    r[0] = 0\n    if ({e}) == t\n        r[0] = 1\n    end', lambda o, w, n: None if w is None or n == 4 else 1),
    '!(e)': ('', '', '    r[0] = !({e})', lambda o, w, n: None if o is None else 1 - truth(o)),
    'for x = e': ('', '    word x', '    for x = {e} to 65535\n        r[0] = x\n        break\n    end', lambda o, w, n: w),
    'for to e': ('', '    word x', '    t = {W}\n    t -= 2\n    r[0] = 0\n    for x = t to {e}\n        r[0] += 1\n    end', lambda o, w, n: None if w is None or n == 4 else 2 if w >= 2 else 0),
    'for step e': ('', '    word x', '    r[0] = 0\n    for x = 0 to 65535 step {e}\n        r[0] = x\n        if x != 0\n            break\n        end\n    end', lambda o, w, n: w),
    'switch e': ('', '', '    switch {e}\n    case {O}\n        r[0] = 1\n        break\n    default\n        r[0] = 2\n    end', lambda o, w, n: None if o is None else 1),
    'case e': ('', '', '    t = {W}\n    switch t\n    case {e}\n        r[0] = 1\n        break\n    default\n        r[0] = 2\n    end', lambda o, w, n: None if w is None else 1),
    'array[e] (256+ elements)': ('byte big[700]\n', '', '    t = {W}\n    big[t] = 77\n    r[0] = big[{e}]', lambda o, w, n: 77 if w is not None and w < 700 else None),
    'p[e]': ('byte big[700]\n', '    byte ^q = @big', '    t = {W}\n    big[t] = 77\n    r[0] = q[{e}]', lambda o, w, n: 77 if w is not None and w < 700 else None),
    '(p + e)^': ('byte big[700]\n', '    byte ^q = @big', '    t = {W}\n    big[t] = 77\n    r[0] = (q + ({e}))^', lambda o, w, n: 77 if w is not None and w < 700 else None),
    'PEEK(e)': ('', '', '    t = {W}\n    r[0] = PEEK(t) == PEEK({e})', lambda o, w, n: None if w is None else 1),
    'POKE(a, e)': ('', '', '    POKE(40000, {e})\n    r[0] = r[0] & 255', lambda o, w, n: None if o is None else o & 255),
    'array size [e]': ('byte za[{e}]\n', '', '    za[1] = 5\n    r[0] = za[1]', lambda o, w, n: 5),
    'address @e': ('byte zb @{e}\n', '', '    r[0] = 1', lambda o, w, n: 1),
    'const word = e': ('const word cc = {e}\n', '', '    r[0] = cc', lambda o, w, n: w),
    'const array element': ('const word cc[2] = {{ 1, {e} }}\n', '', '    r[0] = cc[1]', lambda o, w, n: w),
    'enum value = e': ('enum E2\n    X = {e}\nend\n', '', '    r[0] = E2.X', lambda o, w, n: o),
    'LOW(e)': ('', '', '    r[0] = LOW({e})', lambda o, w, n: None if o is None else o & 255),
}


def run_case(job):
    """(position, shape) -> ('rejected', message) / ('ok',) / ('value', got, expected) / ('broken', text)."""
    pos, shape = job
    pre, loc, stm, expf = POSITIONS[pos]
    e, own, word, width = SHAPES[shape]
    f = lambda s: s.replace('{{', '\1').replace('}}', '\2').replace('{e}', e).replace('{W}', str(word or 0)).replace('{O}', str(own or 0)).replace('\1', '{').replace('\2', '}')
    src = DECL + f(pre) + 'proc main()\n' + f(loc) + ('\n' if loc else '') + '    r[0] = 999\n' + f(stm) + '\nend\n'
    base = os.path.join(OUT, f"{list(POSITIONS).index(pos)}_{list(SHAPES).index(shape)}")
    open(base + '.zap', 'w').write(src)
    open(base + '.json', 'w').write('{"max_cycles": 400000, "verbose": false, "dump_memory": ["0x9C40-0x9C41"]}')
    try:
        r = subprocess.run(['python3', 'compiler.py', '-cfg', 'cfg/my_atari.cfg', base + '.zap', '-o', base + '.s'], cwd=ROOT, capture_output=True, text=True)
        if r.returncode:
            m = re.search(r'error: (.*)', r.stdout + r.stderr)
            return ('rejected', m.group(1) if m else 'CRASH ' + (r.stdout + r.stderr)[-200:])
        for cmd in (['ca65', '-I', 'lib', '-t', 'none', '--cpu', '65c02', base + '.s', '-o', base + '.o'],
                    ['ca65', '-I', 'lib', '-t', 'none', '--cpu', '65c02', 'lib/atari/exehdr.s', '-o', base + '_h.o'],
                    ['ld65', '-C', 'cfg/my_atari.cfg', base + '_h.o', base + '.o', '-o', base + '.com']):
            r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
            if r.returncode:
                return ('broken', r.stderr.strip()[:160])
        subprocess.run(['6502_simulator', '--cpu', '65c02', '--config', base + '.json', '--verbose', '--dump-file', base + '.txt', base + '.com'], cwd=ROOT, capture_output=True)
        if not os.path.exists(base + '.txt'):
            return ('broken', 'the program does not end')
        d = open(base + '.txt').read().split(':')[1].split()
        got = int(d[0], 16) | int(d[1], 16) << 8
        exp = expf(own, word, width)
        return ('ok',) if exp is None or got == exp else ('value', got, exp)
    finally:
        for x in ('.o', '_h.o', '.com', '.s', '.txt', '.json') + (() if '-v' in sys.argv else ('.zap',)):
            if os.path.exists(base + x):
                os.remove(base + x)


def main():
    constant = ('literal', 'word literal', 'const', 'const word', 'const expr', 'enum member', 'SIZEOF', 'const shift', 'const bits',
                '~const', 'LOW(const)', 'HIGHW(const)', 'const relation')
    jobs = [(p, s) for p in POSITIONS for s in SHAPES
            if s in constant or p not in ('case e', 'array size [e]', 'address @e', 'enum value = e', 'const word = e', 'const array element')]
    os.makedirs(OUT, exist_ok=True)
    with cf.ThreadPoolExecutor(os.cpu_count()) as ex:
        res = dict(zip(jobs, ex.map(run_case, jobs)))
    ref = next(iter(POSITIONS))
    n = collections.Counter(r[0] for r in res.values())
    print(f"{len(jobs)} cases: {dict(n)}")
    for kind, title in (('broken', 'INVALID ASSEMBLER'), ('value', 'WRONG VALUE (got / expected)'), ('rejected', 'REJECTED (the reference accepts it)')):
        print(f"\n== {title}")
        for p in POSITIONS:
            by = collections.defaultdict(list)
            for s in SHAPES:
                r = res.get((p, s), ('ok',))
                if r[0] == kind and not (kind == 'rejected' and res[ref, s][0] == 'rejected' and p != ref):
                    by[r[1] if kind != 'value' else ''].append(s + (f" {r[1]}/{r[2]}" if kind == 'value' else ''))
            for m, v in by.items():
                print(f"  {p:26s} {m[:80]:80s} {len(v):2d}: {', '.join(v)}")


if __name__ == '__main__':
    main()
