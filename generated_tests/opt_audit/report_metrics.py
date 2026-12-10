#!/usr/bin/env python3
"""Extract binary size + simulated cycles per test/variant from tests/tests_report.txt."""
import re, sys, collections

# Parse report into {test: {variant: (bytes, cycles)}}
def parse(path):
    data = collections.defaultdict(dict)
    cur = None
    for line in open(path, encoding='utf-8', errors='replace'):
        m = re.match(r'6502_simulator .* --dump-file "([^"]+)_(default|6502|O1|6502_-O1)\.txt"', line)
        if m:
            cur = (m.group(1).split('/')[-1], m.group(2)); size = cyc = None; continue
        if cur:
            m = re.search(r'length: (\d+) bytes', line)
            if m: size = int(m.group(1))
            m = re.search(r'Total cycles executed: (\d+)', line)
            if m:
                cyc = int(m.group(1)); data[cur[0]][cur[1]] = (size, cyc); cur = None
    return data

if __name__ == '__main__':
    d = parse(sys.argv[1] if len(sys.argv) > 1 else 'tests/tests_report.txt')
    tot = collections.Counter()
    rows = []
    for t, v in sorted(d.items()):
        if not all(k in v for k in ('default', 'O1', '6502', '6502_-O1')):
            continue
        for k in v: tot[k + '_b'] += v[k][0]; tot[k + '_c'] += v[k][1]
        rows.append((t, v))
    print(f"tests with all 4 variants: {len(rows)}")
    for cpu, a, b in (('65C02', 'default', 'O1'), ('6502', '6502', '6502_-O1')):
        print(f"{cpu}: bytes {tot[a+'_b']} -> {tot[b+'_b']} ({100*(tot[b+'_b']-tot[a+'_b'])/tot[a+'_b']:+.1f}%), "
              f"cycles {tot[a+'_c']} -> {tot[b+'_c']} ({100*(tot[b+'_c']-tot[a+'_c'])/tot[a+'_c']:+.1f}%)")
    print("\n6502 vs 65C02 (O1): bytes %+.1f%%, cycles %+.1f%%" % (
        100*(tot['6502_-O1_b']-tot['O1_b'])/tot['O1_b'], 100*(tot['6502_-O1_c']-tot['O1_c'])/tot['O1_c']))
    print("\nLargest O1 tests (65C02) bytes/cycles, and O1 gain vs default:")
    for t, v in sorted(rows, key=lambda r: -r[1]['O1'][0])[:15]:
        print(f"  {t:40s} {v['O1'][0]:6d} B {v['O1'][1]:9d} cyc   gain {v['default'][0]-v['O1'][0]:5d} B {v['default'][1]-v['O1'][1]:7d} cyc")
