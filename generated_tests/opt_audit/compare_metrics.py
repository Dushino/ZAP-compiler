#!/usr/bin/env python3
"""Compare size/cycles of two tests_report.txt files on the tests present in both."""
import sys
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from report_metrics import parse
a, b = parse(sys.argv[1]), parse(sys.argv[2])
common = [t for t in a if t in b and len(a[t]) == 4 and len(b[t]) == 4]
print(f"tests compared: {len(common)}")
for v in ('default', 'O1', '6502', '6502_-O1'):
    ab = sum(a[t][v][0] for t in common); bb = sum(b[t][v][0] for t in common)
    ac = sum(a[t][v][1] for t in common); bc = sum(b[t][v][1] for t in common)
    print(f"{v:9s} bytes {ab:6d} -> {bb:6d} ({100*(bb-ab)/ab:+.2f}%)   cycles {ac:7d} -> {bc:7d} ({100*(bc-ac)/ac:+.2f}%)")
worse = [(t, b[t]['O1'][1] - a[t]['O1'][1], b[t]['O1'][0] - a[t]['O1'][0]) for t in common]
worse.sort(key=lambda x: -x[1])
print("largest O1 cycle increases:", [w for w in worse[:5] if w[1] > 0])
print("largest O1 byte increases:", sorted([w for w in worse if w[2] > 0], key=lambda x: -x[2])[:5])
print("best O1 cycle gains:", worse[-6:])
