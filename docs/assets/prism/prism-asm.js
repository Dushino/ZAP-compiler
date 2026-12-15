/**
 * Prism.js language for the ```asm blocks of the documentation: ca65 assembly
 * for the 6502 and the 65C02.
 *
 * Prism's own asm6502 component knows only the instructions of the NMOS 6502
 * and only in upper or lower case; this one adds the 65C02 instructions (BRA,
 * PHX, STZ, TRB, …) and any mix of cases.  Load it after prism-asm6502.js.
 */
(function (Prism) {
    if (!Prism.languages.asm6502) {
        return;
    }
    Prism.languages.asm = Prism.languages.extend('asm6502', {
        'op-code': {
            pattern: /\b(?:ADC|AND|ASL|BBR[0-7]|BBS[0-7]|BCC|BCS|BEQ|BIT|BMI|BNE|BPL|BRA|BRK|BVC|BVS|CLC|CLD|CLI|CLV|CMP|CPX|CPY|DEC|DEX|DEY|EOR|INC|INX|INY|JMP|JSR|LDA|LDX|LDY|LSR|NOP|ORA|PHA|PHP|PHX|PHY|PLA|PLP|PLX|PLY|RMB[0-7]|ROL|ROR|RTI|RTS|SBC|SEC|SED|SEI|SMB[0-7]|STA|STP|STX|STY|STZ|TAX|TAY|TRB|TSB|TSX|TXA|TXS|TYA|WAI)\b/i,
            alias: 'keyword'
        }
    });
})(Prism);
