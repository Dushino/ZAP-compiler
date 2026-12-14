#!/usr/bin/env python3
"""Check on the generated code that no access to a VOLATILE variable is removed or merged.

The simulator has no interrupts, so the volatile guarantees cannot be observed in a memory
dump.  This script compiles probe programs in all 4 variants and counts the accesses to
each variable in the code of main (operand match, ignoring indexed suffixes).
usage: check_volatile.py   (exit status 1 on a failed expectation)
"""
import os, re, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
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


# Accesses through pointers: name -> (statement, indirect reads, indirect writes)
PTR_DECL = '''struct DEV
    byte status
    byte data
end
volatile byte ^vp
volatile word ^wp
volatile long ^lp
volatile DEV ^vd
volatile byte ^va[2]
byte ^pp
word addr = $D400
byte r @40000
'''
PTR_CASES = {
    'rd': ('if vp^ == 1 || vp^ == 2', 2, 0), 'sum': ('r = vp^ + vp^', 2, 0),
    'off': ('if (vp + 1)^ == 1 || (vp + 1)^ == 2', 2, 0), 'sub': ('if vp[i] == 1 || vp[i] == 2', 2, 0),
    'fld': ('if vd^.status == 1 || vd^.status == 2', 2, 0), 'arr': ('if va[i]^ == 1 || va[i]^ == 2', 2, 0),
    'wrd': ('r = LOW(wp^ + wp^)', None, 0), 'st': ('vp^ = 1|vp^ = 1|vp^ = 2', 0, 3),
    'stf': ('vd^.data = 5|vd^.data = 5', 0, 2), 'sts': ('vp[i] = 1|vp[i] = 1', 0, 2), 'dead': ('i = vp^', 1, 0),
    'rmw': ('vp^ += 1', 1, 1), 'pk': ('if PEEK(addr) == 1 || PEEK(addr) == 2', 2, 0),
    'pko': ('POKE(addr, 1)|POKE(addr, 1)', 0, 2), 'pkx': ('r = PEEK(addr + i) + PEEK(addr + i)', 2, 0),
    'hi': ('if HIGH(wp^) == 1 || HIGH(wp^) == 2', 2, 0), 'lo': ('if LOW(wp^) == 1 || LOW(lp^) == 2', 2, 0),
    'hw': ('if HIGHW(lp^) == 1 || HIGHW(lp^) == 2', 4, 0), 'nar': ('r = wp^|r = lp^', 6, 0),
}


def check_pointers() -> int:
    """Every access through a volatile pointer and every PEEK / POKE must be in the code."""
    src = PTR_DECL
    for name, (stmt, _r, _w) in PTR_CASES.items():
        src += f"proc {name}(byte i)\n"
        for line in stmt.split('|') if '||' not in stmt else [stmt]:
            src += f"    {line}\n" + ("        r = 1\n    end\n" if line.startswith('if ') else '')
        src += "end\n"
    src += "proc main()\n" + ''.join(f"    {n}(1)\n" for n in PTR_CASES) + "end\n"
    zap = os.path.join(OUT, 'probe_ptr.zap')
    with open(zap, 'w') as fh:
        fh.write(src)
    bad = 0
    for flags in ([], ['-6502'], ['-O1'], ['-6502', '-O1']):
        asm = os.path.join(OUT, 'probe_ptr.s')
        subprocess.run(['python3', 'compiler.py', *flags, zap, '-o', asm], cwd=ROOT, check=True, capture_output=True)
        code = open(asm).read()
        for name, (stmt, reads, writes) in PTR_CASES.items():
            body = code.split(f'\n_{name.upper()}:', 1)[1].split('; -- ', 1)[0]
            ind = re.findall(r'^\s+([A-Z]{3})\s+\(', body, re.M)
            w = ind.count('STA')
            r = len(ind) - w
            if (reads is not None and r != reads) or w != writes or (reads is None and r < 2):
                print(f"{' '.join(flags) or 'default'}: {name} ({stmt}): {r} reads, {w} writes, expected {reads}, {writes}")
                bad = 1
    print('pointer accesses:', 'FAILED' if bad else 'OK')
    return bad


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
    return 1 if check_pointers() or bad else 0


if __name__ == '__main__':
    sys.exit(main())
