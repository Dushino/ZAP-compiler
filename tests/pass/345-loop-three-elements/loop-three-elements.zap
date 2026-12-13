; Three elements of different arrays in one statement of a loop.  Elements of 2 and 4 bytes have
; different offsets, and those that cross a page (or have an unknown distance d) are reached through
; a pointer: only one of them can have Y.  (The internal form of an operand got into the code.)
struct Quad
    byte x
    word y
    byte z
end
word r[16] @$9C40
word wa[200]
word wb[200]
Quad ta[200]
long la[100]

proc main()
    byte c
    byte d = 9
    word i
    word s
    for i = 0 to 200
        wa[i] = i * 259
        ta[i].x = low(i)
        ta[i].y = i * 77
    end
    for i = 0 to 100
        la[i] = i * 1000
    end

    for c = 60 to 80                    ; ta through a pointer, wa[c] in one page, wb[c + d] a pointer
        wb[c + d] = ta[c].x | wa[c]
    end
    r[0] = wb[69]
    r[1] = wb[75]
    r[2] = wb[88]

    for c = 60 to 80                    ; the same order, words
        wb[c + d] = ta[c].y & wa[c]
    end
    r[3] = wb[69]
    r[4] = wb[88]

    for c = 60 to 70                    ; wa and wb with the same offset, la with another one
        wb[c + d] = wa[c] + la[c]
    end
    r[5] = wb[69]
    r[6] = wb[78]

    for i = 120 to 140                  ; compound assignment and comparison
        ta[i + 2].y ^= wa[i]
        if wa[i] >= ta[i].y
            wb[i + d] = wa[i] - ta[i].y
        end
    end
    r[7] = ta[122].y
    r[8] = ta[141].y
    r[9] = wb[129]
    r[10] = wb[148]

    s = 0
    for c = 60 to 80
        if wb[c + d] == wa[c]
            s += 1
        end
        s += ta[c].y
    end
    r[11] = s
end
