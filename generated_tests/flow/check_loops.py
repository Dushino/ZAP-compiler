#!/usr/bin/env python3
"""-O1: which loads stay inside a loop?  Every case is a loop with the marks `asm nop end` in
front of it and behind it; the number of LDA/LDX/LDY/TAX/TAY/TXA/TYA with the given operand
inside the innermost loop (between its label and the branch back) is compared with the expected one.

usage: check_loops.py [-v]
"""
import os, re, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HEAD = '''word wa[300]
word wb[300]
long la[300]
byte a[40]
byte b[300]
byte c[40]
byte g
byte n
byte k = 4
volatile byte v
byte ^p
proc leaf() #asm
    inc _N
    rts
end
proc saves() #asm
    pha
    txa
    pha
    tya
    pha
    lda #1
    ldx #2
    ldy #3
    sta _N
    pla
    tay
    pla
    tax
    pla
    rts
end
proc saves_c02() #asm
    phx
    phy
    ldx #2
    ldy #3
    sty _N
    ply
    plx
    rts
end
proc kills() #asm
    lda #1
    ldx #2
    ldy #3
    sty _N
    rts
end
proc kills_deep() #asm
    jsr _KILLS
    rts
end
proc saves_deep() #asm
    jsr _SAVES
    jmp _LEAF
end
proc tick() #keep #asm
    pha
    inc _G
    pla
    rti
end
proc main()
    byte i
    word w
    p = @b
'''
# name, loop, cpu, regular expression, expected number inside the loop
CASES = [
    ('constant in A', 'for i = 0 to 40\n a[i] = 7\nend', '6502', r'LDA #\$07', 0),
    ('constant in A', 'for i = 0 to 40\n a[i] = 7\nend', '65c02', r'LDA #\$07', 0),
    ('Y = 0 of a pointer', 'for w = 0 to 300\n b[w] = 7\nend', '6502', r'LDY #\$00', 0),
    ('variable in A', 'for i = 0 to 40\n a[i] = k\nend', '6502', r'LDA _K', 0),
    ('changed variable', 'for i = 0 to 40\n a[i] = k\n k = 3 - i\nend', '6502', r'LDA _K', 0),
    ('copy: index only in Y', 'for i = 0 to 40\n a[i] = c[i]\nend', '6502', r'(LD|ST|IN|DE).*_MAIN\$I', 0),
    ('index only in Y', 'for i = 0 to 40\n a[i] = a[i] + 1\nend', '6502', r'(LD|ST|IN|DE).*_MAIN\$I', 0),
    ('countdown', 'for i = 39 to 0 step -1\n a[i] = 7\nend', '6502', r'LD.*', 0),
    ('while', 'i = 0\nwhile i < 40\n a[i] = 7\n i += 1\nend', '6502', r'LD.*', 0),
    ('POKE in a loop: index only in Y', 'w = 1000\nfor i = 0 to 240\n POKE(w + i, 255)\nend', '6502', r'(LD|ST|IN|DE).*_MAIN\$I', 0),
    ('constant in X', 'for i = 0 to 40\n a[i] = c[i]\n n = 5\nend', '6502', r'LD.*#\$05', 0),
    ('volatile variable', 'for i = 0 to 40\n a[i] = v\nend', '6502', r'LDA _V', 1),
    ('variable of an interrupt', 'for i = 0 to 40\n a[i] = g\nend', '6502', r'LDA _G', 1),
    ('two constants', 'for i = 0 to 40\n a[i] = 7\n b[i] = 8\nend', '6502', r'LDA #\$0[78]', 2),
    ('call that does not use registers', 'for i = 0 to 40\n leaf()\n a[i] = 7\nend', '6502', r'LDA #\$07', 0),
    ('call that saves registers', 'for i = 0 to 40\n saves()\n a[i] = 7\nend', '6502', r'LDA #\$07', 0),
    ('call with PHX / PLX', 'for i = 0 to 40\n saves_c02()\n a[i] = 7\nend', '65c02', r'LDA #\$07', 0),
    ('call that saves registers, deeper', 'for i = 0 to 40\n saves_deep()\n a[i] = 7\nend', '6502', r'LDA #\$07', 0),
    ('call that changes registers', 'for i = 0 to 40\n kills()\n a[i] = 7\nend', '6502', r'LDA #\$07', 1),
    ('call that changes registers, deeper', 'for i = 0 to 40\n kills_deep()\n a[i] = 7\nend', '6502', r'LDA #\$07', 1),
    ('ASM block that changes A', 'for i = 0 to 40\n asm\n lda #1\n sta _N\n end\n a[i] = 7\nend', '6502', r'LDA #\$07', 1),
    ('ASM block that touches no register: the constant leaves the loop', 'for i = 0 to 40\n asm\n inc _N\n end\n a[i] = 7\nend', '6502', r'LDA #\$07', 0),
    ('ASM block that reads A', 'for i = 0 to 40\n asm\n sta _N\n end\n a[i] = 7\nend', '6502', r'LDA #\$07', 1),
    ('ASM block with an unknown line (it may need the registers)', 'for i = 0 to 40\n asm\n .byte $EA\n end\n a[i] = 7\nend', '6502', r'LDA #\$07', 1),
    ('WORD index: low byte only in Y', 'for w = 0 to 300\n b[w] = 7\nend', '6502', r'(LD|ST|IN|DE). _MAIN\$W', 0),
    ('WORD index: constant in A', 'for w = 0 to 300\n b[w] = 7\nend', '65c02', r'LDA #\$07', 0),
    ('WORD index: no addition', 'for w = 0 to 300\n b[w] = b[w + 1]\nend', '6502', r'CLC|ADC.*', 0),
    ('WORD index: end is a multiple of 256', 'for w = 0 to 256\n b[w] = 7\nend', '6502', r'C(MP|PX|PY).*', 0),
    ('WORD index: high byte is constant', 'for w = 0 to 200\n b[w] = 7\nend', '6502', r'.*_MAIN\$.*', 0),
    ('WORD index, changed in the body', 'w = 0\nwhile w < 290\n b[w] = 7\n w += 3\nend', '6502', r'ADC.*', 1),
    ('WORD array: no addition', 'for w = 0 to 300\n wa[w] = 0\nend', '6502', r'CLC|ADC.*', 0),
    ('WORD array: nothing compared', 'for w = 0 to 300\n wa[w] = 0\nend', '6502', r'C(MP|PX|PY).*', 0),
    ('WORD arrays: one step for both', 'for w = 0 to 300\n wa[w] = wb[w]\nend', '65c02', r'INY', 2),
    ('WORD array downwards', 'for w = 299 to 0 step -1\n wa[w] = 0\nend', '6502', r'SEC|SBC.*', 0),
    ('LONG array', 'for w = 0 to 300\n la[w] = 0\nend', '6502', r'LD[AXY].*', 0),
    ('BYTE loop that only counts', 'for i = 0 to 100\n n = n + 1\nend', '6502', r'C(MP|PX|PY).*', 0),
    ('WHILE: test at the end', 'w = 0\nwhile w < 290\n b[w] = 7\n w += 3\nend', '6502', r'JMP.*', 0),
    ('WHILE with two conditions', 'i = 0\nwhile i < 40 && a[i] != 5\n i += 1\nend', '6502', r'JMP.*', 0),
    ('WORD counter in X and Y', 'for w = 0 to 1000\n n = n + 1\nend', '65c02', r'.*_MAIN\$W.*', 0),
    ('WORD index, the base changes', 'for w = 0 to 280\n p[w] = 7\n p += 1\nend', '6502', r'ADC.*', 2),
    ('sequence of calls', 'for i = 0 to 40\n a[1] = 7\n saves()\n a[2] = 7\n saves()\n a[3] = 7\nend', '6502', r'LDA #\$07', 0),
]


# Instructions of the innermost loop of the generated code.
def loop_body(asm):
    lines = [ln.split(';')[0].strip() for ln in asm.split('_MAIN:')[1].splitlines()]
    lines = [ln for ln in lines if ln]
    best = None
    for at, line in enumerate(lines):
        m = re.match(r'(?:B\w\w|JMP)\s+(__ZAP_\w+)$', line)
        if m and m.group(1) + ':' in lines[:at]:
            body = lines[lines.index(m.group(1) + ':'):at + 1]
            best = body if best is None or len(body) < len(best) else best
    return best or []


def main():
    bad = 0
    with tempfile.TemporaryDirectory() as tmp:
        for name, loop, cpu, pattern, expected in CASES:
            src = os.path.join(tmp, 'x.zap')
            open(src, 'w').write(HEAD + ''.join('    ' + ln + '\n' for ln in loop.split('\n')) + 'end\n')
            cmd = ['python3', 'compiler.py', '-O1', *(['-6502'] if cpu == '6502' else []), src, '-o', src[:-4] + '.s']
            r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
            body = loop_body(open(src[:-4] + '.s').read()) if r.returncode == 0 else [r.stdout + r.stderr]
            got = sum(bool(re.match(pattern + '$', ln)) for ln in body)
            ok = r.returncode == 0 and got == expected and body
            bad += not ok
            print(f'{"ok  " if ok else "FAIL"} {cpu:5} {name}: {got} in the loop, expected {expected}')
            if not ok or '-v' in sys.argv:
                print('       ' + '\n       '.join(body))
    print(f'{len(CASES)} cases, {bad} failures')
    return bad > 0


if __name__ == '__main__':
    sys.exit(main())
