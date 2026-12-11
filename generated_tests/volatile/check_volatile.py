#!/usr/bin/env python3
"""Check on the generated code that no access to a VOLATILE variable is removed or merged.

The simulator has no interrupts, so the volatile guarantees cannot be observed in a memory
dump.  This script compiles probe programs in all 4 variants and counts the accesses to
each variable in the code of main (operand match, ignoring indexed suffixes).
usage: check_volatile.py   (exit status 1 on a failed expectation)
"""
import os, re, subprocess, sys

ROOT = '/home/dusan/src/ZAP-compiler'
OUT = os.path.join(ROOT, 'generated_tests/volatile/out')

PROBE = '''volatile byte flag
byte g
volatile byte vi
byte arr[8]
byte fixed @40100
byte r[4] @40000
proc main()
    byte a, b
    flag = 1
    flag = 2
    g = 1
    g = 2
    fixed = 1
    fixed = 2
    a = flag
    b = flag
    r[0] = a + b
    a = g
    b = g
    r[1] = a + b
    vi = 3
    arr[vi] = 1
    arr[vi] = 2
    r[2] = arr[3]
end
'''
# (mnemonics, operand, expected count) — volatile: every access; g: optimised (stores may go)
EXPECT = [
    (('STA', 'STZ', 'STX', 'STY'), '_FLAG', 2),
    (('LDA', 'LDX', 'LDY'), '_FLAG', 2),
    (('STA', 'STZ', 'STX', 'STY'), '_FIXED', 2),
    (('LDA', 'LDX', 'LDY'), '_VI', 2),
]


def accesses(asm: str, ops, operand) -> int:
    """Count instructions of main with one of ops on operand (optionally ,X / ,Y)."""
    body = asm.split('_MAIN:', 1)[1].split('\n\tRTS', 1)[0]
    n = 0
    for line in body.split('\n'):
        m = re.match(r'\s+([A-Z]{3})\s+([^\s;]+)', line)
        if m and m.group(1) in ops and m.group(2).split(',')[0] == operand:
            n += 1
    return n


def main() -> int:
    os.makedirs(OUT, exist_ok=True)
    src = os.path.join(OUT, 'probe.zap')
    open(src, 'w').write(PROBE)
    bad = 0
    for v in ('', '-6502', '-O1', '-6502 -O1'):
        out = os.path.join(OUT, f"probe{v.replace(' ', '').replace('-', '_')}.s")
        subprocess.run(['python3', 'compiler.py', *v.split(), src, '-o', out], cwd=ROOT, check=True)
        asm = open(out).read()
        for ops, operand, want in EXPECT:
            got = accesses(asm, ops, operand)
            ok = got == want
            bad += not ok
            print(f"[{v or 'default':10s}] {'/'.join(ops):16s} {operand:8s} want {want} got {got} {'ok' if ok else 'FAIL'}")
        g_stores = accesses(asm, ('STA', 'STZ', 'STX', 'STY'), '_G')
        print(f"[{v or 'default':10s}] (non-volatile g: {g_stores} store(s) kept)")
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
