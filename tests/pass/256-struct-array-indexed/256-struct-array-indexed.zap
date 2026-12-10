; Struct arrays <= 256 bytes: arr[i].field via base+field_offset,Y with Y = i*sizeof
; (sizes 2/3/4/12, nested struct, WORD/LONG/pointer fields, if inside loop); a
; 300-byte struct array keeps the generic pointer path.
struct Sprite
    byte x
    byte y
    byte dx
    byte dy
end
struct Rec3
    byte a
    word w
end
struct Pt
    byte px
    byte py
end
struct Obj
    byte id
    Pt pos
    long score
    byte^ name
end
Sprite sprites[8]
Rec3 recs[85]           ; 255 bytes: still indexed (size 3, odd)
Obj objs[4]             ; nested struct + long + pointer fields
Rec3 bigrecs[100]       ; 300 bytes: generic path
byte nm = $4E
byte r[32] @40000

proc move()
    byte i
    for i = 0 to 8
        sprites[i].x = sprites[i].x + sprites[i].dx
        sprites[i].y = sprites[i].y + sprites[i].dy
        if sprites[i].x > 200
            sprites[i].dx = 0
        end
    end
end

proc main()
    byte i
    byte k = 84
    for i = 0 to 8
        sprites[i].x = i
        sprites[i].y = i + 10
        sprites[i].dx = 1
        sprites[i].dy = 2
    end
    sprites[7].x = 200
    move()
    move()
    recs[k].a = $AA
    recs[k].w = $1234
    recs[3].w = $5678
    i = 2
    objs[i].id = 9
    objs[i].pos.py = $77
    objs[i].score = $11223344
    objs[i].name = @nm
    objs[1].pos.px = $66
    bigrecs[99].w = $BEEF
    k = 99
    bigrecs[k].a = bigrecs[k].a + 3

    r[0] = sprites[0].x                 ; 02
    r[1] = sprites[3].y                 ; 0D + 4 = 11h
    r[2] = sprites[7].x                 ; C9 (200+1, then dx=0)
    r[3] = sprites[7].dx                ; 00
    i = 5
    r[4] = sprites[i].dy                ; 02
    k = 84
    r[5] = recs[k].a                    ; AA
    r[6] = low(recs[k].w)               ; 34
    r[7] = high(recs[k].w)              ; 12
    i = 3
    r[8] = high(recs[i].w)              ; 56
    i = 2
    r[9] = objs[i].id                   ; 09
    r[10] = objs[i].pos.py              ; 77
    r[11] = high(highw(objs[i].score))  ; 11
    r[12] = low(loww(objs[2].score))    ; 44
    r[13] = (objs[i].name)^             ; 4E
    i = 1
    r[14] = objs[i].pos.px              ; 66
    r[15] = high(bigrecs[99].w)         ; BE
    r[16] = bigrecs[99].a               ; 03
end
