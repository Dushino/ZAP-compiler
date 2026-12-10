#!/usr/bin/env python3
"""Most frequent instruction n-grams in user code (operands normalised, equality preserved)."""
import collections, re, sys
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from opt_audit import Program, is_user

def norm(seq):
    names = {}
    out = []
    for ins in seq:
        o = ins.operand
        if o is None:
            out.append(ins.op); continue
        if ins.op in ('JMP', 'JSR', 'BRA') or ins.op.startswith('B') and len(ins.op) == 3 and ins.op not in ('BIT',):
            t = 'L' if o.startswith('__ZAP_') else ('RT' if o.startswith('__') else 'P')
            out.append(f'{ins.op} {t}'); continue
        if o.startswith('#'):
            v = o[1:]
            out.append(f'{ins.op} #0' if v in ('$00', '0') else (f'{ins.op} #1' if v in ('$01', '1') else f'{ins.op} #k')); continue
        m = re.match(r'^(\(?)([A-Za-z_][\w$]*)((?:\+\d+)?)(.*)$', o)
        if not m:
            out.append(f'{ins.op} ?'); continue
        base = m.group(2)
        if base.startswith('__TMP') or base.startswith('__MATH'):
            nm = base.replace('__', '')
        else:
            nm = names.setdefault(base, f'm{len(names)+1}')
        out.append(f'{ins.op} {m.group(1)}{nm}{m.group(3)}{m.group(4)}')
    return ' ; '.join(out)

n = int(sys.argv[1]); files = sys.argv[2:]
cnt = collections.Counter()
for f in files:
    p = Program(f, '65c02')
    ins = p.ins
    for i in range(len(ins) - n + 1):
        seq = ins[i:i + n]
        if not all(is_user(x.proc) for x in seq):
            continue
        if any(x.idx in p.unknown_entry for x in seq[1:]):
            continue   # do not cross labels
        cnt[norm(seq)] += 1
for k, v in cnt.most_common(45):
    print(f'{v:5d}  {k}')
