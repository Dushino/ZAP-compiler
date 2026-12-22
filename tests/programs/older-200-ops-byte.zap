; BYTE datatype declarations and operations
; Every result is recorded in res[] (fixed address, independent of the memory layout).

byte a
byte b @40000 = 0
byte c = 0 
byte d[4] @40000 = {$01, $02, $03, $04}

const byte ca = $05
const byte cc[4] = {$11, $12, $13, $14}

byte ^pa
byte ^pb @40001
byte ^pc @40002 = $2345
byte ^pd[4] @40000+12 = {$1300, $1301, $1302, $1303}

byte res[146] @$9C60
word w         ; ~ and - need a number, not a pointer

proc main()
   
   ; const - should be computed during compilation
   a = 1
   res[0] = a
   a = 1 + 2 * 3
   res[1] = a
   a = ca
   res[2] = a
   a = ca + 5  ; const + const
   res[3] = a
   a = 4 + 5   ; const + const
   res[4] = a
   a = ca - 5  ; const - const
   res[5] = a
   a = 4 - 5   ; const - const
   res[6] = a
   a = ca * 5  ; const * const
   res[7] = a
   a = 4 * 5   ; const * const
   res[8] = a
   a = ca / 5  ; const / const
   res[9] = a
   a = 4 / 5   ; const / const
   res[10] = a
   a = ca % 5  ; const % const
   res[11] = a
   a = 4 % 5   ; const % const
   res[12] = a
   a = ca << 5 ; const << const
   res[13] = a
   a = 4 << 5  ; const << const
   res[14] = a
   a = ca >> 5 ; const >> const
   res[15] = a
   a = 4 >> 5  ; const >> const
   res[16] = a
   a = ca & 5  ; const & const
   res[17] = a
   a = 4 & 5   ; const & const
   res[18] = a
   a = ca | 5  ; const | const
   res[19] = a
   a = 4 | 5   ; const | const
   res[20] = a
   a = ca ^ 5  ; const ^ const
   res[21] = a
   a = 4 ^ 5   ; const ^ const
   res[22] = a
   a = ca && 5 ; const && const
   res[23] = a
   a = 4 && 5  ; const && const
   res[24] = a
   a = ca || 5 ; const || const
   res[25] = a
   a = 4 || 5  ; const || const
   res[26] = a
   c = a
   res[27] = c

   ; unary operators on const
   a = ~5
   res[28] = a
   a = ~ca
   res[29] = a
   a = 1 + 2 * 3
   res[30] = a
   a = ~(ca + 5)
   res[31] = a
   a = ~(ca - 5)
   res[32] = a
   a = ~(ca * 5)
   res[33] = a
   a = ~(ca / 5)
   res[34] = a
   a = ~(ca % 5)
   res[35] = a
   a = ~(ca << 5)
   res[36] = a
   a = ~(ca >> 5)
   res[37] = a
   a = ~(ca & 5)
   res[38] = a
   a = ~(ca | 5)
   res[39] = a
   a = ~(ca ^ 5)
   res[40] = a
   a = ~(ca && 5)
   res[41] = a
   a = ~(ca || 5)
   res[42] = a
   a = ~ca + 5
   res[43] = a
   a = ~ca - 5
   res[44] = a
   a = ~ca * 5
   res[45] = a
   a = ~ca / 5
   res[46] = a
   a = ~ca % 5
   res[47] = a
   a = ~ca << 5
   res[48] = a
   a = ~ca >> 5
   res[49] = a
   a = ~ca & 5
   res[50] = a
   a = ~ca | 5
   res[51] = a
   a = ~ca ^ 5
   res[52] = a
   a = ~ca && 5
   res[53] = a
   a = ~ca || 5   
   res[54] = a

   ; unary operators on variables
   a = ~a
   res[55] = a
   a = ~a + 1  ; INC
   res[56] = a
   a = ~a - 1  ; DEC
   res[57] = a
   a = a * 2   ; << 1
   res[58] = a
   a = a / 2   ; >> 2
   res[59] = a
   a = ~a + 5
   res[60] = a
   a = ~a - 5
   res[61] = a
   a = ~a * 5
   res[62] = a
   a = ~a / 5
   res[63] = a
   a = ~a % 5
   res[64] = a
   a = ~a << 5
   res[65] = a
   a = ~a >> 5
   res[66] = a
   a = ~a & 5
   res[67] = a
   a = ~a | 5
   res[68] = a
   a = ~a ^ 5
   res[69] = a
   a = ~a && 5
   res[70] = a
   a = ~a || 5 
   res[71] = a
   a = ~c
   res[72] = a
   a = ~d[2]
   res[73] = a
   w = pa
   a = ~w
   res[74] = a
   w = pb
   a = ~w
   res[75] = a
   w = pc
   a = ~w
   res[76] = a
   w = pd[2]
   a = ~w
   res[77] = a
   w = pd[2]
   a = ~w + 5
   res[78] = a
   w = pd[2]
   a = ~w - 5
   res[79] = a
   w = pd[2]
   a = ~w * 5
   res[80] = a
   w = pd[2]
   a = ~w / 5
   res[81] = a
   w = pd[2]
   a = ~w % 5
   res[82] = a
   w = pd[2]
   a = ~w << 5
   res[83] = a
   w = pd[2]
   a = ~w >> 5
   res[84] = a
   w = pd[2]
   a = ~w & 5
   res[85] = a
   w = pd[2]
   a = ~w | 5
   res[86] = a
   w = pd[2]
   a = ~w ^ 5
   res[87] = a
   w = pd[2]
   a = ~w && 5
   res[88] = a
   w = pd[2]
   a = ~w || 5
   res[89] = a
   
   a = !0
   res[90] = a
   a = !1
   res[91] = a
   a = !ca
   res[92] = a
   a = !a
   res[93] = a
   a = !c
   res[94] = a
   a = !d[2]
   res[95] = a
   a = !pa
   res[96] = a
   a = !pb
   res[97] = a
   a = !pc
   res[98] = a
   a = !pd[2]
   res[99] = a
   a = !pd[2] + 5
   res[100] = a
   a = !pd[2] - 5
   res[101] = a
   a = !pd[2] * 5
   res[102] = a
   a = !pd[2] / 5
   res[103] = a
   a = !pd[2] % 5
   res[104] = a
   a = !pd[2] << 5
   res[105] = a
   a = !pd[2] >> 5
   res[106] = a
   a = !pd[2] & 5
   res[107] = a
   a = !pd[2] | 5
   res[108] = a
   a = !pd[2] ^ 5
   res[109] = a
   a = !pd[2] && 5
   res[110] = a
   a = !pd[2] || 5   
   res[111] = a
   
   ; binary operators
   a = 0
   res[112] = a
   a = a + 1   ; INC
   res[113] = a
   a = a - 1   ; DEC
   res[114] = a
   a = a * 2   ; << 1
   res[115] = a
   a = a / 2   ; >> 2
   res[116] = a
   a = b + 10
   res[117] = a
   a = b - 10
   res[118] = a
   a = b * 10
   res[119] = a
   a = b / 10
   res[120] = a
   a = b % 10
   res[121] = a
   a = a >> 2
   res[122] = a
   a = a << 2
   res[123] = a
   a = a & $0f
   res[124] = a
   a = a | $80
   res[125] = a
   a = a ^ $ff
   res[126] = a
   a = a && b
   res[127] = a
   a = a || b  
   res[128] = a


   ; math. expressions
   a = 1 + 2 * 3     ; expression to RPN
   res[129] = a
   a = a - 1         ; should use DEC
   res[130] = a
   a = a + 1         ; should use INC
   res[131] = a
   a = a * 2         ; should use ASL
   res[132] = a
   a = a / 2         ; should use LSR
   res[133] = a
   a = a + b         ; should use ADD
   res[134] = a
   a = a - b         ; should use SUB
   res[135] = a
   a = a * b         ; should use MUL
   res[136] = a
   a = a / b         ; should use DIV
   res[137] = a
   a = a % b         ; should use MOD
   res[138] = a


   c = 2
   res[139] = c
   d[0] = 6
   d[1] = 7
   d[2] = 8
   d[3] = 9

   /*
   ; pointer assignments
   pa = &a
   pb = &b
   pc = &c
   pd = &d

   ; pointer dereferencing
   a = *pa
   res[140] = a
   b = *pb
   c = *pc
   res[141] = c
   d[0] = *pd

   ; pointer arithmetic
   pa = pa + 1
   pb = pb - 1
   pc = pc + 2
   pd = pd - 2

   ; pointer array assignments
   pa[0] = 10
   pa[1] = 11
   pa[2] = 12
   pa[3] = 13

   ; pointer array dereferencing
   a = pa[0]
   res[142] = a
   b = pa[1]
   c = pa[2]
   res[143] = c
   d[0] = pa[3]

   ; pointer array arithmetic
   pa = pa + 1
   pb = pb - 1
   pc = pc + 2
   pd = pd - 2

   ; pointer array dereferencing
   a = pa[0]
   res[144] = a
   b = pa[1]
   c = pa[2]
   res[145] = c
   d[0] = pa[3]
   */
end
