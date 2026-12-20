; Struct values copied from / to variables, array elements, fields, p^, const structs,
; function results and parameters; p = q of struct pointers copies 2 bytes only.
struct PT
    byte x
    word y
    long z
end
struct BX_T
    byte t
    PT p
    PT pa[3]
end
const PT cp = {7, 1000, 100000}
word r[26] @40000
PT g1
PT g2
word guard1 = $1111
PT arr[5]
PT big[60]
BX_T bx
PT ^gp, ^gq
word guard2 = $2222

func PT mk(byte a)
    PT t
    t.x = a
    t.y = 500 + a
    t.z = 70000 + a
    return t
end
func byte one(byte v)
    word w = v
    w = w * w * 3
    return v
end
func word sum(PT p)
    return p.x + p.y + LOWW(p.z)
end
proc main()
    byte i = 2
    PT l1 = cp
    PT l2 = mk(3)
    PT l3
    r[0] = sum(l1)              ; 7+1000+34464 = 35471
    r[1] = sum(l2)              ; 3+503+4467 = 4973
    arr[i] = l1
    r[2] = sum(arr[2])          ; 35471
    big[i + 50] = l2
    r[3] = sum(big[52])         ; 4973
    gp = @arr[2]
    l3 = gp^
    r[4] = sum(l3)              ; 35471
    gq = gp
    r[5] = gq^.y                ; 1000
    r[6] = guard2               ; 8738
    gq^ = mk(4)
    r[7] = sum(arr[2])          ; 4 + 504 + 4468 = 4976
    bx.p = l1
    bx.pa[1] = cp
    bx.pa[i] = bx.p
    r[8] = sum(bx.pa[2])        ; 35471
    r[9] = sum(bx.pa[one(1)])   ; 35471
    arr[one(3)] = arr[one(2)]
    r[10] = sum(arr[3])         ; 4976
    big[one(5)] = big[one(52)]
    r[11] = sum(big[5])         ; 4973
    (gp + 1)^ = (gp - 2 + i)^
    r[12] = sum(arr[3])         ; 4976
    r[13] = sum(cp)             ; 35471
    r[14] = sum(gp^)            ; 4976
    r[15] = cp.y                ; 1000
    r[16] = guard1              ; 4369
    g1 = {1, 2, 3}
    g2 = g1
    r[17] = sum(g2)             ; 6
    r[18] = sum(mk(one(2)))     ; 2+502+4466 = 4970
    ; comparison of struct values at any location
    r[19] = 1
    if arr[3] == big[one(5)] || arr[i] != gp^
        r[19] = 0
    end
    r[20] = 0
    if arr[one(2)] == gp^ && bx.pa[i] == cp && big[i + 50] == l2 && (gp + 1)^ == arr[one(3)]
        r[20] = 1               ; 1
    end
end
