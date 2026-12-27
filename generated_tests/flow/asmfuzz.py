#!/usr/bin/env python3
"""Random assembly with loops, branches and calls → regopt.optimize_registers → both versions
run in a small 6502 / 65C02 emulator: all variables, the accesses to the volatile variable and
the stack must be the same.  Much denser than fuzz.py (the compiler never writes such code).
Every fifth program goes through jumps.finish_jumps instead; every branch must reach its label.

usage: asmfuzz.py [first-seed] [count] [compiler-dir]
       asmfuzz.py --show SEED [compiler-dir]      print a program before and after
       asmfuzz.py --reduce SEED [compiler-dir]    the same with the shortest program that fails
"""
import functools, itertools, multiprocessing, os, random, re, signal, sys, typing

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))

BLOCKS = [['\tinc _v0'], ['\tldx #$01', '\tstx _v1'], ['\tsta _v2'], ['\tlda #$00', '\tsta _v3'], ['\tldy _v0', '\tsty _v1'],
          ['\tpha', '\tlda #9', '\tsta _w0', '\tpla'], ['\tldy #$00', '@l:', '\tiny', '\tcpy #3', '\tbne @l'],
          # what is known behind the block: only what its last instructions, behind the last label, do
          ['\tlda _v0', '\tbeq @z', '\tlsr a', '@z:', '\tsta _v1'], ['\tsta _v0', '\tinc _v0'], ['\tlda _v2', '\tsta _v0', '\tstx _v1'],
          ['\tsta _v0', '\tlda #1'], ['\tsta _v1', '\tldy #2', '\tsta _arr,y'], ['\tlda #5', '\tsta _v0', '\tbit _v1', '\tbne @x', '\tsta _v3', '\tlda #0', '@x:'],
          ['\tsta _v0', '\tstx _v0'], ['\tldx _v1', '\tstx _vol', '\tstx _v2'], ['\tsta _w0', '\tldy #1', '\tsta (_p),y'], ['\tlda #7', '\tsta _v3', '\ttax', '\tsty _w1']]
BYTES = ['_V0', '_V1', '_V2', '_V3', '_W0', '_W0+1', '_W1', '_W1+1', '_ARR', '_ARR+1']     # (_ARR: also with an index)
COUNTERS = [f'_C{i}' for i in range(12)]
ADDR = {'_V0': 0x80, '_V1': 0x81, '_V2': 0x82, '_V3': 0x83, '_W0': 0x84, '_W1': 0x86, '_P': 0x88, '_VOL': 0x8A, '_Q': 0x8C,
        '_R': 0x8E, '__LVSLOT_1': 0x4F00, '__MATH0': 0xA1, '_ZA': 0x9C, '_ARR': 0x2000, '_BIG': 0x3000, **{c: 0x90 + i for i, c in enumerate(COUNTERS)}}
# Tables (.word), labels (the same address when the code in front of them changes), code outside of the program that nobody
# knows (JMP *: the end), the first instruction
TABLES, LABELS, OUTSIDE, END, CODE = 0x4000, 0x5000, 0x7FFE, 0x7FFF, 0x8000
ADDR.update({'_OUTSIDE': OUTSIDE, '*': END})
IRQ_STEPS = 23                          # a program with the label _IRQ is interrupted after so many instructions, again and again
MEMORIES = 16                           # contents of the memory that a program of FIXED runs with
LIMIT = 30000
SECONDS, MEMORY = 20, 1 << 30           # for the optimiser and one program: a wrong rule can change the code back and forth for ever
JUMPS = 2_000_000                       # the programs behind this seed are for jumps.py (random ones up to 3 000 000)
# Programs that found a fault of the optimiser, reduced, under a seed of their own (the measuring tools run them, too).
FIXED = {
    # a counter in Y (asm_flow, _counter_in_free_register): TYA for A = i behind the label came behind DEY (seed 17958)
    1_000_001: (False, ['\tJSR _MAIN', '\tJMP *', '_MAIN:', '__ZAP_for_body_6:', '\tLDA _C9', '\tLDY _V3', '\tCPY #$00',
                        '\tBCS __ZAP_for_next_7', '\tLDA #$00', '\tLDX #$00', '\tCPX #$FF', '\tBNE __ZAP_endfor_8', '\tLDA _C9',
                        '__ZAP_for_next_7:', '\tDEC _C9', '\tBNE __ZAP_for_body_6', '__ZAP_endfor_8:', '\tSTA _ARR,X', '\tRTS']),
}
# Short programs for the conditions of the rules in regopt.py that random programs hardly ever meet: the processor, then the
# instructions between `/`, the labels with `:` (without _MAIN they are the body of it).  _P points to _BIG, _P itself is 0.
# New ones go to the end: their seeds (from 1 000 101) are the names in tests/metrics-asmfuzz.lst.
SUM, HIGH, WORD = 'LDA _V0/CLC/ADC _V1', 'LDA _V2/ADC #$00', 'TAX/TYA/STA _W0/STX _W0+1'
LAST = 'LDX _V1/STX _W0/LDY _V2/STY _W0+1'              # X and Y are not needed in front of it
LAST_A = f'{LAST}/LDA _V3/STA _W1'                      # ... and A
CASE, TABLE, CASES = 'LDA _V3/AND #$01/ASL A/TAX', '(__ZAP_jumptable_1,X)', '__ZAP_jumptable_1:/.word __ZAP_a, __ZAP_b'
SHAPES = [
    # _store_bytes_early: allowed; a TAX right in front of the TAY and right behind it
    f'6502: {SUM}/TAY/{HIGH}/{WORD}',
    f'6502: {SUM}/TAX/TAY/STX _V3/{HIGH}/{WORD}',
    f'6502: {SUM}/TAY/{WORD}',
    f'6502: LDX _V3/{SUM}/TAY/LDA _W0+1/ADC _ARR,X/{WORD}',
    # the second byte goes to another place; into an element that Y chooses
    f'6502: {SUM}/TAY/{HIGH}/TAX/TYA/STA _W0/STX _V3',
    '6502: LDA _V0/AND #$03/TAY/LDA _V1/EOR #$01/TAX/TYA/STA _W0/STX _ZA,Y',
    # the low byte is not taken from Y; the code between goes another way; the old value of the target is read
    f'6502: {SUM}/TAY/{HIGH}/TAX/STY _V3/STA _W0/STX _W0+1',
    f'6502: {SUM}/TAY/LDA _V2/EOR _V2/BEQ __ZAP_a/{WORD}/__ZAP_a:',
    f'6502: {SUM}/TAY/LDA _V2/JMP __ZAP_a/{WORD}/LDY #$00/__ZAP_a:/STY _V3',
    f'65C02: LDA #<_W0/STA _Q/LDA #>_W0/STA _Q+1/{SUM}/TAY/LDA (_Q)/ADC #$00/{WORD}',
    f'6502: LDX #$00/{SUM}/TAY/LDA _W0,X/ADC #$00/{WORD}',
    f'6502: {SUM}/TAY/LDA _W0/ADC #$00/{WORD}',
    # the result is used at once; a TAX that is no TAY, with another value in Y
    f'6502: {SUM}/TAY/{HIGH}/{WORD}/LDA _W0/CLC/ADC #$01/STA _V3',
    f'6502: LDY _V3/{SUM}/TAX/STX _V2/LDA _V1/ADC #$00/{WORD}',
    # _constant_in_free_register: a call that changes X and Y between the stores, at once and later; the constant in X
    '6502: _F0:/LDX _V3/LDY _V2/STX _W1/STY _W1+1/RTS/_MAIN:/LDA #$05/STA _V0/JSR _F0/LDA #$05/STA _V1/RTS',
    '6502: _F0:/LDX _V3/LDY _V2/STX _W1/STY _W1+1/RTS/_MAIN:/LDA #$05/STA _V0/LDA _W0/STA _W0+1/JSR _F0/LDA #$05/STA _V1/RTS',
    '6502: LDA #$05/STA _V0/LDA _V2/LDX #$05/STA _V1/STX _V3',
    '6502: LDA #$05/STA _V0/LDA _V2/STA _W0/LDA #$05/STA _V1',
    # _load_where_needed: the flags of the load; other flags; A is needed where a branch or a JMP goes; no STY _ARR,X
    '6502: LDA _V0/TAY/BEQ __ZAP_a/STY _V1/__ZAP_a:',
    '6502: LDA _P/INC _P+1/CLC/TAY/BEQ __ZAP_a/INC _V2/__ZAP_a:/STY _V3',
    '6502: LDA _P/BEQ __ZAP_a/TAY/LDA #$09/__ZAP_a:/STA _V3/STY _V1',
    '6502: LDA _V0/JMP __ZAP_a/TAY/LDA #$09/STY _V2/__ZAP_a:/STA _V3',
    '6502: LDX #$02/LDA _V0/STA _ARR,X/TAY/LDA #$09/STY _V1/STA _V3',
    # _sink_ldx: the array changes through a pointer, at a fixed address, by its name; the flags of the LDX are needed
    '6502: LDY #$00/LDX _BIG,Y/LDA #$07/STA (_P),Y/TXA/STA _V0',
    '6502: LDY #$00/LDX _ARR,Y/LDA #$07/STA $2000/TXA/STA _V0',
    '6502: LDY #$00/LDX _ARR,Y/LDA #$07/STA _ARR/TXA/STA _V0',
    '6502: LDY _V1/LDX _V0/PHP/TXA/STA _V2/PLP/BEQ __ZAP_a/INC _V3/__ZAP_a:',
    # values read through a pointer: a store through another one to the same place, a routine that changes the variable
    '6502: LDA _P/STA _Q/LDA _P+1/STA _Q+1/LDY #$00/LDA (_P),Y/TAX/LDA #$07/STA (_Q),Y/LDA (_P),Y/STA _V0/STX _V1',
    '6502: _F0:/LDA #$07/STA _V2/RTS/_MAIN:/LDA #<_V2/STA _Q/LDA #>_V2/STA _Q+1/LDY #$00/LDA (_Q),Y/TAX/JSR _F0/LDA (_Q),Y/STA _V0/STX _V1/RTS',
    '6502: LDY #$00/LDA #$07/STA (_P),Y/LDA _V0/EOR (_P),Y/STA _V1',
    # INC and DEC of a volatile variable; a shift of 0 that ends the carry; CPX has fewer modes than CMP
    '6502: INC _VOL/DEC _VOL',
    '6502: LDX _V0/INC _ARR/DEC _ARR,X',
    '6502: LDX _V0/INC _ARR,X/DEC _ARR',
    '6502: LDX _ARR/LDY #$01/DEC _ARR,X/LDX _ARR/STX _V0',
    '6502: LDX _ARR/LDY #$01/DEC _ARR/LDX _ARR,Y/STX _V0',
    '6502: LDA #$00/STA _W0/LDA _V1/SEC/ASL _W0/BCS __ZAP_a/INC _V0/__ZAP_a:/STA _V2',
    '6502: LDY #$01/LDA _V0/TAX/CMP _ARR,Y/BCC __ZAP_a/INC _V1/__ZAP_a:/STX _V2',
    '6502: LDY #$01/LDA _V0/TAX/CMP (_P),Y/BCC __ZAP_a/INC _V1/__ZAP_a:/STX _V2',
    # a carry that an AND does not change; a jump to code that nobody knows: all registers are needed there
    '6502: LDA _V0/CMP _V1/AND #$FF/ROL A/STA _V2',
    '6502: LDA _V0/LDX #$03/LDY _V1/JMP _OUTSIDE',
    # _store_bytes_early: a JMP between, Y is needed only where it goes; an element of the array whose first bytes are the target
    f'6502: {SUM}/TAY/LDA _V2/JMP __ZAP_a/{WORD}/LDY #$00/LDA #$00/__ZAP_a:/LDX _V0/STX _V1/STA _V2/STY _V3',
    f'6502: LDX #$01/{SUM}/TAY/LDA _ARR,X/ADC #$00/TAX/TYA/STA _ARR+1/STX _ARR+2',
    # INC m / LDX m,Y is not the INC and the load of the same byte
    '6502: LDX _ARR/STX _V0/LDY #$01/INC _ARR/LDX _ARR,Y/STX _V1',
    # asm_flow.py.  A register loaded in front of one loop and taken by the loop before it; what a block sets for sure; loops with a counter in X
    # that an asm block connects: a block calls the procedure, or jumps to it
    '6502: LDX _V3/LDY #$05/STY _W1/LDA #$00/STA _C2/__ZAP_o:/LDA _V3/BEQ __ZAP_q/JMP __ZAP_a/__ZAP_q:/LDY _V1/STY _W0/__ZAP_a:/LDY #$05/STY _V2/INC _C0/LDA _C0/'
    'CMP #$03/BCC __ZAP_a/LDA #$00/STA _C1/__ZAP_b:/LDA #$07/STA _V0/INC _C1/LDA _C1/CMP #$03/BCC __ZAP_b/INC _C2/LDA _C2/CMP #$02/BCC __ZAP_o/STX _W1+1',
    '6502: LDA _V2/CMP #$05/[/lda _v0/beq @z/lsr a/@z:/sta _v1/]/BCC __ZAP_a/INC _V3/__ZAP_a:',
    '6502: _PROC0:/LDA #$00/STA _C0/__ZAP_a:/INC _V0/INC _C0/LDA _C0/CMP #$03/BCC __ZAP_a/RTS/_MAIN:/LDA #$00/STA _C1/__ZAP_b:/[/jsr _PROC0/]/INC _C1/LDA _C1/'
    'CMP #$05/BCC __ZAP_b/RTS',
    '6502: _MAIN:/LDA #$00/STA _C1/__ZAP_b:/[/jsr _PROC0/]/INC _C1/LDA _C1/CMP #$05/BCC __ZAP_b/RTS/_PROC0:/LDA #$00/STA _C0/__ZAP_a:/INC _V0/INC _C0/LDA _C0/'
    'CMP #$03/BCC __ZAP_a/RTS',
    '6502: _PROC0:/LDA #$00/STA _C0/__ZAP_a:/INC _V0/INC _C0/LDA _C0/CMP #$03/BCC __ZAP_a/RTS/[/_FOO:/inc _v1/jmp _PROC0/]/_MAIN:/LDA #$00/STA _C1/__ZAP_b:/JSR _FOO/'
    'INC _C1/LDA _C1/CMP #$05/BCC __ZAP_b/RTS',
    # operands: equates, sums, numbers of all kinds, in blocks too; instructions written as data; the address of a variable in a table
    '6502: X1 = X2/X2 = _V0+1-1/LDA #$05/STA _V0/LDX _V1/INC X1/LDA _V0/STA _V2/STX _V3',
    '6502: LDA #$05/STA _ARR+1/INC _ARR+%11-$1-1/LDA _ARR+1/STA _V2',
    '6502: LDA #$05/STA _ARR+1/INC _ARR+2-1/LDA _ARR+1/STA _V2',
    '6502: LDA #$05/STA _ARR+1/[/ldx #0/inc _arr + 1 , x/]/LDA _ARR+1/STA _V2',
    '6502: LDA #$05/STA _ARR+1/[/ldx #0/lda #7/inc _arr+0*2+1/]/LDA _ARR+1/STA _V2',
    '6502: LDA #$05/STA _V1/LDX _V2/[/.byte $86,$81/]/LDA _V1/STA _V3',
    '6502: LDA __ZAP_t/STA _Q/LDA __ZAP_t+1/STA _Q+1/LDA #$05/STA _V0/LDY #$00/LDA #$09/STA (_Q),Y/LDA _V0/STA _V1/RTS/__ZAP_t:/.word _V0',
    # blocks: with an RTS behind a label of their own, with branches, with an equate, with a label at the end
    '6502: _F0:/LDA _V1/[/jmp @e/@e:/rts/]/_MAIN:/JSR _F0/STA _V2/RTS',
    '6502: LDY #$05/[/lda _v1/bne @x/ldy #$05/@x:/]/STY _V2/LDY #$05/STY _V3',
    '6502: LDA #$05/[/ldy #3/@l:/dey/beq @e/bne @l/@e:/]/STA _V0/LDA #$05/STA _V1',
    '6502: LDA #$05/[/x1 = _v0/ldy x1/]/STA _V1/LDA #$05/STA _V2/STY _V3',
    '6502: LDA #$05/LDX _V1/BMI __ZAP_a/[/lda #7/ldy _v2/bne @x/rts/@x:/]/__ZAP_a:/LDA #$05/STA _V3',
    # names: exported ones; a routine whose address comes from an equate of a block; data in front of a routine; labels that
    # differ only in upper and lower case
    '6502: ; ZAP_EXPORTS _V0, _F0/LDA #$05/STA _V0/JSR _OUTSIDE/LDA _V0/STA _V1',
    '6502: _F0:/LDA _V1/TAX/STA _V3/RTS/_MAIN:/JSR _F0/STA _W0/LDX _V0/STX _W0+1/[/go = _F0/lda #<go/sta _q/lda #>go/sta _q+1/]/JSR __ZAP_c/STX _V2/RTS/__ZAP_c:/'
    'JMP (_Q)',
    '6502: _MAIN:/JSR _F0/RTS/__ZAP_t:/.word $1234/_F0:/LDA _V0/TAX/STA _V1/RTS',
    '6502: _F0:/INC _V0/RTS/[/_f0:/inc _v0/inc _v0/rts/]/_MAIN:/LDA #$05/STA _V0/JSR _F0/LDA _V0/STA _V2/RTS',
    # _decided and _known_tests: the flags of the test are needed at the label; a negative counter; something else is loaded in the
    # test; a load changes N and Z, but not C
    '6502: LDA #$00/STA _C0/JMP __ZAP_c/__ZAP_b:/BEQ __ZAP_d/INC _V0/__ZAP_d:/INC _C0/__ZAP_c:/LDA _C0/CMP #$03/BCC __ZAP_b',
    '6502: LDA #$80/STA _C0/JMP __ZAP_c/__ZAP_b:/INC _V0/DEC _C0/__ZAP_c:/LDA _C0/BMI __ZAP_b',
    '6502: LDA #$00/STA _C0/JMP __ZAP_c/__ZAP_b:/INC _V0/INC _C0/__ZAP_c:/LDX _VOL/LDA _C0/CMP #$03/BCC __ZAP_b',
    '6502: LDA #$00/STA _C0/JMP __ZAP_t/__ZAP_b:/LDX _VOL/STX _V0/LDY _VOL/STY _V3/INC _C0/__ZAP_t:/LDA _C0/CMP #$05/LDA _V1/BCC __ZAP_b/STA _V2',
    '6502: LDA #$00/STA _C0/JMP __ZAP_t/__ZAP_b:/LDX _VOL/STX _V0/LDY _VOL/STY _V3/INC _C0/__ZAP_t:/LDA _C0/CMP #$05/BCS __ZAP_e/LDA _V1/BPL __ZAP_b/__ZAP_e:/STA _V2',
    # _move_out: A is relied on, but the loop in front of it compares in Y
    '6502: LDX #$00/STX _C0/STX _C1/LDX _V3/BEQ __ZAP_q/LDA _V1/STA _V0/JMP __ZAP_b/__ZAP_q:/__ZAP_a:/LDA #$07/STA _V1/INC _C0/LDA _C0/CMP #$03/BCC __ZAP_a/__ZAP_b:/'
    'LDA _C0/STA _V2/LDA _C0/STA _ARR/INC _C1/LDX _C1/CPX #$03/BCC __ZAP_b',
    # _compare_in_index: TAY on one way and TAX on the other, TAY on both; A is the result of the function; a call between; two other
    # ways with a computed value; a label that is called; _keep wants Y in the same pass, too
    '6502: LDA _V0/CMP #$05/BCS __ZAP_a/TAY/LDA #$01/STA _ARR,Y/JMP __ZAP_b/__ZAP_a:/TAX/LDA #$02/STA _ARR,X/__ZAP_b:',
    '6502: LDA _V0/CMP #$05/BCS __ZAP_a/TAY/LDA #$01/STA _ARR,Y/JMP __ZAP_b/__ZAP_a:/TAY/LDA #$02/STA _ARR,Y/__ZAP_b:',
    '6502: _F0:/LDA _V0/CMP #$05/BCS __ZAP_a/TAY/LDA #$01/STA _ARR,Y/__ZAP_a:/RTS/_MAIN:/JSR _F0/STA _V2/RTS',
    '6502: _F0:/LDX _V3/BEQ __ZAP_r/LDA #$09/__ZAP_r:/RTS/_MAIN:/LDA _V0/CMP #$05/BCS __ZAP_a/JSR _F0/TAY/LDA #$07/STA _ARR,Y/__ZAP_a:/RTS',
    '6502: LDX _V0/BMI __ZAP_u/LDA _V1/CLC/ADC _V2/JMP __ZAP_t/__ZAP_u:/LDA _V2/SEC/SBC _V3/JMP __ZAP_t/__ZAP_a:/LDA _C0/CMP #$03/BCS __ZAP_e/__ZAP_t:/TAY/LDA #$07/'
    'STA _ARR,Y/INC _C0/JMP __ZAP_a/__ZAP_e:/STX _V3',
    '6502: _F0:/LDA _V0/CMP #$05/BCS __ZAP_e/_F1:/TAY/LDA #$01/STA _ARR,Y/__ZAP_e:/RTS/_MAIN:/JSR _F0/LDA _V1/JSR _F1/RTS',
    '6502: LDA #$04/STA _C1/__ZAP_a:/LDY _C0/LDA #$07/STA _ARR,Y/LDA _V1/CMP #$05/BCS __ZAP_x/TAY/LDA #$09/STA _ARR,Y/JMP __ZAP_e/__ZAP_x:/INC _C0/LSR _C1/'
    f'BNE __ZAP_a/__ZAP_e:/{LAST_A}',
    # _keep: a branch at the head; entered only by a branch; the flags are needed at the head; a call changes the counter behind the test
    '6502: LDA #$00/STA _C0/LDX _V0/__ZAP_a:/BEQ __ZAP_c/INC _V1/__ZAP_c:/LDY _C0/LDA #$07/STA _ARR,Y/LDX _V3/STX _V2/INC _C0/LDA _C0/CMP #$03/BCC __ZAP_a',
    '6502: LDA #$00/STA _C0/LDX _V0/BMI __ZAP_a/JMP __ZAP_e/__ZAP_a:/LDY _C0/LDA #$07/STA _ARR,Y/LDX _V3/STX _V2/INC _C0/LDA _C0/CMP #$03/BCC __ZAP_a/__ZAP_e:/'
    f'{LAST_A}',
    '6502: LDA #$00/STA _C0/LDA _V3/STA _V1/LDX _V0/__ZAP_a:/PHP/LDY _C0/LDA #$07/STA _ARR,Y/PLA/STA _VOL/LDX _V3/STX _W0/INC _C0/LDA _C0/CMP #$03/BCC __ZAP_a/'
    f'{LAST_A}',
    '6502: _F0:/INC _C0/RTS/_MAIN:/LDA #$00/STA _C0/__ZAP_a:/LDY _C0/LDA _VOL/STA _ARR,Y/LDY _V3/STY _V0/LDA _C0/CMP #$05/BCS __ZAP_e/JSR _F0/JMP __ZAP_a/__ZAP_e:/'
    f'{LAST_A}/RTS',
    # _add_in_register: far from Y; _compare_in_index wants Y in the same pass; a step with its carry, three of them; a part of an
    # address; the flags of the sum are needed
    '6502: LDY _V0/STY _V2/LDA _V0/CLC/ADC #$04/STA _V0',
    '6502: LDY _V0/INY/LDA _V1/STA _ARR,Y/LDA _V1/CMP #$05/BCS __ZAP_e/TAY/LDA #$07/STA _ARR,Y/RTS/__ZAP_e:/LDA _V0/CLC/ADC #$02/STA _V0',
    f'6502: LDY _V0/STY _V2/LDA _V0/CLC/ADC #$01/STA _V0/BCC __ZAP_a/INC _V1/__ZAP_a:/LDA #$07/LDY _V0/STA _ARR,Y/{LAST}',
    '6502: LDY _V0/STY _V2/LDA _V0/CLC/ADC #$03/STA _V0/BCC __ZAP_a/INC _V1/__ZAP_a:',
    f'6502: LDY _V0/STY _V2/LDA _V0/CLC/ADC #<_ARR+3/STA _V0/LDA #$07/LDY _V0/STA _ARR,Y/{LAST_A}',
    '6502: LDY _V0/INY/STY _V2/INC _V1/LDA _V0/CLC/ADC #$01/STA _V0/BEQ __ZAP_a/INC _V3/__ZAP_a:',
    # _borrow_in_register: a part of an address, SBC #5, SBC #1, V is needed; a case of a jump table begins at the label
    '6502: LDY _V0/INY/LDA _V1/STA _ARR,Y/LDA _V0/BNE __ZAP_n/DEC _V2/__ZAP_n:/SEC/SBC #<_ARR/STA _V0',
    '6502: LDY _V0/INY/LDA _V1/STA _ARR,Y/LDA _V0/BNE __ZAP_n/DEC _V2/__ZAP_n:/SEC/SBC #$05/STA _V0',
    '6502: LDY _V0/INY/LDA _V1/STA _ARR,Y/LDA _V0/BNE __ZAP_n/DEC _V2/__ZAP_n:/SEC/SBC #$01/STA _V0',
    '6502: LDY _V0/INY/LDA _V1/STA _ARR,Y/LDA _V0/BNE __ZAP_n/DEC _V2/__ZAP_n:/SEC/SBC #$02/STA _V0/BVC __ZAP_m/INC _V3/__ZAP_m:',
    f'65C02: LDX _V3/BMI __ZAP_u/LDA _V0/LDX #$00/JMP {TABLE}/__ZAP_jumptable_1:/.word __ZAP_n/__ZAP_u:/LDY _V0/INY/LDA _V1/STA _ARR,Y/LDA _V0/BNE __ZAP_n/DEC _V2/'
    f'__ZAP_n:/SEC/SBC #$02/STA _V0/{LAST_A}',
    # _counter_in_free_register: X and Y are needed behind the loop; a loop in another one; entered by a call, too
    '6502: LDA #$00/STA _C0/LDY _V0/LDX _V1/__ZAP_a:/INC _V3/INC _C0/LDA _C0/CMP #$03/BCC __ZAP_a/STX _V2/STY _V0',
    '6502: LDA #$00/STA _C1/__ZAP_b:/LDA #$00/STA _C0/__ZAP_a:/INC _V0/INC _C0/LDA _C0/CMP #$03/BCC __ZAP_a/INC _C1/LDA _C1/CMP #$04/BCC __ZAP_b',
    f'6502: _F0:/LDA #$00/STA _C0/_F1:/LDA _V1/STA _V2/STA _W0/INC _C0/LDA _C0/CMP #$08/BCC _F1/RTS/_MAIN:/JSR _F0/LDA #$06/STA _C0/JSR _F1/{LAST_A}/RTS',
    # _store_from: X and Y are free only in the loop inside; the flags are needed at the head, behind the constant; the outer loop is
    # entered only by a branch
    '6502: LDA #$04/STA _C0/__ZAP_a:/LDX _VOL/STX _V1/LDY _VOL/STY _V3/LDA #$08/STA _C1/__ZAP_b:/LDA #$07/STA _V0/LDA _V2/STA _ARR/LSR _C1/BNE __ZAP_b/LSR _C0/'
    f'BNE __ZAP_a/{LAST}',
    f'6502: LDA #$04/STA _C0/LDA _V0/__ZAP_a:/BEQ __ZAP_c/INC _V3/__ZAP_c:/LDA #$05/STA _V1/LDA _V2/STA _W1/LSR _C0/BNE __ZAP_a/{LAST}',
    '6502: LDA #$04/STA _C0/__ZAP_a:/LDA _V0/BMI __ZAP_u/LDA #$05/STA _V1/JMP __ZAP_t/__ZAP_u:/LDA _V3/STA _V2/__ZAP_t:/BMI __ZAP_e/INC _V0/__ZAP_e:/LSR _C0/'
    f'BNE __ZAP_a/{LAST_A}',
    '6502: LDA #$04/STA _C0/LDX _V0/BMI __ZAP_a/JMP __ZAP_e/__ZAP_a:/LDA #$08/STA _C1/__ZAP_b:/LDA #$07/STA _V3/LDA _V2/STA _ARR/LSR _C1/BNE __ZAP_b/LSR _C0/'
    f'BNE __ZAP_a/__ZAP_e:/{LAST_A}',
    # Routines: the return address is taken by PLA and with TXS; PHA / PLP; S is read; the flags of A, and writes of any variable, through
    # two calls
    '6502: _F0:/PLA/PLA/RTS/_MAIN:/JSR _F1/STX _V3/STY _V0/RTS/_F1:/LDX _V1/LDY _V2/JSR _F0/LDX #$09/LDY #$09/RTS',
    '6502: _F0:/TSX/INX/INX/TXS/RTS/_MAIN:/JSR _F1/STY _V0/RTS/_F1:/LDY _V2/JSR _F0/LDY #$09/RTS',
    '6502: _F0:/LDX #$00/PHA/PLP/RTS/_MAIN:/LDA _V0/AND #$FD/JSR _F0/BNE __ZAP_a/INC _V1/__ZAP_a:/RTS',
    '6502: _F0:/PHA/TSX/LDA $0101,X/STA _V1/PLA/LDA #$00/RTS/_MAIN:/LDA _V0/JSR _F0/STA _V2/RTS',
    '6502: _F0:/PHA/LDA _V1/STA _V2/PLA/RTS/_F1:/JSR _F0/BMI __ZAP_a/INC _V3/__ZAP_a:/RTS/_MAIN:/LDA _V0/JSR _F1/LDA #$00/STA _W0/RTS',
    '6502: _F0:/[/inc _v0*1/]/RTS/_F1:/JSR _F0/INC _V3/RTS/_MAIN:/LDA #$05/STA _V0/JSR _F1/LDA _V0/STA _V2/RTS',
    # interrupt handlers: a routine of them writes; one ends in the system; BRK does not end one
    '6502: _F0:/LDA #$05/STA _V0/RTS/_IRQ:/PHA/JSR _F0/PLA/RTI/_MAIN:/LDA #$00/STA _V0/__ZAP_a:/LDA _V0/BEQ __ZAP_a/STA _V1/RTS',
    '6502: _IRQ:/LDA _V0/STA _V1/LDA #$00/STA _V2/LDX #$03/JMP _OUTSIDE/_MAIN:/LDA #$00/STA _V1/LDA #$05/STA _V0/__ZAP_a:/LDA _V1/CMP #$05/BNE __ZAP_a/LDA #$07/'
    'STA _V0/__ZAP_b:/LDA _V1/CMP #$07/BNE __ZAP_b/RTS',
    '6502: LDX _V0/STX _V1/BMI __ZAP_a/INC _V3/__ZAP_a:/LDX _V1/STX _V2/LDA _V3/BRK',
    # code that nobody knows is called: it uses the variables whose address it has; it gets the registers
    '6502: LDA #$05/STA _V0/JSR _OUTSIDE/LDA #$05/STA _V0/STA _V1',
    '6502: _F0:/JMP _OUTSIDE/_MAIN:/LDX #$05/LDY #$06/LDA _V0/JSR _F0/STX _V0/RTS',
    # jump tables: what is known in front of them and needed behind them, also with LDA table,X; a jump behind a label has no table, nor has
    # JMP label; a routine and an interrupt handler with a table; a loop entered only through a table, a loop around one
    f'65C02: LDY _V0/STY _V1/{CASE}/JMP {TABLE}/__ZAP_a:/LDY _V0/STY _V2/JMP __ZAP_e/__ZAP_b:/STY _W0/__ZAP_e:/INC _W1/RTS/{CASES}',
    f'6502: LDY _V0/STY _V1/{CASE}/LDA __ZAP_jumptable_1,X/STA _Q/LDA __ZAP_jumptable_1+1,X/STA _Q+1/JMP (_Q)/__ZAP_a:/LDY _V0/STY _V2/JMP __ZAP_e/__ZAP_b:/STY _W0/'
    f'__ZAP_e:/INC _W1/RTS/{CASES}',
    f'6502: LDY _V0/STY _V1/{CASE}/LDA __ZAP_jumptable_1,X/STA _Q/LDA __ZAP_jumptable_1+1,X/STA _Q+1/JMP (_Q)/__ZAP_a:/LDA #<_F0/STA _Q/LDA #>_F0/STA _Q+1/LDX _V2/'
    f'JMP __ZAP_c/__ZAP_c:/JMP (_Q)/__ZAP_b:/STY _W0/RTS/_F0:/STX _W1/STY _W1+1/RTS/{CASES}',
    '6502: LDX _V0/LDY #$00/LDA __ZAP_jumptable_1+2/CMP __ZAP_jumptable_1+3/BEQ __ZAP_c/LDA __ZAP_jumptable_1+2/JMP __ZAP_c/__ZAP_a:/__ZAP_b:/INC _V1/RTS/__ZAP_c:/'
    f'STX _V3/RTS/{CASES}',
    f'65C02: _F0:/{CASE}/JMP {TABLE}/__ZAP_a:/INC _V2/RTS/__ZAP_b:/INC _W0/RTS/_MAIN:/LDY #$05/STY _V0/JSR _F0/LDY _V0/STY _V1/LDY #$05/STY _W1/RTS/{CASES}',
    f'65C02: _IRQ:/PHA/PHX/INC _V0/{CASE}/JMP {TABLE}/__ZAP_a:/INC _V2/__ZAP_b:/PLX/PLA/RTI/_MAIN:/LDA _V0/STA _V1/LDX #$14/__ZAP_c:/DEX/BNE __ZAP_c/LDX _V0/STX _W0/'
    f'RTS/{CASES}',
    f'65C02: LDA #$00/STA _C0/TAX/JMP {TABLE}/__ZAP_jumptable_1:/.word __ZAP_a/__ZAP_a:/LDA #$00/STA _C1/__ZAP_b:/LDA #$05/STA _V1/STA _V2/INC _C1/LDX _C1/CPX #$03/'
    f'BCC __ZAP_b/INC _C0/LDA _C0/CMP #$02/BCC __ZAP_a/{LAST}',
    f'65C02: LDA #$00/STA _C0/__ZAP_l:/LDA _C0/AND #$01/ASL A/TAX/JMP {TABLE}/__ZAP_a:/INC _V1/JMP __ZAP_n/__ZAP_b:/INC _V2/__ZAP_n:/INC _C0/LDA _C0/CMP #$06/'
    f'BCC __ZAP_l/{LAST_A}/RTS/{CASES}',
    # _transfers_of_a: the test stands right in front of a label.  A label whose address is used is entered with another X.  RTS as a jump
    # to a routine that changes X
    '6502: LDA _V0/__ZAP_a:/TAY/LDA #$07/STA _ARR,Y',
    '6502: _F0:/LDX #$05/_F1:/STX _V1/LDX #$05/STX _V2/RTS/_MAIN:/JSR _F0/LDA #<_F1/STA _Q/LDA #>_F1/STA _Q+1/LDX #$09/JSR __ZAP_c/RTS/__ZAP_c:/JMP (_Q)',
    '6502: _F0:/LDA #>(_F1-1)/PHA/LDA #<(_F1-1)/PHA/RTS/_F1:/LDX #$09/RTS/_MAIN:/LDX #$05/STX _V0/JSR _F0/LDX #$05/STX _V1/RTS',
    # blocks: one jumps into another one; a label without @ in a block; regopt: what the block behind a segment reads, when the segment changed
    '6502: LDY #$05/LDA #$07/STA _V0/[/ldx _v1/bpl foo/]/LDY _V2/STY _V3/RTS/[/foo:/sty _v3/lda _v0/sta _v2/rts/]',
    '6502: LDX #$05/LDY _V2/BMI __ZAP_u/[/ldy #7/foo:/sty _v0/]/LDX #$05/STX _V1/RTS/__ZAP_u:/[/ldx #9/jmp foo/]',
    '6502: LDA #$05/STA _V0/LDY _V2/LDX _V1/[/lda _v0/sta _v1/sty _v3/]/LDA #$07/STA _V0/LDY #$01/STY _W0',
    # a loop entered only by a call: the loop inside of it, a constant in it
    f'6502: _F0:/LDA #$08/STA _C1/__ZAP_b:/LDY #$05/STY _V3/LSR _C1/BNE __ZAP_b/LSR _C0/BNE _F0/RTS/_MAIN:/LDA #$04/STA _C0/JSR _F0/{LAST_A}/RTS',
    f'6502: _F0:/INC _V3/_F1:/LDA #$05/STA _V1/LDA _V2/STA _W1/LSR _C0/BNE _F1/LDY _V3/STY _V0/RTS/_MAIN:/LDA #$04/STA _C0/JSR _F0/LDA #$03/STA _C0/JSR _F1/{LAST}/RTS',
    # _move_out: in an outer loop, Y = v0 behind the second loop, but not any more when its LDY #5 stands in front of it
    '6502: LDA #$02/STA _C2/LDA _V3/AND #$01/STA _C0/LDY _V0/STY _W0+1/__ZAP_o:/LDA _VOL/STA _W1+1/LDA #$00/STA _C1/LDX _V1/BMI __ZAP_l/LDY _V2/STY _W0/__ZAP_l:/'
    'LDY _V0/STY _W1/INC _C1/LDA _C1/CMP #$03/BCC __ZAP_l/__ZAP_a:/LDA _C0/BEQ __ZAP_x/LDY #$05/STY _V0/DEC _C0/JMP __ZAP_a/__ZAP_x:/LSR _C2/BNE __ZAP_o',
    # _borrow_in_register: a label that is called; an element; Y is wanted by _compare_in_index in the same pass.  _add_in_register: the
    # carry of a sum, but Y is not the variable
    '6502: _F0:/LDY _V0/INY/LDA _V1/STA _ARR,Y/LDA _V0/BNE _F1/DEC _V2/_F1:/SEC/SBC #$02/STA _V0/LDY _V3/STY _W0/RTS/_MAIN:/JSR _F0/LDA #$09/JSR _F1/RTS',
    '6502: LDX _V3/LDY _V0/INY/LDA _V1/STA _ARR,Y/LDA _V0/BNE __ZAP_n/DEC _V2/__ZAP_n:/SEC/SBC #$02/STA _ARR,X',
    '6502: LDY _V0/INY/LDA _V1/STA _ARR,Y/LDA _V3/CMP #$05/BCS __ZAP_e/TAY/LDA #$07/STA _ARR,Y/RTS/__ZAP_e:/LDA _V0/BNE __ZAP_n/DEC _V2/__ZAP_n:/SEC/SBC #$02/STA _V0',
    '6502: LDA _V0/ORA #$FD/STA _V0/LDY _V0/INY/STY _V2/LDA _VOL/STA _V3/LDA _V0/CLC/ADC #$02/STA _V0/BCC __ZAP_a/INC _V1/__ZAP_a:',
    # a jump table in front of another segment and of a routine
    f'65C02: {CASE}/JMP {TABLE}/__ZAP_a:/JSR _F0/RTS/__ZAP_b:/INC _W0/RTS/{CASES}/.segment "CODE"/_F0:/LDA _V0/TAX/STA _V1/RTS',
    # Routines: one changes what its caller has pushed; PLP makes C of a register; a loop pushes; PHA / PHP; two different values pushed
    '6502: _F0:/TSX/LDA #$07/STA $0103,X/RTS/_F1:/PHA/JSR _F0/PLA/RTS/_MAIN:/LDA #$05/JSR _F1/STA _V1/LDA #$05/STA _V2/RTS',
    '6502: _F0:/PHA/PLP/RTS/_MAIN:/LDA _V0/JSR _F0/BCC __ZAP_a/INC _V1/__ZAP_a:/LDA #$00/STA _V2/RTS',
    '6502: _F0:/LDX #$03/BIT _V3/BMI __ZAP_a/INC _W0/__ZAP_a:/PHA/DEX/BNE __ZAP_a/PHP/PLP/PLA/PLA/PLA/RTS/_MAIN:/LDX _V1/LDY #$05/LDA _V0/JSR _F0/STA _V1/STY _V2/RTS',
    '6502: _F0:/PHA/PHP/INC _V3/PLP/PLA/RTS/_MAIN:/LDX #$05/STX _V0/LDA _V2/JSR _F0/BCC __ZAP_a/LDX #$05/STX _V1/__ZAP_a:/STA _W0/RTS',
    '6502: _F0:/LDX _V3/BMI __ZAP_a/LDA #$07/PHA/JMP __ZAP_b/__ZAP_a:/PHA/__ZAP_b:/PLA/RTS/_MAIN:/LDA #$05/JSR _F0/STA _V1/LDA #$05/STA _V2/RTS',
    # a local variable of a procedure (its place is lost at the RTS) that has the value already
    '6502: _PROC0:/_PROC0$K = __LVSLOT_1/LDA _VOL/STA _PROC0$K/LDX _V0/BMI __ZAP_a/LDY _V3/CPY _PROC0$K/BCS __ZAP_a/INC _V2/__ZAP_a:/STA _PROC0$K/LDA _V3/CLC/'
    'ADC _PROC0$K/STA _V1/RTS/_MAIN:/JSR _PROC0/RTS',
    # MATH0 at the RTS: needed behind the call; for an asm block that calls a function with 4 bytes, with 2 bytes; not needed at the end
    '6502: _MAIN:/JSR _PROC0/LDA __MATH0/STA _V0/RTS/_PROC0:/LDA _V1/STA __MATH0/RTS',
    '6502: _MAIN:/[/jsr _F2/lda __MATH0/sta _v0/]/RTS/_F2:/LDA _V1/STA __MATH0/RTS',
    '6502: _MAIN:/[/jsr _F0/]/RTS/_F0:/LDA _V1/STA __MATH0/CLC/ADC _V2/STA _V0/RTS',
    '6502: _MAIN:/JSR _PROC0/LDA _V1/STA __MATH0/CLC/ADC _V2/STA _V0/RTS/_PROC0:/LDA _V1/STA __MATH0/INC _V1/RTS',
    # ... an asm block jumps to a function with 2 bytes, whose RTS returns to the caller of the block (seed 919003)
    '6502: _MAIN:/JSR _PROC0/LDA __MATH0/STA _V0/RTS/_PROC0:/[/jmp _F0/]/_F0:/LDA _V1/STA __MATH0/RTS',
    # ... the RTS of an asm block, behind its call of such a function, returns to code that reads MATH0 (seed 1217523)
    '6502: _MAIN:/JSR _PROC0/LDA __MATH0/STA _V0/RTS/_PROC0:/[/jsr _F0/rts/]/_F0:/LDA _V1/STA __MATH0/RTS',
    # _store_bytes_early: the low byte, the high byte and the flags of the low byte are used once more behind the stores
    f'6502: {SUM}/TAY/{HIGH}/{WORD}/STA _V3',
    f'6502: {SUM}/TAY/{HIGH}/{WORD}/INC _V3/STX _V2',
    f'6502: {SUM}/TAY/{HIGH}/{WORD}/BNE __ZAP_a/INC _V3/__ZAP_a:',
]
# For jumps.py, the seeds from 3 000 001: code that nothing reaches behind the jump that a branch takes over; a branch to an RTS in front of
# another RTS; jumps to code outside of the program
JUMP_SHAPES = [
    '6502: LDA _V0/BEQ __ZAP_a/JMP __ZAP_b/INC _V1/__ZAP_a:/INC _V2/__ZAP_b:/INC _V3',
    '6502: LDA _V0/BEQ __ZAP_a/INC _V1/BNE __ZAP_b/RTS/__ZAP_a:/INC _V2/__ZAP_b:/RTS',
    '6502: LDA _V0/BEQ __ZAP_a/JMP _OUTSIDE/__ZAP_a:/INC _V1/LDA _V2/BEQ __ZAP_b/RTS/__ZAP_b:/JMP _OUTSIDE',
]


# (65C02, lines) of one of the shapes; `[` and `]` are the ends of an asm block.
def shape_program(shape):
    cpu, body = shape.split(': ', 1)
    marks = {'[': '; ASM_BLOCK_BEGIN', ']': '; ASM_BLOCK_END'}
    lines = [marks.get(part, part if part.endswith(':') else '\t' + part) for part in body.split('/') if part]
    return cpu == '65C02', ['\tJSR _MAIN', '\tJMP *', *(lines if '_MAIN:' in lines else ['_MAIN:', *lines, '\tRTS'])]


FIXED.update((seed, shape_program(shape)) for first, shapes in ((1_000_101, SHAPES), (3_000_001, JUMP_SHAPES)) for seed, shape in enumerate(shapes, first))


class Gen:
    """One random program."""

    def __init__(self, seed):
        self.r = random.Random(seed)
        self.seed = seed
        self.c02 = self.r.random() < 0.5 if seed not in FIXED else FIXED[seed][0]
        self.label = 0
        self.free = list(COUNTERS)
        self.code = []
        self.routines = []
        self.active = []            # counters of the loops around

    def new(self, name):
        self.label += 1
        return f'__ZAP_{name}_{self.label}'

    def op(self, *lines):
        self.code += ['\t' + ln for ln in lines]

    # Byte variable, often the counter of a loop around (only for reading).
    def src(self):
        if self.active and self.r.random() < 0.4:
            return self.r.choice(self.active)
        return '_VOL' if self.r.random() < 0.03 else self.r.choice(BYTES)

    def imm(self):
        if self.r.random() < 0.1:               # a part of an address: regopt does not know its value
            return self.r.choice(['#<_ARR', '#>_ARR', '#<_V2', '#>_V2', '#>_BIG'])
        return f'#${self.r.choice([0, 0, 0, 1, 1, 2, 5, 0x80, 0xFF]):02X}'

    def straight(self):
        r = self.r
        k = r.randrange(28)
        x = r.choice('AXY')
        if k == 27:
            self.pattern()
        elif k == 26:
            self.rare()
        elif k >= 24:
            self.offset()
        elif k < 4:
            self.op(f'LD{x} {self.imm()}')
        elif k < 8:
            self.op(f'LD{x} {self.src()}')
        elif k < 11:
            self.op(f'ST{x} {r.choice(BYTES)}')
        elif k == 11:
            if r.random() < 0.15:                   # an array in the zero page: STX zp,Y and STY zp,X exist only there
                x = r.choice('XY')
                self.op(f'LD{"XY".replace(x, "")} #${r.randrange(4):02X}', f'ST{x} _ZA,{"XY".replace(x, "")}')
            else:
                self.op(r.choice(['TAX', 'TAY', 'TXA', 'TYA']))
        elif k == 12:
            self.op(r.choice(['INX', 'INY', 'DEX', 'DEY'] + ['INA', 'DEA'] * self.c02))
        elif k == 13:
            self.op(f'{r.choice(["INC", "DEC", "ASL", "LSR", "ROL", "ROR"])} {r.choice(BYTES)}')
        elif k == 14:
            self.op(r.choice(['CLC', 'SEC']), f'{r.choice(["ADC", "SBC"])} {r.choice([self.imm(), self.src()])}')
            if r.random() < 0.15:
                skip = self.new('NO_V')
                self.op(f'{r.choice(["BVC", "BVS"])} {skip}', f'INC {r.choice(BYTES)}')
                self.code.append(skip + ':')
            elif r.random() < 0.3:              # the next byte of the same sum
                self.op(f'STA {r.choice(BYTES)}', f'LD{r.choice("AAX")} {r.choice([self.imm(), self.src()])}',
                        f'{r.choice(["ADC", "SBC"])} {r.choice([self.imm(), self.src()])}')
        elif k == 15:
            self.op(f'{r.choice(["AND", "ORA", "EOR"])} {r.choice([self.imm(), self.src(), "_ARR,X", "_ARR,Y"])}')
        elif k == 16:
            self.op(r.choice(['LDA _ARR,X', 'LDA _ARR,Y', 'LDX _ARR,Y', 'LDY _ARR,X']))
        elif k == 17:
            self.op(f'STA _ARR,{r.choice("XY")}')
        elif k == 18:
            self.op(*([f'LDY {self.r.choice([self.imm(), self.src()])}'] * r.randrange(2)), f'{r.choice(["LDA", "STA"])} (_P),Y')
        elif k == 19:
            self.op(f'{r.choice(["LDA", "STA", "INC", "DEC", "LDX", "STY"])} _VOL')
        elif k == 20 and r.random() < 0.6:          # a pointer to a variable
            if r.random() < 0.4:
                v = r.choice(['_V2', '_V2', '_W0', '_ARR'])
                self.op(f'LDA #<{v}', 'STA _Q', f'LDA #>{v}', 'STA _Q+1')
            self.op('LDY #$00', f'{r.choice(["LDA", "STA"])} (_Q),Y')
        elif k == 20 and self.c02:
            self.op(f'STZ {r.choice(BYTES)}')
        elif k == 21 and r.random() < 0.3:      # a branch between the push and its pull: both paths pull
            skip, join = self.new('PUSHED'), self.new('JOIN')
            self.op('PHA', f'LD{r.choice("AXY")} {self.imm()}')
            self.op(f'{r.choice(["BEQ", "BNE", "BCC", "BCS", "BMI"])} {skip}')
            self.op(f'LDA {self.src()}', 'PLA', f'STA {r.choice(BYTES)}', f'JMP {join}')
            self.code.append(skip + ':')
            self.op('PLA', f'STA {r.choice(BYTES)}')
            self.code.append(join + ':')
        elif k == 21:
            self.op('PHA')
            self.straight()
            self.op('PLA')
        elif k == 22 and self.c02:
            y = r.choice('XY')
            self.op(f'PH{y}')
            self.straight()
            self.op(f'PL{y}')
        elif k == 23:
            self.op(*[f'LDA {self.imm()}'] * r.randrange(2), *([f'ST{r.choice("AXY")} {r.choice(BYTES)}'] * r.randrange(2)),
                    r.choice(['LSR A', 'ASL A', 'ROL A', 'ROR A']), *([f'{r.choice(["ROL", "ROR"])} {r.choice(BYTES)}'] * r.randrange(2)))
        elif self.routines:
            self.op(f'JSR {r.choice(self.routines)}')
        elif r.random() < 0.5:
            block = r.choice(BLOCKS)
            self.code += ['; ASM_BLOCK_BEGIN', *block, '; ASM_BLOCK_END'] + ['\t.segment "CODE"'] * (r.random() < 0.5)
            stored = [ln.split()[1].upper() for ln in block if ln.split()[0] in ('sta', 'stx', 'sty') and ',' not in ln and '(' not in ln]
            if stored and r.random() < 0.7:
                self.op(f'LD{r.choice("AAXY")} {r.choice(stored)}', f'ST{r.choice("AXY")} {r.choice(BYTES)}')

    # The shapes that the rules of regopt.py for code of the compiler look for, with other instructions in between:
    # some of them forbid the rule, the others not.
    def pattern(self):
        r = self.r

        def between():
            for _ in range(r.randrange(3)):
                self.straight()

        def skip_behind(*lines):                    # a branch over the next lines, which the flags of the last one decide
            skip = self.new('else')
            self.op(f'{r.choice(["BEQ", "BNE", "BMI", "BPL"])} {skip}', *lines)
            self.code.append(skip + ':')
        k = r.randrange(6)
        if k == 0:                                  # a result of 16 bits through Y and X (_store_bytes_early)
            w = r.choice(['_W0', '_W1'])
            skip = self.new('else')
            other = [v for v in BYTES if not v.startswith(w)]
            self.op(f'LDA {self.src()}', 'TAY')
            for _ in range(r.randrange(3)):
                if r.random() < 0.7:                # allowed in between
                    self.op(r.choice([f'STA {r.choice(other)}', f'LDA {r.choice(other)}', f'ADC #$01', 'CLC', f'INC {r.choice(other)}',
                                      f'STA {w}+1', f'LDX {self.src()}', 'STA _ARR,X']))
                else:                               # each of them forbids the rule
                    self.op(*r.choice([[f'STA {w}'], [f'LDA {w}'], [f'INC {w}'], ['INY'], ['STA (_P),Y'], ['STA _ARR,Y'], ['LDA (_Q)' if self.c02 else 'LDA (_P),Y'],
                                       [f'LDX #${r.randrange(2):02X}', f'LDA {w},X'], [f'{r.choice(["BEQ", "BCS"])} {skip}'], [f'JMP {skip}']]))
            self.op(f'LDA {r.choice(other)}', 'TAX')
            self.op(*r.choice([['TYA', f'STA {w}', f'STX {w}+1']] * 6 + [['TYA', f'STA {w}', f'STY {w}+1'], ['TYA', f'LDA {w}', f'STX {w}+1'],
                               ['TXA', f'STA {w}', f'STX {w}+1'], ['TYA', f'STA {w}', f'STX {w}'], ['TYA', 'STA _ARR,X', 'STX _ARR+1']]))
            self.op(*r.choice([['LDA #$00', 'LDX #$00', 'LDY #$00']] * 3 + [[], [f'LD{r.choice("AXY")} {w}{r.choice(["", "+1"])}'], ['TXA']]))
            self.code.append(skip + ':')
        elif k == 1:                                # X only carries a value to A (_sink_ldx)
            v = r.choice([self.imm(), self.src(), self.src(), '_ARR,Y', '_VOL'])
            self.op(f'LDX {v}')
            for _ in range(r.randrange(3)):
                self.op(*r.choice([[f'STA {v}' if v[0] == '_' else 'NOP'], [f'INC {v}' if v[0] == '_' and ',' not in v else 'NOP'],
                                   ['STA _ARR,Y'], ['STA (_P),Y'], ['INY'], [f'LDA {self.src()}'], [f'STA {r.choice(BYTES)}']]))
            self.op('TXA', *r.choice([[], [], ['LDX #$00'], [f'STX {r.choice(BYTES)}']]))
        elif k == 2:                                # a load that is stored and moved to X or Y (_load_where_needed)
            to = r.choice('XY')
            self.op(f'LDA {r.choice([self.imm(), self.src(), "_ARR,X", "_ARR,Y"])}')
            for _ in range(r.randrange(3)):
                self.op(r.choice([f'STA {r.choice(BYTES)}', f'STA {r.choice(BYTES)}', f'LD{"XY".replace(to, "")} {self.src()}',
                                  f'INC {r.choice(BYTES)}', f'CP{"XY".replace(to, "")} {self.imm()}', f'CMP {self.src()}',
                                  f'BIT {self.src()}', 'CLC']))
            self.op(f'TA{to}')
            if r.random() < 0.5:
                skip_behind(f'INC {r.choice(BYTES)}')
        elif k == 3:                                # one constant stored again and again (_constant_in_free_register)
            n = self.imm()
            for _ in range(r.randrange(2, 4)):
                self.op(f'LDA {n}', *[f'STA {r.choice(BYTES)}' for _ in range(r.randrange(1, 3))])
                if r.random() < 0.5:
                    self.op(r.choice([f'LDA {self.src()}', f'STA {r.choice(BYTES)}', f'LD{r.choice("XY")} {self.src()}', 'INX',
                                      f'ST{r.choice("XY")} {r.choice(BYTES)}', 'TXA', 'TAY', f'LDA _ARR,{r.choice("XY")}']))
            self.op(*r.choice([['LDA #$00', 'LDX #$00', 'LDY #$00']] * 3 + [[], [f'ST{r.choice("XY")} {r.choice(BYTES)}'], ['TXA'], ['TYA']]))
        elif k == 4:                                # a variable changed in memory and loaded again (INC m / LDY m)
            v = r.choice([*BYTES, '_VOL', '_ARR', '_ARR,X'])
            self.op(f'LD{r.choice("XY")} {v.replace(",X", "")}')
            between()
            again = ['LDY', 'LDX', 'DEC', 'INC']
            self.op(f'{r.choice(["INC", "DEC"])} {v}', f'{r.choice(again)} {v.replace(",X", "")}' if v[:4] != '_ARR' or r.random() < 0.5
                    else r.choice(['LDY _ARR,X', 'LDX _ARR,Y', 'INC _ARR,X', 'DEC _ARR,X']))
            if r.random() < 0.4:                    # the flags of the last one are used
                skip_behind(f'INC {r.choice(BYTES)}')
        else:                                       # a pull of the value A has again, with other flags (PHA / PLA)
            self.op('PHA', r.choice([f'CPX {self.imm()}', f'CPY {self.src()}', f'BIT {self.src()}', f'INC {r.choice(BYTES)}',
                                     'TAX', f'LDY {self.imm()}']), r.choice(['PLA', 'PLA', 'PLX', 'PLY'] if self.c02 else ['PLA']))
            skip_behind(f'INC {r.choice(BYTES)}')

    # Forms that the compiler writes rarely or never; regopt treats each of them on its own.
    def rare(self):
        r = self.r
        forms = [[f'BIT {self.src()}'], ['CLV'], ['NOP'], [r.choice(['SEI', 'CLI'])],
                 [f'{r.choice(["INC", "DEC", "ASL", "LSR", "ROL", "ROR"])} _ARR,X', *r.choice([[], [f'{r.choice(["LDY", "INC", "DEC", "ADC", "CMP"])} _ARR']])],
                 # an access through a pointer to the volatile variable, marked as the compiler marks it
                 ['LDY #$00', f'{r.choice(["LDA", "STA"])} (_R),Y\t; volatile access'],
                 [f'LDA {self.imm()}', f'{r.choice(["AND", "ORA", "EOR", "ADC", "CMP"])} _VOL']]
        if self.c02:
            forms += [[f'{r.choice(["INC", "DEC"])} A'], [f'BIT {self.imm()}'], [f'{r.choice(["TRB", "TSB"])} {r.choice(BYTES)}'],
                      [f'{r.choice(["LDA", "STA"])} (_R)\t; volatile access']]
        if r.random() < 0.2:
            self.op('PHP')
            self.straight()
            self.op('PLP')
        elif r.random() < 0.1:                      # N and Z of BIT can be 1 together, and come back with PLP: BNE, then BMI
            skip = self.new('else')
            self.op(f'BIT {self.src()}', 'PHP', f'LDA {self.imm()}', 'PLP', f'BNE {skip}', f'BMI {skip}', f'INC {r.choice(BYTES)}')
            self.code.append(skip + ':')
        elif r.random() < 0.15:                     # code behind a JMP that nothing reaches, in the same segment
            skip = self.new('else')
            self.op(f'JMP {skip}')
            self.straight()
            self.code.append(skip + ':')
        else:
            self.op(*r.choice(forms))

    # An offset that walks through an element in a register and then moves in memory.
    def offset(self):
        r = self.r
        v, w, x = r.choice(BYTES[:6]), r.choice(BYTES), r.choice('YYX')
        skip = self.new('INC_WORD')
        self.op(f'LD{x} {v}')
        for _ in range(r.randrange(4)):
            self.op(*r.choice([[], [f'LDA _ARR,{x}'], [f'STA _ARR,{x}'], [f'ST{x} {w}']]), r.choice([f'IN{x}', f'IN{x}', f'DE{x}']))
        n, up = r.choice([1, 2, 2, 4, 4, 5]), r.random() < 0.6
        if not up and r.random() < 0.5:
            self.op(f'LDA {v}', f'BNE {skip}', *r.sample(['DEC ' + w, 'DEC _V3', 'INC _V1'], r.randrange(1, 3)))
            self.code.append(skip + ':')
            self.op('SEC', f'SBC #${n:02X}', f'STA {v}')
        else:
            self.op(f'LDA {v}', 'CLC' if up else 'SEC', f'{"ADC" if up else "SBC"} #${n:02X}', f'STA {v}')
            if r.random() < 0.7:
                self.op(f'{r.choice(["BNE", "BCC" if up else "BCS"])} {skip}', f'{"INC" if up else "DEC"} {w}')
                self.code.append(skip + ':')
        if r.random() < 0.8:
            self.op(r.choice([f'LD{x} {v}', f'LD{x} {v}', f'LD{x} {self.imm()}', 'LDA #$00']))

    def test(self):
        """Sets the flags (sometimes it does not)."""
        r = self.r
        x = r.choice('AXY')
        if r.random() < 0.8:
            self.op(f'LD{x} {self.src()}')
        if r.random() < 0.7:
            self.op(f'{dict(A="CMP", X="CPX", Y="CPY")[x]} {r.choice([self.imm(), self.imm(), self.src()])}')

    def branch(self, target):
        self.op(f'{self.r.choice(["BEQ", "BNE", "BCC", "BCS", "BMI", "BPL"])} {target}')

    def block(self, depth, exits=()):
        for _ in range(self.r.randrange(1, 6)):
            k = self.r.randrange(12)
            if self.seed > JUMPS and self.r.random() < 0.03:
                self.distance()
            elif k < 8 or depth == 0:
                self.straight()
            elif k == 8:
                other, end = self.new('else'), self.new('endif')
                self.test()
                self.branch(other)
                self.block(depth - 1, exits)
                if self.r.random() < 0.5:
                    self.op(*self.r.choice([[f'JMP {end}'], [f'JMP {end}'], ['SEC', f'BCS {end}'], ['CLC', f'BCC {end}']]))
                    self.code.append(other + ':')
                    self.block(depth - 1, exits)
                    self.code.append(end + ':')
                else:
                    self.code.append(other + ':')
            elif k == 9 and exits:
                self.test()
                self.branch(self.r.choice(exits))
            elif self.free:
                self.loop(depth - 1)

    def loop(self, depth):
        r = self.r
        c = self.free.pop()
        if self.free and r.randrange(5) == 0:
            self.word_loop(depth, c, self.free.pop())
            return
        head, cond, end = self.new('for_body'), self.new('for_next'), self.new('endfor')
        n = r.randrange(1, 5)
        kind = r.randrange(5)
        reg = r.choice('AAAXY')
        cp = {'A': 'CMP', 'X': 'CPX', 'Y': 'CPY'}[reg]
        start = r.choice([0, 0, 1])
        self.op(f'LDA #${n if kind == 3 else start:02X}', f'STA {c}')
        first = r.choice(['', '', f'LDY {c}', f'LDX {c}', f'LDA {c}', 'TAY', 'LDY #$00', 'LDA #$01', f'LDA {r.choice(BYTES)}'])
        # an offset that is loaded at the beginning of the loop and moved at its end
        walker = self.free.pop() if self.free and r.random() < 0.35 else None
        if walker:
            self.op(f'LDA #${r.choice([0, 0, 2, 16]):02X}', f'STA {walker}')
            if r.random() < 0.5:
                self.op(f'LDA #${n if kind == 3 else start:02X}')

        def body():
            self.active.append(c)
            if first:
                self.op(first)
            if walker:
                x = r.choice('YYX')
                self.op(f'LD{x} {walker}', *r.choice([[], ['LDA #$00']]), r.choice([f'STA _ARR,{x}', f'LDA _ARR,{x}', f'ADC _ARR,{x}']),
                        *r.choice([[], [f'STA _ARR+1,{x}']]))
            self.block(depth if not walker or r.random() < 0.4 else 0, (cond, end))
            if walker:
                up = r.random() < 0.7
                self.op(f'LDA {walker}', 'CLC' if up else 'SEC', f'{"ADC" if up else "SBC"} #${r.choice([1, 2, 2, 4, 5, 8, 12]):02X}', f'STA {walker}')
            self.active.pop()
        if kind == 2:                       # the condition at the beginning
            self.code.append(cond + ':')
            self.op(f'LD{reg} {c}', f'{cp} #${n:02X}', f'BCS {end}', *(['INC ' + c] * (early := r.randrange(2))))
            body()
            if not early:
                # CONTINUE would skip the step: the loop is left through `end` only
                self.code = [ln for ln in self.code]
                self.op(f'INC {c}')
            self.op(f'JMP {cond}')
        else:
            if kind == 1:                   # entered at the condition
                self.op(f'JMP {cond}')
            self.code.append(head + ':')
            body()
            if kind != 1:
                self.code.append(cond + ':')
            if kind == 3:
                self.op(f'DEC {c}', *r.choice([[], [f'LD{reg} {c}']]), f'BNE {head}')
            else:
                self.op(f'INC {c}')
                if kind == 1:
                    self.code.append(cond + ':')
                if reg == 'A' and r.random() < 0.3:         # the test changes what it has loaded
                    self.op(f'LDA {c}', 'ORA #$40', f'CMP #${n + 0x40:02X}', f'BCC {head}')
                else:
                    self.op(f'LD{reg} {c}', f'{cp} #${n:02X}', f'BCC {head}')
        self.code.append(end + ':')

    # A counter of two bytes that passes the end of a page: $FE, $FF, $100, $101.
    def word_loop(self, depth, c, d):
        r = self.r
        head, cond, end, carry = self.new('for_body'), self.new('for_next'), self.new('endfor'), self.new('INC_WORD')
        low, high = r.choice('AAXY'), r.choice('AAXY')
        cp = {'A': 'CMP', 'X': 'CPX', 'Y': 'CPY'}
        self.op('LDA #$FE', f'STA {c}', 'LDA #$00', f'STA {d}')
        self.code.append(head + ':')
        self.active += [c, d]
        if r.randrange(2):
            self.op(r.choice([f'LDY {c}', f'LDX {c}', f'LDA {c}', 'LDA #$01']))
        self.block(depth, (cond, end))
        self.active = self.active[:-2]
        self.code.append(cond + ':')
        self.op(f'INC {c}', f'BNE {carry}', f'INC {d}')
        self.code.append(carry + ':')
        self.op(f'LD{low} {c}', f'{cp[low]} #${r.randrange(3):02X}', f'BNE {head}',
                f'LD{high} {d}', f'{cp[high]} #$01', f'BNE {head}')
        self.code.append(end + ':')

    def routine(self, name):
        r = self.r
        self.code.append(name + ':')
        start = len(self.code)
        save = r.choice(['', '', 'A', 'AX', 'AY', 'AXY', 'X', 'Y'])
        if save:
            self.op('PHA')
            for x in save.replace('A', ''):
                self.op(f'T{x}A', 'PHA')
        for _ in range(r.randrange(1, 3)):
            self.block(r.randrange(0, 3))
            if not save and r.random() < 0.25:          # return in the middle
                skip = self.new('else')
                self.test()
                self.branch(skip)
                self.op('RTS')
                self.code.append(skip + ':')
        if save:
            for x in reversed(save.replace('A', '')):
                self.op('PLA', f'TA{x}')
            self.op('PLA')
        if self.routines and r.random() < 0.2:
            self.op(f'JMP {r.choice(self.routines)}')
        else:
            self.op('RTS')
        if r.random() < 0.3:                            # the same routine written by the user
            self.code[start:] = ['; ASM_BLOCK_BEGIN', *(ln.lower() for ln in self.code[start:] if ln[0] != ';'), '; ASM_BLOCK_END']
        elif r.random() < 0.2:                          # a block in the middle
            at = r.choice([i for i in range(start, len(self.code) + 1)
                           if self.code[:i].count('; ASM_BLOCK_BEGIN') == self.code[:i].count('; ASM_BLOCK_END')])
            self.code[at:at] = ['; ASM_BLOCK_BEGIN', *r.choice(BLOCKS), '; ASM_BLOCK_END']
        self.routines.append(name)

    # Code that makes the way of a branch over it long: 90 to 130 bytes.
    def distance(self):
        n = self.r.randrange(90, 131)
        self.op(*['INC _BIG'] * (n // 3), *['INX'] * (n % 3))

    def program(self):
        if self.seed in FIXED:
            return list(FIXED[self.seed][1])
        self.op('JSR _MAIN', 'JMP *')
        for i in range(self.r.randrange(0, 5)):
            self.routine(f'_F{i}')
        self.code.append('_MAIN:')
        for _ in range(self.r.randrange(1, 4)):
            self.block(3)
        self.op('RTS')
        if self.seed > JUMPS:
            short = self.code
            self.code = self.far_branches(short, 0.5)
            if out_of_reach(self.code):
                self.code = self.far_branches(short, 1)
        elif self.seed % 8 == 3:            # a variable that no caller needs at the end (the blocks use _v2)
            self.code = [line.replace('_V2', '__MATH0') for line in self.code]
        return self.code

    # Bxx far → B~xx near / JMP far / near:, as the compiler writes a branch whose distance it does not know.
    def far_branches(self, lines, share):
        result, inside = [], False
        for line in lines:
            inside = line != '; ASM_BLOCK_END' and (inside or line == '; ASM_BLOCK_BEGIN')
            op, _, target = line.strip().partition(' ')
            if op in BRANCH and not inside and self.r.random() < share:
                near = self.new('near')
                flag, value = BRANCH[op]
                other = next(name for name, known in BRANCH.items() if known == (flag, 1 - value))
                result += [f'\t{other} {near}', f'\tJMP {target}', near + ':']
            else:
                result.append(line)
        return result


# Instructions of a block that are written as data, for which nobody knows what they do: opcode → operation, mode.
AS_DATA = {0xE6: ('INC', 'abs'), 0x86: ('STX', 'abs'), 0xA2: ('LDX', 'imm')}
NAME = re.compile(r'(?<![\w$%])[@A-Za-z_*][\w$@]*')


# The program: instructions (op, mode, argument; a jump has the number of an instruction), {label: address}, {address of a label:
# number of its instruction}, the bytes of the tables, variables whose address is used.
# A scope of `@` labels is one asm block (the same block can occur twice).
def assemble(lines):
    found, labels, starts, equates, tables, waiting, exported, scope = [], {}, {}, {}, [], [], [], 0

    def full(text):                                     # `@` labels with their scope
        return re.sub(r'@\w+', lambda m: f'{m.group()}{scope}', text)

    def value(text):                        # a sum of numbers and names, also `<` / `>` of it
        part = {'<': 0, '>': 8}.get(text[0])
        if part is not None:
            return value(text[1:]) >> part & 255
        term = NAME.sub(lambda m: str(address(m.group())), text)
        return int(term) if term.isdigit() else eval(term.replace('$', '0x').replace('%', '0b'), {})

    def address(name):                                  # the names of the compiler are in upper case, blocks may write them in lower case
        spelling = name if name in equates or name in labels else name.upper()
        return value(equates[spelling]) if spelling in equates else ADDR[spelling] if spelling in ADDR else labels[spelling]
    for line in lines:
        scope += line.strip() == '; ASM_BLOCK_BEGIN'
        code = full(line.partition(';')[0].strip())
        exported += line.partition('; ZAP_EXPORTS ')[2].replace(',', ' ').split()
        if '=' in code:
            name, _, expression = code.partition('=')
            equates[name.strip()] = expression.replace(' ', '')
        elif code.endswith(':'):
            labels[code[:-1]] = LABELS + len(labels)
            starts[LABELS + len(labels) - 1] = len(found)
            waiting.append(code[:-1])
        elif code.startswith('.word'):
            labels.update((name, TABLES + 2 * len(tables)) for name in waiting)
            tables += code[5:].replace(' ', '').split(',')
        elif code.startswith('.byte'):
            opcode, operand = code[5:].split(',')
            found.append((*AS_DATA[value(opcode.strip())], operand.strip()))
            waiting = []
        elif code and code[0] != '.':                   # (.segment)
            op, _, operand = code.partition(' ')
            op, o = op.upper(), re.sub(r'(,[xy]\)?|^a|\),y)$', lambda m: m.group().upper(), operand.replace(' ', ''))
            mode = ('imp' if o in ('', 'A') else 'imm' if o[0] == '#' else 'indy' if o.endswith('),Y') else 'indx' if o.endswith(',X)')
                    else 'ind' if o[0] == '(' and o[-1] == ')' else 'absx' if o.endswith(',X') else 'absy' if o.endswith(',Y') else 'abs')
            o = {'imm': o[1:], 'indy': o[1:-3], 'indx': o[1:-3], 'ind': o[1:-1], 'absx': o[:-2], 'absy': o[:-2], 'imp': '0'}.get(mode, o)
            found.append((op, 'rel' if mode == 'abs' and (op in ('JMP', 'BRA', 'JSR') or op in BRANCH) else mode, o))
            waiting = []
    prog = [(op, mode, starts.get(value(o), value(o) - CODE) if mode == 'rel' else value(o)) for op, mode, o in found]
    pointed = {ADDR[o[1:].upper()] for _, mode, o in found if mode == 'imm' and o[0] == '<' and o[1:].upper() in ADDR}
    pointed.update(ADDR[name] for name in exported if name in ADDR)
    words = [value(word) for word in tables]
    return prog, labels, starts, {TABLES + i: byte for i, byte in enumerate(b for w in words for b in (w & 255, w >> 8))}, pointed


# The addressing modes of every instruction (ca65 rejects the others); `zpx` / `zpy`: indexed, only in the zero page.
_ALU = {'imm', 'abs', 'absx', 'absy', 'indx', 'indy'}
LEGAL = {**{op: _ALU for op in ('LDA', 'ADC', 'SBC', 'AND', 'ORA', 'EOR', 'CMP')}, 'STA': _ALU - {'imm'},
         'LDX': {'imm', 'abs', 'absy'}, 'LDY': {'imm', 'abs', 'absx'}, 'STX': {'abs', 'zpy'}, 'STY': {'abs', 'zpx'},
         'CPX': {'imm', 'abs'}, 'CPY': {'imm', 'abs'}, 'BIT': {'abs'},
         **{op: {'imp', 'abs', 'absx'} for op in ('ASL', 'LSR', 'ROL', 'ROR')}, **{op: {'abs', 'absx'} for op in ('INC', 'DEC')}}
LEGAL_65C02 = {**{op: LEGAL[op] | {'ind'} for op in ('LDA', 'STA', 'ADC', 'SBC', 'AND', 'ORA', 'EOR', 'CMP')}, 'BIT': {'imm', 'abs', 'absx'},
               'INC': {'imp', 'abs', 'absx'}, 'DEC': {'imp', 'abs', 'absx'}, 'STZ': {'abs', 'absx'}, 'TRB': {'abs'}, 'TSB': {'abs'}}
ONLY_65C02 = {'STZ', 'TRB', 'TSB', 'INA', 'DEA', 'PHX', 'PHY', 'PLX', 'PLY', 'BRA'}


# A ValueError for an instruction that the processor does not have.
def check_legal(prog, c02):
    for op, mode, arg in prog:
        if op in ONLY_65C02 and not c02:
            raise ValueError(f'{op} on the 6502')
        modes = (LEGAL_65C02 if c02 else {}).get(op, LEGAL.get(op))
        zp = mode in ('absx', 'absy') and arg < 0x100 and f'zp{mode[-1]}'
        if modes is not None and mode not in modes and zp not in modes:
            raise ValueError(f'{op} with mode {mode}')
        if mode == 'imm' and arg > 255:
            raise ValueError(f'{op} #{arg}')


# The first branch that does not reach its label, or None.
def out_of_reach(lines):
    prog = assemble(lines)[0]
    sizes = [1 if mode == 'imp' else 3 if op in ('JMP', 'JSR') or mode in ('abs', 'absx', 'absy') and arg > 255 or mode == 'absy' and op not in ('LDX', 'STX')
             else 2 for op, mode, arg in prog]
    at = [0, *itertools.accumulate(sizes)]
    return next((f'{op} over {at[arg] - at[i + 1]} bytes' for i, (op, mode, arg) in enumerate(prog)
                 if (op in BRANCH or op == 'BRA') and arg < len(at) and not -128 <= at[arg] - at[i + 1] <= 127), None)


BRANCH = {'BEQ': ('z', 1), 'BNE': ('z', 0), 'BCC': ('c', 0), 'BCS': ('c', 1), 'BMI': ('n', 1), 'BPL': ('n', 0),
          'BVC': ('v', 0), 'BVS': ('v', 1)}


# Run; returns (final memory, accesses to _VOL, executed instructions) or None when the limit is exceeded.
def run(lines, seed, content=0):
    """content: which of the contents of the memory that belong to the program."""
    prog, labels, starts, tables, pointed = assemble(lines)
    check_legal(prog, Gen(seed).c02)
    rnd = random.Random(seed + 1 + 10_000_000 * content)
    mem = {a: rnd.choice([0, 1, 2, 5, 0x80, 0xFF, rnd.randrange(256)]) for a in [*range(0x80, 0xA0), *range(0x2000, 0x2100), *range(0x3000, 0x3100)]}
    mem[ADDR['__MATH0']] = rnd.randrange(256)
    mem[0x88], mem[0x89], mem[0x8C], mem[0x8D], mem[0x8E], mem[0x8F] = 0, 0x30, 0x80, 0x30, ADDR['_VOL'], 0     # _R points to _VOL
    mem.update(dict.fromkeys(range(0x100, 0x200), 0))           # the stack
    mem.update(tables)
    reg = {'A': 0x5A, 'X': 0x3C, 'Y': 0xC3}
    f = {'n': 0, 'z': 0, 'c': 0, 'v': 0}
    trace, pc, steps, sp = [], 0, 0, 0xFF
    vol = ADDR['_VOL']
    irq = labels.get('_IRQ', labels.get('_irq'))
    interrupted = None                                          # registers and flags of the interrupted code

    def nz(v):
        f['n'], f['z'] = v >> 7, int(v == 0)
        return v

    def push(*values):
        nonlocal sp
        for v in values:
            mem[0x100 + sp] = v
            sp = sp - 1 & 255

    def pull():
        nonlocal sp
        sp = sp + 1 & 255
        return mem[0x100 + sp]

    def flags():
        return f['n'] << 7 | f['v'] << 6 | f['z'] << 1 | f['c']

    def set_flags(v):
        f.update(n=v >> 7, v=v >> 6 & 1, z=v >> 1 & 1, c=v & 1)
    while pc >= 0 or interrupted:
        steps += 1
        if steps > LIMIT:
            return None
        if irq is not None and not interrupted and steps % IRQ_STEPS == 0:
            interrupted = dict(reg), dict(f)
            push(CODE + pc >> 8, CODE + pc & 255, flags())
            pc = starts[irq]
        if pc == OUTSIDE - CODE:                                # the operating system ends the interrupt
            (reg, f), interrupted = typing.cast(tuple, interrupted), None
            set_flags(pull())
            pc = (pull() | pull() << 8) - CODE
        op, mode, arg = prog[pc]
        pc += 1
        if op in BRANCH:
            flag, want = BRANCH[op]
            if f[flag] == want:
                pc = arg
            continue
        if op in ('JMP', 'BRA'):
            place = arg + (reg['X'] if mode == 'indx' else 0)
            pc = arg if mode == 'rel' else starts[mem[place] | mem[place + 1] << 8]
            continue
        if op == 'JSR' and arg == OUTSIDE - CODE:               # it uses all registers and what it has the address of
            trace.append((dict(reg), [mem[a] for a in sorted(pointed)]))
            reg = {r: v ^ 0x55 for r, v in reg.items()}
            f = {name: v ^ 1 for name, v in f.items()}
            mem.update((a, mem[a] ^ 0x55) for a in pointed)
            continue
        if op == 'JSR':
            push(CODE + pc - 1 >> 8, CODE + pc - 1 & 255)
            pc = arg
            continue
        if op == 'RTS':
            place = (pull() | pull() << 8) + 1
            pc = starts.get(place, place - CODE)        # (a label: the program has pushed its address)
            continue
        if op == 'RTI':
            interrupted = None
            set_flags(pull())
            pc = (pull() | pull() << 8) - CODE
            continue
        if op == 'BRK':
            pc = OUTSIDE - CODE
            break
        addr: typing.Any = None             # None: the instruction has no address
        if mode == 'abs':
            addr = arg
        elif mode in ('absx', 'absy'):
            addr = arg + reg[mode[-1].upper()]
        elif mode == 'indx':
            addr = mem[arg + reg['X'] & 255] | mem[arg + reg['X'] + 1 & 255] << 8
        elif mode in ('ind', 'indy'):
            addr = (mem[arg] | mem[arg + 1] << 8) + (reg['Y'] if mode == 'indy' else 0)
        if addr == vol:                     # a read or a write, whatever instruction does it (CPX for CMP is the same read)
            trace.append('write' if op in ('STA', 'STX', 'STY', 'STZ') else 'read')
            if op not in ('STA', 'STX', 'STY', 'STZ'):
                mem[vol] = (mem[vol] * 5 + 1) & 255         # it changes by itself
        val = arg if mode == 'imm' else mem[addr] if addr is not None and not op.startswith('ST') else 0
        if op in ('LDA', 'LDX', 'LDY'):
            reg[op[2]] = nz(val)
        elif op in ('STA', 'STX', 'STY', 'STZ'):
            mem[addr] = reg.get(op[2], 0) if op != 'STZ' else 0
            if addr == vol:
                trace.append(mem[addr])
        elif op in ('TAX', 'TAY', 'TXA', 'TYA'):
            reg[op[2]] = nz(reg[op[1]])
        elif op in ('INX', 'INY', 'INA'):
            reg[op[2]] = nz(reg[op[2]] + 1 & 255)
        elif op in ('DEX', 'DEY', 'DEA'):
            reg[op[2]] = nz(reg[op[2]] - 1 & 255)
        elif op in ('INC', 'DEC') and addr is None:              # INC A / DEC A
            reg['A'] = nz(reg['A'] + (1 if op == 'INC' else -1) & 255)
        elif op == 'INC':
            mem[addr] = nz(val + 1 & 255)
        elif op == 'DEC':
            mem[addr] = nz(val - 1 & 255)
        elif op in ('ASL', 'LSR', 'ROL', 'ROR'):
            v = reg['A'] if addr is None else val
            carry = f['c']
            if op in ('ASL', 'ROL'):
                f['c'], v = v >> 7, (v << 1 | (carry if op == 'ROL' else 0)) & 255
            else:
                f['c'], v = v & 1, v >> 1 | (carry << 7 if op == 'ROR' else 0)
            nz(v)
            if addr is None:
                reg['A'] = v
            else:
                mem[addr] = v
        elif op in ('ADC', 'SBC'):
            other = val if op == 'ADC' else 255 - val
            v = reg['A'] + other + f['c']
            f['c'], f['v'] = v >> 8, (reg['A'] ^ v) & (other ^ v) & 0x80 and 1
            reg['A'] = nz(v & 255)
        elif op == 'AND':
            reg['A'] = nz(reg['A'] & val)
        elif op == 'ORA':
            reg['A'] = nz(reg['A'] | val)
        elif op == 'EOR':
            reg['A'] = nz(reg['A'] ^ val)
        elif op in ('CMP', 'CPX', 'CPY'):
            v = reg[{'CMP': 'A', 'CPX': 'X', 'CPY': 'Y'}[op]]
            f['c'] = int(v >= val)
            nz(v - val & 255)
        elif op == 'BIT':
            f['z'] = int(reg['A'] & val == 0)
            if mode != 'imm':                                   # BIT # changes only Z
                f['n'], f['v'] = val >> 7, val >> 6 & 1
        elif op in ('TRB', 'TSB'):
            f['z'] = int(reg['A'] & val == 0)
            mem[addr] = val & ~reg['A'] & 255 if op == 'TRB' else val | reg['A']
        elif op == 'CLC':
            f['c'] = 0
        elif op == 'SEC':
            f['c'] = 1
        elif op == 'CLV':
            f['v'] = 0
        elif op in ('NOP', 'SEI', 'CLI'):                       # (no interrupts here)
            pass
        elif op == 'PHP':
            push(flags())
        elif op == 'PLP':
            set_flags(pull())
        elif op in ('PHA', 'PHX', 'PHY'):
            push(reg[op[2]])
        elif op in ('PLA', 'PLX', 'PLY'):
            reg[op[2]] = nz(pull())
        elif op == 'TSX':
            reg['X'] = nz(sp)
        elif op == 'TXS':
            sp = reg['X']
        else:
            raise ValueError(op)
    if pc == OUTSIDE - CODE:            # code that nobody knows can use every register
        trace.append(reg)
    # (neither the stack nor the temporary of the compiler)
    return {a: v for a, v in mem.items() if a < TABLES and a >> 8 != 1 and a != ADDR['__MATH0']}, trace, steps


# The lines of the asm blocks, which nobody may change.
def asm_blocks(lines):
    inside, result = False, []
    for line in itertools.chain.from_iterable(line.split('\n') for line in lines):
        inside = line != '; ASM_BLOCK_END' and (inside or line == '; ASM_BLOCK_BEGIN')
        result += [line] * inside
    return result


# The program optimised by the regopt of this process (main() chooses the compiler, the measuring tools load their own).
def optimise(gen, code):
    if gen.seed > JUMPS:
        import jumps
        return jumps.finish_jumps(code, gen.c02)
    import regopt
    results = {line[:-1]: 0 for line in code if line in ('_MAIN:', '_IRQ:') or line.startswith('_PROC') and line.endswith(':')}
    results |= {'_F0': 2, '_F1': 2, '_F2': 4}
    return regopt.optimize_registers(code, is_65c02=gen.c02, volatile_labels={'_VOL'}, results=results)


# In every process of the pool.
def set_limits():
    if not hasattr(signal, 'SIGALRM'):                               # Windows
        return
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY, MEMORY))

    def stop(_signal, _frame):
        raise TimeoutError(f'more than {SECONDS} s')
    signal.signal(signal.SIGALRM, stop)


# Compare the program before and after the optimiser: (seed, verdict, executed instructions before, after).
def check(seed) -> tuple[int, str, int, int]:
    limited = hasattr(signal, 'SIGALRM')
    if limited:
        signal.alarm(SECONDS)
    try:
        return compare(seed)
    except TimeoutError as e:                                        # (in the generator or in the unchanged program)
        return seed, f'error TimeoutError: {e}', 0, 0
    finally:
        if limited:
            signal.alarm(0)


def compare(seed) -> tuple[int, str, int, int]:
    gen = Gen(seed)
    code = gen.program()
    try:
        return seed, *judge(code, functools.partial(optimise, gen, code), seed)
    except Exception as e:                                           # noqa: BLE001
        return seed, f'error {type(e).__name__}: {e}', 0, 0


# What the optimised program does: (verdict, executed instructions before, after); the verdict is ok, skip or what is wrong.
def judge(code, optimised, seed) -> tuple[str, int, int]:
    """optimised: a function that returns it.  A program that cannot run unchanged is skipped, but no fixed one."""
    runs = []
    for content in range(MEMORIES if seed in FIXED else 1):
        try:
            before = run(code, seed, content)
        except KeyError:                # an ASM block has changed Y in front of (_Q),Y
            before = None
        if before is not None:
            runs.append((content, before))
    if not runs:
        return 'cannot run' if seed in FIXED else 'skip', 0, 0
    lines = optimised()
    if asm_blocks(lines) != asm_blocks(code):
        return 'asm block changed', 0, 0
    if out_of_reach(lines) and not out_of_reach(code):
        return f'out of reach: {out_of_reach(lines)}', 0, 0
    steps = 0
    for content, before in runs:
        after = run(lines, seed, content)
        if after is None:
            return 'does not end', 0, 0
        if before[:2] != after[:2]:
            diff = [f'{a:04X}: {v:02X} -> {after[0].get(a, 0):02X}' for a, v in before[0].items() if after[0].get(a) != v]
            return f'differs {diff[:6]} {"trace" if before[1] != after[1] else ""}', 0, 0
        steps += after[2]
    return 'ok', sum(before[2] for _, before in runs), steps


# Leave out lines while the two versions still differ.
def reduce(seed):
    gen = Gen(seed)
    code = gen.program()

    # The first word of the verdict: a shorter program has to fail in the same way (half an ASM block is an error of its own).
    def verdict(lines):
        try:
            if run(lines, seed) is None:
                return 'skip'
        except Exception:                                            # noqa: BLE001
            return 'skip'
        try:
            return judge(lines, functools.partial(optimise, gen, lines), seed)[0].split()[0]
        except Exception as e:                                       # noqa: BLE001
            return type(e).__name__
    wanted = verdict(code)

    def differs(lines):
        return verdict(lines) == wanted
    size = len(code) // 2
    while size:
        i = 0
        while i < len(code):
            shorter = code[:i] + code[i + size:]
            if differs(shorter):
                code = shorter
            else:
                i += size
        size = size // 2 if size > 1 else (1 if any(differs(code[:i] + code[i + 1:]) for i in range(len(code))) else 0)
    return gen, code


def main():
    args = [a for a in sys.argv[1:] if a not in ('--show', '--reduce')]
    set_limits()
    sys.path.insert(0, os.path.abspath(next((a for a in args if not a.isdigit()), REPO)))
    if '--reduce' in sys.argv:
        gen, code = reduce(int(args[0]))
        print('65C02' if gen.c02 else '6502', *code, '--------', *optimise(gen, code), sep='\n')
        return 0
    if '--show' in sys.argv:
        gen = Gen(int(args[0]))
        code = gen.program()
        print('65C02' if gen.c02 else '6502', *code, '--------', *optimise(gen, code), sep='\n')
        print(check(int(args[0])))
        return 0
    first, count = (int(a) for a in ([a for a in args if a.isdigit()] + ['0', '3000'][len([a for a in args if a.isdigit()]):]))
    tally, steps, bad = {}, [0, 0], 0
    with multiprocessing.Pool(int(os.environ.get('JOBS', 0)) or None, initializer=set_limits) as pool:
        seeds = [*FIXED, *range(first, first + count), *range(JUMPS + 1 + first, JUMPS + 1 + first + count // 5)]
        for seed, verdict, a, b in pool.imap_unordered(check, seeds, 20):
            key = verdict.split()[0]
            tally[key] = tally.get(key, 0) + 1
            steps[0] += a
            steps[1] += b
            if key not in ('ok', 'skip'):
                bad += 1
                if bad <= 12:
                    print(f'seed {seed}: {verdict}')
    print(tally, f'instructions executed: {steps[0]} -> {steps[1]} ({100 * (steps[1] - steps[0]) / max(steps[0], 1):+.1f} %)')
    return bad > 0


if __name__ == '__main__':
    sys.exit(main())
