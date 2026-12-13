#!/usr/bin/env python3
"""Argument matrix: signature x position of the tested argument x other arguments x use of the
result x expression.  Every parameter must get the value of its argument evaluated in
max(parameter width, operand widths).  X and Y hold garbage before every statement, so a
forgotten LDX #0 cannot be hidden by chance.

usage: argcombo.py [filter]        (filter on "signature position context others | expression")
"""
import concurrent.futures as cf, json, os, sys
from combo import OUT, TN, VARS, WID, ev, exprs, leafw, run, text

SIGS = ['W', 'B', 'L', 'WB', 'BW', 'BB', 'WW', 'BBB', 'WBB', 'BWB', 'LB', 'BL', 'WBW', 'WL', 'LL', 'BBW']
# (use of the result, return type)
USES = [('tb', 'B'), ('tb', 'W'), ('tw', 'B'), ('tw', 'W'), ('tl', 'B'), ('tl', 'L'), ('index', 'B'), ('index', 'W'),
        ('if', 'B'), ('if', 'W'), ('byte+', 'B'), ('long+', 'W'), ('arg', 'B'), ('arg', 'W'), ('proc', ''), ('ret', 'B')]
STMT = {'tb': 'tb = {c}', 'tw': 'tw = {c}', 'tl': 'tl = {c}', 'index': 'ta[{c}] = 1', 'if': 'if {c} == 1\n        tb = 1\n    end',
        'byte+': 'tb = b2 + {c}', 'long+': 'tl = l2 + {c}', 'proc': '{c}'}
# the other arguments: text and value for a parameter of any width
OTHER = {'const': ('7', 7), 'var': ('b2', VARS['b2'][1]), 'sum': ('s + s', 2 * VARS['s'][1]), 'call': ('idb(b2)', VARS['b2'][1])}
PER_COMBINATION = 9
BATCH = 40


# All cases: (signature, position, use, return type, others, expression).
def cases(flt):
    every = list(exprs())
    out, n = [], 0
    for sig in SIGS:
        for pos in range(len(sig)):
            fit = [e for e in every if leafw(e) <= WID[sig[pos]]]
            for use, ret in USES:
                for other in OTHER if len(sig) > 1 else ['const']:
                    for _ in range(PER_COMBINATION):
                        e = fit[n % len(fit)]
                        n += 7
                        c = (sig, pos, use, ret, other, e)
                        if flt in f'{sig} {pos} {use}{ret} {other} | {text(e)}':
                            out.append(c)
    return out


def program(batch):
    lines = [f'long r[{3 * len(batch)}] @$9C40']
    lines += [f'{TN[t]} {n} = {v}' for n, (t, v) in VARS.items()]
    lines += ['long q0', 'long q1', 'long q2', 'byte tb', 'word tw', 'long tl', 'byte ta[4]',
              'proc dirty() #asm', '    lda #$55', '    ldx #$7F', '    ldy #$6E', '    rts', 'end',
              'func byte idb(byte x)', '    return x', 'end', 'func word idw(word x)', '    return x', 'end']
    used = sorted({(c[0], c[3]) for c in batch})
    for sig, ret in used:
        params = ', '.join(f'{TN[t]} p{i}' for i, t in enumerate(sig))
        lines.append(f'func {TN[ret]} f{ret}_{sig}({params})' if ret else f'proc f_{sig}({params})')
        lines += [f'    q{i} = p{i}' for i in range(len(sig))] + (['    return 1'] if ret else []) + ['end']
    main = ['proc main()']
    for n, (sig, pos, use, ret, other, e) in enumerate(batch):
        args = ', '.join(text(e) if i == pos else OTHER[other][0] for i in range(len(sig)))
        call = f'f{ret}_{sig}({args})'
        if use == 'arg':
            stmt = f'tb = idb({call})' if ret == 'B' else f'tw = idw({call})'
        elif use == 'ret':
            lines += [f'func byte outer{n}()', f'    return {call}', 'end']
            stmt = f'tb = outer{n}()'
        else:
            stmt = STMT[use].format(c=call)
        main += ['    dirty()', '    ' + stmt]
        main += [f'    r[{3 * n + i}] = q{i}' for i in range(len(sig))]
    return '\n'.join(lines + main + ['end']) + '\n'


# Build one batch in four variants; returns failures.
def check(job):
    k, batch = job
    name = f'arg_{k}'
    open(os.path.join(OUT, name + '.zap'), 'w').write(program(batch))
    json.dump({'max_cycles': 4000000, 'verbose': False, 'dump_memory': [f'0x9C40-0x{0x9C40 + 12 * len(batch) - 1:04X}']},
              open(os.path.join(OUT, name + '.json'), 'w'))
    bad, count = [], 0
    for variant in ('', '-6502', '-O1', '-6502 -O1'):
        mem = run(name, variant)
        if isinstance(mem, str):
            bad.append(f'{name} [{variant}] {mem[:200]}')
            continue
        for n, (sig, pos, use, ret, other, e) in enumerate(batch):
            for i, t in enumerate(sig):
                want = ev(e, max(WID[t], leafw(e))) & (1 << 8 * WID[t]) - 1 if i == pos else OTHER[other][1]
                got = sum(mem[0x9C40 + 4 * (3 * n + i) + b] << 8 * b for b in range(4))
                count += 1
                if got != want:
                    bad.append(f'{name} [{variant}] {use}{ret} {sig} p{i} others={other} {text(e)}: {got} expected {want}')
    return count, bad


def main():
    todo = cases(sys.argv[1] if len(sys.argv) > 1 else '')
    jobs = [(k, todo[i:i + BATCH]) for k, i in enumerate(range(0, len(todo), BATCH))]
    total, bad = 0, []
    with cf.ThreadPoolExecutor(os.cpu_count()) as ex:
        for count, b in ex.map(check, jobs):
            total += count
            bad += b
    print(f'{len(todo)} calls, {total} parameters checked, {len(bad)} wrong')
    for b in bad[:30]:
        print(' ', b)
    return bool(bad)


if __name__ == '__main__':
    sys.exit(main())
