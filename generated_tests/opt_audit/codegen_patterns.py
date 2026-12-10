#!/usr/bin/env python3
"""Count codegen-level anti-patterns (multi-instruction idioms) in user code."""
import re, sys, collections
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from opt_audit import Program, is_user

PATTERNS = {
    # pointer built at runtime for array element: ADC #<SYM / STA __TMPn / TXA / ADC #>SYM / STA __TMPn+1
    'ARR_PTR_RUNTIME': r'ADC #<(\S+) ; STA (__TMP\d) ; TXA ; ADC #>\1 ; STA \2\+1',
    # constant-offset address computed at runtime: LDA #<S ; LDX #>S ; CLC ; ADC #k
    'CONST_IDX_RUNTIME': r'LDA #<(\S+) ; LDX #>\1 ; CLC ; ADC #\S+ ; STA __TMP\d',
    # 3-arg register call marshalled through the stack
    'ARGS_VIA_STACK': r'PHA ; (?:LD[AXY] \S+ ; )?(?:PHA ; )?(?:LD[AXY] \S+ ; )?TAY ; PLA ; TAX ; PLA ; JSR',
    # boolean materialisation followed by a test
    'BOOL_MATERIALISE': r'LDA #\$00 ; JMP (__ZAP_\w+) ; (?:__ZAP_\w+: ; )?LDA #\$01 ; \1:',
    'BOOL_MATERIALISE2': r'LDA #\$01 ; JMP (__ZAP_\w+) ; (?:__ZAP_\w+: ; )?LDA #\$00 ; \1:',
    # left operand spilled to scratch for a commutative op whose right operand is addressable
    'SPILL_FOR_ADD': r'STA (__TMP\d|__MATH\d) ; LDA [^#;(]\S* ; CLC ; ADC \1(?: |$)',
    # 32-bit value copied through __MATH0 (load/store 4x into MATH0)
    'LONG_VIA_MATH0': r'LDA (\S+) ; STA __MATH0 ; LDA \1\+1 ; STA __MATH0\+1 ; LDA \1\+2 ; STA __MATH0\+2 ; LDA \1\+3 ; STA __MATH0\+3',
    # word via __MATH0 then copied out
    'WORD_VIA_MATH0': r'STA __MATH0 ; STX __MATH0\+1 ; LDA __MATH0 ; LDX __MATH0\+1',
    # switch/case reload of the selector
    'SWITCH_RELOAD': r'LDA (\S+) ; CMP #\S+ ; BEQ \S+ ; LDA \1 ; CMP',
    # load-compare-branch then reload of same var (while/if conditions)
    'COND_RELOAD': r'LDA (\S+) ; (?:CMP \S+ ; )?B(?:CS|CC|EQ|NE) \S+ ; LDA \1(?: |$)',
    # LDA #0 ; STA x (65C02 STZ candidate kept because A later reused or not)
    'TMP_ROUNDTRIP_WORD': r'STA (__TMP\d) ; STX \1\+1 ; LDA \1 ; LDX \1\+1',
}

def lines_of(p):
    out = []
    for ins in p.ins:
        if not is_user(ins.proc):
            out.append('|'); continue
        lbls = [l for l, i in p.labels.items() if i == ins.idx and l.startswith('__ZAP_')]
        for l in sorted(lbls):
            out.append(l + ':')
        out.append(ins.op + (' ' + ins.operand if ins.operand else ''))
    return ' ; '.join(out)

cnt = collections.Counter(); files = collections.Counter()
for f in sys.argv[1:]:
    p = Program(f, '65c02')
    text = lines_of(p)
    for k, rx in PATTERNS.items():
        n = len(re.findall(rx, text))
        cnt[k] += n
        if n: files[k] += 1
for k in PATTERNS:
    print(f'{k:22s} {cnt[k]:5d}  (files {files[k]})')
