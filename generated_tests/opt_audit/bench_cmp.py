#!/usr/bin/env python3
"""Compare two bench.py JSON results (tests present in both, all variants ok)."""
import json, sys
a, b = json.load(open(sys.argv[1])), json.load(open(sys.argv[2]))
common = [t for t in a if t in b and all(a[t].get(v) and b[t].get(v) for v in a[t])]
print(f'tests compared: {len(common)}')
mism = [t for t in common for v in a[t] if a[t][v][2] != b[t][v][2]]
print('dump mismatches:', mism[:10])
for v in ('default', 'O1', '6502', '6502_-O1'):
    ab = sum(a[t][v][0] for t in common); bb = sum(b[t][v][0] for t in common)
    ac = sum(a[t][v][1] for t in common); bc = sum(b[t][v][1] for t in common)
    print(f'{v:9s} bytes {ab:6d} -> {bb:6d} ({100*(bb-ab)/ab:+.2f}%)   cycles {ac:7d} -> {bc:7d} ({100*(bc-ac)/ac:+.2f}%)')
d = sorted(((b[t]['O1'][1] - a[t]['O1'][1], b[t]['O1'][0] - a[t]['O1'][0], t) for t in common))
print('O1 best  (dcyc, dbytes):', d[:6])
print('O1 worst (dcyc, dbytes):', [x for x in d[-6:] if x[0] > 0 or x[1] > 0])
