#!/usr/bin/env python3
"""One name for two things: every pair of kinds (enum, struct, union, variable, array, constant, procedure, function,
label in an ASM block), each one private (#NOEXPORT) or public.  The two declarations are in two modules, with three
ways of including them, or in the same one.  Model:
    two modules, at least one of the names is private: every module must use its own one (values in the simulator)
    two public names, or one module: error at the later declaration, with the kinds in the message
All 4 compiler variants.
usage: namecombo.py [filter]      (filter: part of a case name, for example "enum_var" or "same"; all: ~2 min)
"""
import collections, concurrent.futures as cf, itertools, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'combo'))
from combo import run

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'out')
RESULT = 0x9C40
PRIVATE = {'private': ' #noexport', 'public': ''}
INCLUDE = ('both', 'a_in_b', 'b_in_a', 'same')

# kind: (word in messages, declaration of N, statements that leave the value in r_M).
# <V> = value, <X> = #noexport or nothing, <M> = name of the module
KINDS = {
    'enum': ('enum', 'enum N<X>\n    P = <V>\nend', 'r_<M> = N.P'),
    'struct': ('struct', 'struct N<X>\n    byte p[<V>]\nend', 'r_<M> = sizeof(N)'),
    'object': ('struct', 'struct N<X>\n    byte p[<V>]\nend\nN obj_<M>',
               'N l\n    l.p[<V> - 1] = <V>\n    obj_<M> = l\n    r_<M> = obj_<M>.p[<V> - 1]'),
    'union': ('union', 'union N<X>\n    byte p[<V>]\nend', 'r_<M> = sizeof(N)'),
    'var': ('variable', 'byte N = <V><X>', 'N = N + 1\n    N += 1\n    r_<M> = N - 2'),
    'array': ('variable', 'byte N[<V>]<X>', 'N[0] = <V>\n    r_<M> = N[0]'),
    'const': ('variable', 'const byte N = <V><X>\nbyte size_<M>[N]', 'r_<M> = N'),
    'func': ('function', 'func byte N(byte a = <V>)<X>\n    return a\nend', 'r_<M> = N()'),
    'proc': ('procedure', 'proc N(byte a)<X>\n    r_<M> = a\nend', 'N(<V>)'),
    'label': ('variable', 'byte N = <V><X>', 'asm\n        lda _N          ; not _N_1 or _NN\n        sta _R_<M>\n    end'),
}


def part(module, kind, value, access):
    """Declaration of N and the procedure that uses it."""
    _, decl, use = KINDS[kind]
    text = f'byte r_<M> @{RESULT + value - 2}\n{decl}\nproc use_<M>()\n    {use}\nend\n'
    return text.replace('<V>', str(value)).replace('<X>', PRIVATE[access]).replace('<M>', module)


def sources(a, b, access_a, access_b, include):
    """File name → text."""
    pa, pb = part('MA', a, 2, access_a), part('MB', b, 3, access_b)
    if include == 'same':
        files = {'ma.zap': '.module "ma"\n' + pa + pb}
    else:
        files = {'ma.zap': '.module "ma"\n' + '.include "mb.zap"\n' * (include == 'b_in_a') + pa,
                 'mb.zap': '.module "mb"\n' + '.include "ma.zap"\n' * (include == 'a_in_b') + pb}
    files['main.zap'] = ''.join(f'.include "{f}"\n' for f in files) + 'proc main()\n    use_ma()\n    use_mb()\nend\n'
    files['main.json'] = f'{{"max_cycles": 100000, "verbose": false, "dump_memory": ["0x{RESULT:04X}-0x{RESULT + 1:04X}"]}}'
    return files


def expected(a, b, access_a, access_b, include):
    """The values in memory or the end of the message."""
    if include != 'same' and 'private' in (access_a, access_b):
        return [2, 3]
    first, later = KINDS[a][0], KINDS[b][0]
    if include == 'b_in_a':                     # mb.zap comes first
        first, later = later, first
    if {first, later} <= {'struct', 'union'}:
        return f"{later.capitalize()} 'N' already defined as a {first}"
    if first == later:
        return f"{later.capitalize()} 'N' already defined"
    return f"{later.capitalize()} 'N' conflicts with existing {first}"


def check(case):
    """Build and run one program in 4 variants; returns (failures, results)."""
    folder = os.path.join(OUT, '_'.join(case))
    os.makedirs(folder, exist_ok=True)
    for name, text in sources(*case).items():
        with open(os.path.join(folder, name), 'w') as fh:
            fh.write(text)
    want, fails, count = expected(*case), [], collections.Counter()
    for variant in ('', '-6502', '-O1', '-6502 -O1'):
        got = run(os.path.join(folder, 'main'), variant)
        if isinstance(got, dict):
            got = [got.get(RESULT), got.get(RESULT + 1)]
            ok = got == want
        else:
            ok = isinstance(want, str) and got.startswith('COMPILE: ') and got.endswith('error: ' + want)
        count['failed' if not ok else 'rejected' if isinstance(want, str) else 'right values'] += 1
        if not ok:
            fails.append(f"{' '.join(case)} [{variant or 'def'}]: {got} expected {want}")
    return fails, count


def main():
    """All cases, in parallel."""
    only = sys.argv[1] if len(sys.argv) > 1 else ''
    cases = [c for c in itertools.product(KINDS, KINDS, PRIVATE, PRIVATE, INCLUDE) if only in '_'.join(c)]
    fails, count = [], collections.Counter()
    with cf.ThreadPoolExecutor(os.cpu_count()) as ex:
        for f, c in ex.map(check, cases):
            fails += f
            count += c
    for f in fails[:40]:
        print('FAIL', f)
    print(f"{len(cases)} programs in 4 variants: " + ', '.join(f'{n} {what}' for what, n in sorted(count.items())))
    sys.exit(bool(fails))


if __name__ == '__main__':
    main()
