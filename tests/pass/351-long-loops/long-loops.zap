; FOR, WHILE and REPEAT with LONG counters, starts and ends; carries into every byte of the counter, loops
; that are not entered, bodies that do not use the counter (then it counts down), hidden pointers.
long r[273] @$9C40
byte big[620]
word wa[310]
long la[310]
long cnt, sum
long l1
word w1
byte b1

; the body does not use the variable, but the loop must not count down the low word of the end
proc endless()
    word w
    cnt = 0
    for w = 0 to l1
        cnt += 1
        if cnt == 4500
            return
        end
    end
end

proc main()
    long i
    word w
    cnt = 0
    sum = 0
    for i = 0 to 1
        cnt += 1
        sum += i
    end
    r[0] = cnt
    r[1] = sum
    r[2] = i
    cnt = 0
    sum = 0
    for i = 0 to 1
        cnt += 1
    end
    r[3] = cnt
    r[4] = sum
    r[5] = i
    cnt = 0
    sum = 0
    for i = 0 to 255
        cnt += 1
        sum += i
    end
    r[6] = cnt
    r[7] = sum
    r[8] = i
    cnt = 0
    sum = 0
    for i = 0 to 255
        cnt += 1
    end
    r[9] = cnt
    r[10] = sum
    r[11] = i
    cnt = 0
    sum = 0
    for i = 0 to 256
        cnt += 1
        sum += i
    end
    r[12] = cnt
    r[13] = sum
    r[14] = i
    cnt = 0
    sum = 0
    for i = 0 to 256
        cnt += 1
    end
    r[15] = cnt
    r[16] = sum
    r[17] = i
    cnt = 0
    sum = 0
    for i = 0 to 257
        cnt += 1
        sum += i
    end
    r[18] = cnt
    r[19] = sum
    r[20] = i
    cnt = 0
    sum = 0
    for i = 0 to 257
        cnt += 1
    end
    r[21] = cnt
    r[22] = sum
    r[23] = i
    cnt = 0
    sum = 0
    for i = 65530 to 65541
        cnt += 1
        sum += i
    end
    r[24] = cnt
    r[25] = sum
    r[26] = i
    cnt = 0
    sum = 0
    for i = 65530 to 65541
        cnt += 1
    end
    r[27] = cnt
    r[28] = sum
    r[29] = i
    cnt = 0
    sum = 0
    for i = 65400 to 65536
        cnt += 1
        sum += i
    end
    r[30] = cnt
    r[31] = sum
    r[32] = i
    cnt = 0
    sum = 0
    for i = 65400 to 65536
        cnt += 1
    end
    r[33] = cnt
    r[34] = sum
    r[35] = i
    cnt = 0
    sum = 0
    for i = 65536 to 65792
        cnt += 1
        sum += i
    end
    r[36] = cnt
    r[37] = sum
    r[38] = i
    cnt = 0
    sum = 0
    for i = 65536 to 65792
        cnt += 1
    end
    r[39] = cnt
    r[40] = sum
    r[41] = i
    cnt = 0
    sum = 0
    for i = 16777200 to 16777230
        cnt += 1
        sum += i
    end
    r[42] = cnt
    r[43] = sum
    r[44] = i
    cnt = 0
    sum = 0
    for i = 16777200 to 16777230
        cnt += 1
    end
    r[45] = cnt
    r[46] = sum
    r[47] = i
    cnt = 0
    sum = 0
    for i = 4294967275 to 4294967295
        cnt += 1
        sum += i
    end
    r[48] = cnt
    r[49] = sum
    r[50] = i
    cnt = 0
    sum = 0
    for i = 4294967275 to 4294967295
        cnt += 1
    end
    r[51] = cnt
    r[52] = sum
    r[53] = i
    cnt = 0
    sum = 0
    for i = 257 to 0 step -1
        cnt += 1
        sum += i
    end
    r[54] = cnt
    r[55] = sum
    r[56] = i
    cnt = 0
    sum = 0
    for i = 257 to 0 step -1
        cnt += 1
    end
    r[57] = cnt
    r[58] = sum
    r[59] = i
    cnt = 0
    sum = 0
    for i = 256 to 0 step -1
        cnt += 1
        sum += i
    end
    r[60] = cnt
    r[61] = sum
    r[62] = i
    cnt = 0
    sum = 0
    for i = 256 to 0 step -1
        cnt += 1
    end
    r[63] = cnt
    r[64] = sum
    r[65] = i
    cnt = 0
    sum = 0
    for i = 65540 to 65500 step -1
        cnt += 1
        sum += i
    end
    r[66] = cnt
    r[67] = sum
    r[68] = i
    cnt = 0
    sum = 0
    for i = 65540 to 65500 step -1
        cnt += 1
    end
    r[69] = cnt
    r[70] = sum
    r[71] = i
    cnt = 0
    sum = 0
    for i = 16777230 to 16777200 step -1
        cnt += 1
        sum += i
    end
    r[72] = cnt
    r[73] = sum
    r[74] = i
    cnt = 0
    sum = 0
    for i = 16777230 to 16777200 step -1
        cnt += 1
    end
    r[75] = cnt
    r[76] = sum
    r[77] = i
    cnt = 0
    sum = 0
    for i = 0 to 300 step 3
        cnt += 1
        sum += i
    end
    r[78] = cnt
    r[79] = sum
    r[80] = i
    cnt = 0
    sum = 0
    for i = 0 to 300 step 3
        cnt += 1
    end
    r[81] = cnt
    r[82] = sum
    r[83] = i
    cnt = 0
    sum = 0
    for i = 0 to 1000 step 250
        cnt += 1
        sum += i
    end
    r[84] = cnt
    r[85] = sum
    r[86] = i
    cnt = 0
    sum = 0
    for i = 0 to 1000 step 250
        cnt += 1
    end
    r[87] = cnt
    r[88] = sum
    r[89] = i
    cnt = 0
    sum = 0
    for i = 65000 to 70000 step 300
        cnt += 1
        sum += i
    end
    r[90] = cnt
    r[91] = sum
    r[92] = i
    cnt = 0
    sum = 0
    for i = 65000 to 70000 step 300
        cnt += 1
    end
    r[93] = cnt
    r[94] = sum
    r[95] = i
    cnt = 0
    sum = 0
    for i = 1000 to 10 step -7
        cnt += 1
        sum += i
    end
    r[96] = cnt
    r[97] = sum
    r[98] = i
    cnt = 0
    sum = 0
    for i = 1000 to 10 step -7
        cnt += 1
    end
    r[99] = cnt
    r[100] = sum
    r[101] = i
    cnt = 0
    sum = 0
    for i = 70000 to 60000 step -1000
        cnt += 1
        sum += i
    end
    r[102] = cnt
    r[103] = sum
    r[104] = i
    cnt = 0
    sum = 0
    for i = 70000 to 60000 step -1000
        cnt += 1
    end
    r[105] = cnt
    r[106] = sum
    r[107] = i
    cnt = 0
    sum = 0
    for i = 512 to 1024 step 256
        cnt += 1
        sum += i
    end
    r[108] = cnt
    r[109] = sum
    r[110] = i
    cnt = 0
    sum = 0
    for i = 512 to 1024 step 256
        cnt += 1
    end
    r[111] = cnt
    r[112] = sum
    r[113] = i
    cnt = 0
    sum = 0
    i = 0
    while i < 260
        cnt += 1
        sum += i
        i += 1
    end
    r[114] = cnt
    r[115] = sum
    r[116] = i
    cnt = 0
    sum = 0
    i = 0
    repeat
        cnt += 1
        sum += i
        i += 1
    until i >= 260
    r[117] = cnt
    r[118] = sum
    r[119] = i
    cnt = 0
    sum = 0
    i = 65530
    while i < 65541
        cnt += 1
        sum += i
        i += 1
    end
    r[120] = cnt
    r[121] = sum
    r[122] = i
    cnt = 0
    sum = 0
    i = 65530
    repeat
        cnt += 1
        sum += i
        i += 1
    until i >= 65541
    r[123] = cnt
    r[124] = sum
    r[125] = i
    cnt = 0
    sum = 0
    i = 65540
    while i > 65500
        cnt += 1
        sum += i
        i -= 1
    end
    r[126] = cnt
    r[127] = sum
    r[128] = i
    cnt = 0
    sum = 0
    i = 65540
    repeat
        cnt += 1
        sum += i
        i -= 1
    until i <= 65500
    r[129] = cnt
    r[130] = sum
    r[131] = i
    cnt = 0
    sum = 0
    i = 0
    while i < 1000
        cnt += 1
        sum += i
        i += 70
    end
    r[132] = cnt
    r[133] = sum
    r[134] = i
    cnt = 0
    sum = 0
    i = 0
    repeat
        cnt += 1
        sum += i
        i += 70
    until i >= 1000
    r[135] = cnt
    r[136] = sum
    r[137] = i
    cnt = 0
    sum = 0
    i = 16777200
    while i < 16777230
        cnt += 1
        sum += i
        i += 1
    end
    r[138] = cnt
    r[139] = sum
    r[140] = i
    cnt = 0
    sum = 0
    i = 16777200
    repeat
        cnt += 1
        sum += i
        i += 1
    until i >= 16777230
    r[141] = cnt
    r[142] = sum
    r[143] = i
    cnt = 0
    sum = 0
    b1 = 200
    for i = 0 to b1
        cnt += 1
        sum += i
    end
    r[144] = cnt
    r[145] = sum
    r[146] = i
    cnt = 0
    sum = 0
    b1 = 200
    for i = b1 to 0 step -1
        cnt += 1
        sum += i
    end
    r[147] = cnt
    r[148] = sum
    r[149] = i
    cnt = 0
    sum = 0
    b1 = 200
    for i = 0 to b1
        cnt += 1
    end
    r[150] = cnt
    r[151] = sum
    r[152] = i
    cnt = 0
    sum = 0
    b1 = 200
    for i = b1 to 0 step -1
        cnt += 1
    end
    r[153] = cnt
    r[154] = sum
    r[155] = i
    cnt = 0
    sum = 0
    w1 = 260
    for i = 0 to w1
        cnt += 1
        sum += i
    end
    r[156] = cnt
    r[157] = sum
    r[158] = i
    cnt = 0
    sum = 0
    w1 = 260
    for i = w1 to 0 step -1
        cnt += 1
        sum += i
    end
    r[159] = cnt
    r[160] = sum
    r[161] = i
    cnt = 0
    sum = 0
    w1 = 260
    for i = 0 to w1
        cnt += 1
    end
    r[162] = cnt
    r[163] = sum
    r[164] = i
    cnt = 0
    sum = 0
    w1 = 260
    for i = w1 to 0 step -1
        cnt += 1
    end
    r[165] = cnt
    r[166] = sum
    r[167] = i
    cnt = 0
    sum = 0
    w1 = 20
    for i = 5 to w1
        cnt += 1
        sum += i
    end
    r[168] = cnt
    r[169] = sum
    r[170] = i
    cnt = 0
    sum = 0
    w1 = 20
    for i = w1 to 5 step -1
        cnt += 1
        sum += i
    end
    r[171] = cnt
    r[172] = sum
    r[173] = i
    cnt = 0
    sum = 0
    w1 = 20
    for i = 5 to w1
        cnt += 1
    end
    r[174] = cnt
    r[175] = sum
    r[176] = i
    cnt = 0
    sum = 0
    w1 = 20
    for i = w1 to 5 step -1
        cnt += 1
    end
    r[177] = cnt
    r[178] = sum
    r[179] = i
    cnt = 0
    sum = 0
    l1 = 260
    for i = 0 to l1
        cnt += 1
        sum += i
    end
    r[180] = cnt
    r[181] = sum
    r[182] = i
    cnt = 0
    sum = 0
    l1 = 260
    for i = l1 to 0 step -1
        cnt += 1
        sum += i
    end
    r[183] = cnt
    r[184] = sum
    r[185] = i
    cnt = 0
    sum = 0
    l1 = 260
    for i = 0 to l1
        cnt += 1
    end
    r[186] = cnt
    r[187] = sum
    r[188] = i
    cnt = 0
    sum = 0
    l1 = 260
    for i = l1 to 0 step -1
        cnt += 1
    end
    r[189] = cnt
    r[190] = sum
    r[191] = i
    cnt = 0
    sum = 0
    l1 = 65800
    for i = 65700 to l1
        cnt += 1
        sum += i
    end
    r[192] = cnt
    r[193] = sum
    r[194] = i
    cnt = 0
    sum = 0
    l1 = 65800
    for i = l1 to 65700 step -1
        cnt += 1
        sum += i
    end
    r[195] = cnt
    r[196] = sum
    r[197] = i
    cnt = 0
    sum = 0
    l1 = 65800
    for i = 65700 to l1
        cnt += 1
    end
    r[198] = cnt
    r[199] = sum
    r[200] = i
    cnt = 0
    sum = 0
    l1 = 65800
    for i = l1 to 65700 step -1
        cnt += 1
    end
    r[201] = cnt
    r[202] = sum
    r[203] = i
    cnt = 0
    sum = 0
    l1 = 256
    for i = 0 to l1
        cnt += 1
        sum += i
    end
    r[204] = cnt
    r[205] = sum
    r[206] = i
    cnt = 0
    sum = 0
    l1 = 256
    for i = l1 to 0 step -1
        cnt += 1
        sum += i
    end
    r[207] = cnt
    r[208] = sum
    r[209] = i
    cnt = 0
    sum = 0
    l1 = 256
    for i = 0 to l1
        cnt += 1
    end
    r[210] = cnt
    r[211] = sum
    r[212] = i
    cnt = 0
    sum = 0
    l1 = 256
    for i = l1 to 0 step -1
        cnt += 1
    end
    r[213] = cnt
    r[214] = sum
    r[215] = i
    cnt = 0
    sum = 0
    l1 = 0
    for i = 0 to l1
        cnt += 1
        sum += i
    end
    r[216] = cnt
    r[217] = sum
    r[218] = i
    cnt = 0
    sum = 0
    l1 = 0
    for i = l1 to 0 step -1
        cnt += 1
        sum += i
    end
    r[219] = cnt
    r[220] = sum
    r[221] = i
    cnt = 0
    sum = 0
    l1 = 0
    for i = 0 to l1
        cnt += 1
    end
    r[222] = cnt
    r[223] = sum
    r[224] = i
    cnt = 0
    sum = 0
    l1 = 0
    for i = l1 to 0 step -1
        cnt += 1
    end
    r[225] = cnt
    r[226] = sum
    r[227] = i
    cnt = 0
    sum = 0
    l1 = 3
    for i = 7 to l1
        cnt += 1
        sum += i
    end
    r[228] = cnt
    r[229] = sum
    r[230] = i
    cnt = 0
    sum = 0
    l1 = 3
    for i = l1 to 7 step -1
        cnt += 1
        sum += i
    end
    r[231] = cnt
    r[232] = sum
    r[233] = i
    cnt = 0
    sum = 0
    l1 = 3
    for i = 7 to l1
        cnt += 1
    end
    r[234] = cnt
    r[235] = sum
    r[236] = i
    cnt = 0
    sum = 0
    l1 = 3
    for i = l1 to 7 step -1
        cnt += 1
    end
    r[237] = cnt
    r[238] = sum
    r[239] = i
    cnt = 0
    sum = 0
    l1 = 65792
    for i = 0 to l1
        cnt += 1
    end
    r[240] = cnt
    r[241] = sum
    r[242] = i
    l1 = 300
    sum = 0
    for w = 0 to l1
        sum += w
    end
    r[243] = sum
    r[244] = w
    l1 = 2
    sum = 0
    for w = 260 to l1 step -1
        sum += w
    end
    r[245] = sum
    r[246] = w
    ; the end is greater than any WORD: the loop does not stop where the low WORD is the same
    l1 = 70000
    sum = 0
    for w = 0 to l1
        sum += 1
        if w == 4500
            break
        end
    end
    r[247] = sum
    r[248] = w
    endless()
    r[249] = cnt
    ; the sum of the two words does not fit into 16 bits, but the index is computed in 32
    w1 = 60000
    w = 30000
    for i = 4294922595 to 4294922601
        big[loww((w1 + w) / 2 + i)] = 77
    end
    r[250] = big[299]
    r[251] = big[304]
    r[252] = big[305]
    r[253] = big[298]
    l1 = 0
    sum = 0
    for w = 0 to l1
        sum += 1
    end
    r[254] = sum
    r[255] = w
    for i = 0 to 400
        big[loww(i)] = i
    end
    sum = 0
    for i = 0 to 399
        sum += big[loww(i + 1)]
    end
    r[256] = sum
    r[257] = big[299]
    for i = 65536 to 65536 + 300
        wa[loww(i)] = i + 1
    end
    r[258] = wa[0]
    r[259] = wa[299]
    r[260] = i
    for i = 299 to 0 step -1
        wa[loww(i)] = wa[loww(i - 1)]
    end
    r[261] = wa[299]
    r[262] = wa[1]
    for i = 0 to 300 step 2
        la[loww(i)] = i * 1000
    end
    r[263] = la[298]
    r[264] = la[297]
    r[265] = i
    i = 0
    while i < 300
        la[loww(i)] += 1
        if la[loww(i)] & 1
            i += 2
        else
            i += 1
        end
    end
    r[266] = la[298]
    r[267] = la[0]
    r[268] = i
    sum = 0
    for i = 0 to 100000
        if i == 5
            continue
        end
        if i > 400
            break
        end
        sum += i
    end
    r[269] = sum
    r[270] = i
    sum = 0
    for i = 0 to 400
        if i == 100
            i += 200
        end
        sum += i
    end
    r[271] = sum
    r[272] = i
end
