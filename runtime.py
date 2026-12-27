# The author of this software stands in solidarity with 🇺🇦 Ukraine.
# We believe in a world where international borders are respected and human rights are upheld.
# We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.

"""runtime.py — the runtime routines: products, quotients, 32-bit operations, copies and comparisons of blocks.

A program gets only the routines that it calls.  All numbers are unsigned.  The operands are in MATH0 and MATH1 (4 bytes
each); `…_A` and `…_AX` take the right one from A or A/X.  The result is in MATH0; those of the narrow routines have as many
valid bytes as RESULT_BYTES says and are in A/X as well.

The texts contain the usual names of the temporaries and routines: CodeGen.emit() puts `__` in front of them and
interrupts.py makes the copies for interrupt handlers.  `ZERO a b …` stores 0 in every one of the bytes (65C02: STZ; 6502:
through A)."""

from typing import Iterator

# 8 / 8 bits: the quotient goes from the right into MATH0, one ROL is still to be done; the remainder is in A, X is 0.
_DIVIDE_8 = """
    LDA #$00
    LDX #$08
    CLC
{N}_LOOP:
    ROL MATH0
    ROL
    CMP MATH1
    BCC {N}_SKIP
    SBC MATH1
{N}_SKIP:
    DEX
    BNE {N}_LOOP
"""

# 16 / 8 bits.  With a divisor above 128 the shifted remainder can need 9 bits: the carry of ROL A means that it is not smaller
# than the divisor.
_DIVIDE_16_8 = """
    LDA #$00
    LDX #$10
    CLC
{N}_LOOP:
    ROL MATH0
    ROL MATH0+1
    ROL
    BCS {N}_SUB9
    CMP MATH1
    BCC {N}_SKIP
    SBC MATH1
{N}_SKIP:
    DEX
    BNE {N}_LOOP
"""
_SUBTRACT_9TH_BIT = """
{N}_SUB9:
    SBC MATH1
    SEC
    BCS {N}_SKIP
"""

# 16 / 16 bits: the remainder is in MATH0+2 and MATH0+3.
_DIVIDE_16 = """
    ZERO MATH0+2 MATH0+3
    LDX #16
    CLC
{N}_LOOP:
    ROL MATH0
    ROL MATH0+1
    ROL MATH0+2
    ROL MATH0+3
    LDA MATH0+2
    CMP MATH1
    LDA MATH0+3
    SBC MATH1+1
    BCC {N}_SKIP
    LDA MATH0+2
    SBC MATH1
    STA MATH0+2
    LDA MATH0+3
    SBC MATH1+1
    STA MATH0+3
{N}_SKIP:
    DEX
    BNE {N}_LOOP
"""

# 32 / 32 bits: the quotient is in MATH0, the remainder in TMP0 to TMP3.
_DIVIDE_32 = """
    ZERO TMP0 TMP1 TMP2 TMP3
    LDX #32
{N}_LOOP:
    ASL MATH0
    ROL MATH0+1
    ROL MATH0+2
    ROL MATH0+3
    ROL TMP0
    ROL TMP1
    ROL TMP2
    ROL TMP3
    SEC
    LDA TMP0
    SBC MATH1
    TAY
    LDA TMP1
    SBC MATH1+1
    PHA
    LDA TMP2
    SBC MATH1+2
    PHA
    LDA TMP3
    SBC MATH1+3
    BCC {N}_SKIP
    STA TMP3
    PLA
    STA TMP2
    PLA
    STA TMP1
    STY TMP0
    INC MATH0
    JMP {N}_NEXT
{N}_SKIP:
    PLA
    PLA
{N}_NEXT:
    DEX
    BNE {N}_LOOP
"""

# MATH0 += TMP0, TMP1, TMP2, TMP3 (32 bits)
_ADD_PRODUCT = """
    LDA MATH0
    CLC
    ADC TMP0
    STA MATH0
    LDA MATH0+1
    ADC TMP1
    STA MATH0+1
    LDA MATH0+2
    ADC TMP2
    STA MATH0+2
    LDA MATH0+3
    ADC TMP3
    STA MATH0+3
"""

# Name → text; a program contains them in this order.
ROUTINES: dict[str, str] = {
    "MUL8_A": """
; 8 x 8 = 16 bits
MUL8_A:
    STA MATH1
    LDA MATH0
    STA TMP0
    ZERO TMP0+1 MATH0 MATH0+1
    LDX #$08
MUL8_LOOP:
    LSR MATH1
    BCC MUL8_SKIP
    LDA MATH0
    CLC
    ADC TMP0
    STA MATH0
    LDA MATH0+1
    ADC TMP0+1
    STA MATH0+1
MUL8_SKIP:
    ASL TMP0
    ROL TMP0+1
    DEX
    BNE MUL8_LOOP
    LDA MATH0
    LDX MATH0+1
    RTS
""",
    "MUL16_8_A": """
; 16 x 8 bits, the low 16 bits of the product
MUL16_8_A:
    STA MATH1
    LDA MATH0
    STA TMP0
    LDA MATH0+1
    STA TMP0+1
    ZERO MATH0 MATH0+1
    LDX #$08
MUL16_8_LOOP:
    LSR MATH1
    BCC MUL16_8_SKIP
    LDA MATH0
    CLC
    ADC TMP0
    STA MATH0
    LDA MATH0+1
    ADC TMP0+1
    STA MATH0+1
MUL16_8_SKIP:
    ASL TMP0
    ROL TMP0+1
    DEX
    BNE MUL16_8_LOOP
    LDA MATH0
    LDX MATH0+1
    RTS
""",
    "MUL16_AX": f"""
; 16 x 16 = 32 bits
MUL16_AX:
    STA MATH1
    STX MATH1+1
    LDA MATH0
    STA TMP0
    LDA MATH0+1
    STA TMP1
    ZERO TMP2 TMP3 MATH0 MATH0+1 MATH0+2 MATH0+3
    LDX #$10
MUL16_LOOP:
    LSR MATH1+1
    ROR MATH1
    BCC MUL16_SKIP
{_ADD_PRODUCT}
MUL16_SKIP:
    ASL TMP0
    ROL TMP1
    ROL TMP2
    ROL TMP3
    DEX
    BNE MUL16_LOOP
    LDA MATH0
    LDX MATH0+1
    RTS
""",
    "DIV8_A": f"""
; 8 / 8 bits
DIV8_A:
    STA MATH1
{_DIVIDE_8.format(N="DIV8")}
    ROL MATH0
    LDA MATH0
    RTS
""",
    "DIV16_8_A": f"""
; 16 / 8 bits
DIV16_8_A:
    STA MATH1
{_DIVIDE_16_8.format(N="DIV16_8")}
    ROL MATH0
    ROL MATH0+1
    LDA MATH0
    LDX MATH0+1
    RTS
{_SUBTRACT_9TH_BIT.format(N="DIV16_8")}
""",
    "DIV16_AX": f"""
; 16 / 16 bits
DIV16_AX:
    STA MATH1
    STX MATH1+1
{_DIVIDE_16.format(N="DIV16")}
    ROL MATH0
    ROL MATH0+1
    LDA MATH0
    LDX MATH0+1
    RTS
""",
    "MOD8_A": f"""
; 8 % 8 bits
MOD8_A:
    STA MATH1
{_DIVIDE_8.format(N="MOD8")}
    STA MATH0
    RTS
""",
    "MOD16_8_A": f"""
; 16 % 8 bits
MOD16_8_A:
    STA MATH1
{_DIVIDE_16_8.format(N="MOD16_8")}
    STA MATH0
    RTS
{_SUBTRACT_9TH_BIT.format(N="MOD16_8")}
""",
    "MOD16_AX": f"""
; 16 % 16 bits
MOD16_AX:
    STA MATH1
    STX MATH1+1
{_DIVIDE_16.format(N="MOD16")}
    LDA MATH0+2
    STA MATH0
    LDX MATH0+3
    STX MATH0+1
    RTS
""",
    "MUL32": f"""
; MATH0 = MATH0 * MATH1
MUL32:
    LDA MATH0
    STA TMP0
    LDA MATH0+1
    STA TMP1
    LDA MATH0+2
    STA TMP2
    LDA MATH0+3
    STA TMP3
    ZERO MATH0 MATH0+1 MATH0+2 MATH0+3
    LDX #32
MUL32_LOOP:
    LSR MATH1+3
    ROR MATH1+2
    ROR MATH1+1
    ROR MATH1
    BCC MUL32_SKIP
{_ADD_PRODUCT}
MUL32_SKIP:
    ASL TMP0
    ROL TMP1
    ROL TMP2
    ROL TMP3
    DEX
    BNE MUL32_LOOP
    RTS
""",
    "DIV32": f"""
; MATH0 = MATH0 / MATH1
DIV32:
{_DIVIDE_32.format(N="DIV32")}
    RTS
""",
    "MOD32": f"""
; MATH0 = MATH0 % MATH1
MOD32:
{_DIVIDE_32.format(N="MOD32")}
    LDA TMP0
    STA MATH0
    LDA TMP1
    STA MATH0+1
    LDA TMP2
    STA MATH0+2
    LDA TMP3
    STA MATH0+3
    RTS
""",
    "LSHIFT32": """
; MATH0 = MATH0 << Y
LSHIFT32:
    CPY #$00
    BEQ LSHIFT32_EXIT
LSHIFT32_LOOP:
    ASL MATH0
    ROL MATH0+1
    ROL MATH0+2
    ROL MATH0+3
    DEY
    BNE LSHIFT32_LOOP
LSHIFT32_EXIT:
    RTS
""",
    "RSHIFT32": """
; MATH0 = MATH0 >> Y
RSHIFT32:
    CPY #$00
    BEQ RSHIFT32_EXIT
RSHIFT32_LOOP:
    LSR MATH0+3
    ROR MATH0+2
    ROR MATH0+1
    ROR MATH0
    DEY
    BNE RSHIFT32_LOOP
RSHIFT32_EXIT:
    RTS
""",
    "NEG32": """
; MATH0 = -MATH0: all bits exchanged, plus 1
NEG32:
    SEC
    LDA MATH0
    EOR #$FF
    ADC #$00
    STA MATH0
    LDA MATH0+1
    EOR #$FF
    ADC #$00
    STA MATH0+1
    LDA MATH0+2
    EOR #$FF
    ADC #$00
    STA MATH0+2
    LDA MATH0+3
    EOR #$FF
    ADC #$00
    STA MATH0+3
    RTS
""",
    "COPY_BYTES16": """
; Copy TMP4 bytes (16 bits) from TMP0 to TMP2: whole pages, then the rest counted in X
COPY_BYTES16:
    LDY #$00
CB16_OUTER:
    LDA TMP4+1
    BEQ CB16_PARTIAL
CB16_PAGE:
    LDA (TMP0),Y
    STA (TMP2),Y
    INY
    BNE CB16_PAGE
    INC TMP0+1
    INC TMP2+1
    DEC TMP4+1
    JMP CB16_OUTER
CB16_PARTIAL:
    LDX TMP4
    BEQ CB16_DONE
CB16_PARTIAL_LOOP:
    LDA (TMP0),Y
    STA (TMP2),Y
    INY
    DEX
    BNE CB16_PARTIAL_LOOP
CB16_DONE:
    RTS
""",
    "MEMCMP": """
; Compare X bytes (1 to 255) at TMP0 and TMP2: Z = 1 when they are equal
MEMCMP:
    LDY #$00
MEMCMP_LOOP:
    LDA (TMP0),Y
    CMP (TMP2),Y
    BNE MEMCMP_DONE
    INY
    DEX
    BNE MEMCMP_LOOP
MEMCMP_DONE:
    RTS
"""}

# Valid bytes of a result in MATH0 that is wanted with 4 bytes (MUL16_8_A is never used for 4).
RESULT_BYTES: dict[str, int] = {"MUL8_A": 2, "MUL16_AX": 4, "DIV8_A": 1, "DIV16_8_A": 2, "DIV16_AX": 2, "MOD8_A": 1, "MOD16_8_A": 1, "MOD16_AX": 2}


# The lines of a routine for the code generator.
def routine_lines(name: str, is_65c02: bool) -> Iterator[str]:
    """Labels and comments flush, instructions behind a tab."""
    for line in filter(None, map(str.strip, ROUTINES[name].splitlines())):
        op, *operands = line.split()
        if op == "ZERO":
            yield from [] if is_65c02 else ["\tLDA #$00"]
            yield from (f"\t{'STZ' if is_65c02 else 'STA'} {operand}" for operand in operands)
        else:
            yield line if line[0] == ";" or line[-1] == ":" else f"\t{line}"


# Names of the temporaries in the texts of some routines.
def used_temporaries(routines: set[str], names: list[str]) -> set[str]:
    """names: all temporaries."""
    return {name for name in names if any(name in ROUTINES[routine] for routine in routines)}
