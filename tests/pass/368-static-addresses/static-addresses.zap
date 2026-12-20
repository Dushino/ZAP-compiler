; The address of any object is a 16-bit value; what the linker knows needs no code: constant tables,
; sums with constants, the distance of two addresses.  The results do not depend on the memory layout.
struct S_T
    byte a
    word b
    byte c[4]
end
struct Entry
    word adr
    byte lo
    byte hi
    byte ^p
end
byte arr[10]
word wa[300]
byte m[4][5]
long la[8]
S_T s
S_T ps[4]
S_T ^sp = @ps[1]
byte ^pa[3]
byte ^p
word ^q
byte port_like @$9D00
const byte rom[4] = {5, 6, 7, 8}
word r[60] @$9C40
byte i, n
word w, w2
long l

const word words[8] = {@arr, @arr[3], @wa + 2, @wa[2], @ps[2].b, @rom[1], @port_like + 1, 1234}
const byte lows[3] = {low(@wa[5]), low(@m[1][2]), low(1000)}
const byte highs[3] = {high(@wa[5]), high(@m[1][2]), high(1000)}
const byte ^texts[3] = {@rom, @arr[1], @rom + 2}
const long longs[2] = {@la[1], 100000}
const Entry entries[2] = {{@wa[7], low(@wa[7]), high(@wa[7]), @rom[3]}, {17, 1, 2, @arr}}
word init[4] = {@arr, @wa[1], @s.b, 77}
Entry single = {@m[2], low(@m[2]), high(@m[2]), @rom[2]}
byte ^start = @arr + 4

proc check(word x, word y)
    r[n] = x - y
    n += 1
end

func byte get(byte ^x)
    return x^
end

proc main()
    byte loc = 9
    const word local_table[2] = {@loc, @arr[9]}
    i = 1
    w = @arr
    p = @arr
    q = @wa
    pa[1] = @arr[5]
    for n = 0 to 10
        arr[n] = n + 100
    end
    n = 0
    ; constant tables                                  (differences)
    check(words[0], w)                  ; 0
    check(words[i], w)                  ; 3
    w2 = q
    check(words[2], w2)                 ; 4
    check(words[i + 2], w2)             ; 4
    w2 = @ps
    check(words[4], w2)                 ; 15
    p = words[5]
    r[n] = p^                           ; 6
    n += 1
    check(words[6], $9D00)              ; 1
    check(words[7], 1000)               ; 234
    w2 = @wa[i + 4]
    check(lows[0] + (highs[0] << 8), w2)        ; 0
    w2 = @m[i][i + 1]
    check(lows[i] + (highs[i] << 8), w2)        ; 0
    check(lows[2] + (highs[2] << 8), 0) ; 1000
    r[n] = texts[0]^ * 100 + texts[2]^  ; 507
    n += 1
    r[n] = texts[i]^                    ; 101
    n += 1
    w2 = @la[i]
    check(loww(longs[0]), w2)           ; 0
    r[n] = highw(longs[0])              ; 0
    n += 1
    w2 = @wa[i + 6]
    check(entries[0].adr, w2)           ; 0
    check(entries[0].lo + (entries[0].hi << 8), w2)     ; 0
    r[n] = entries[0].p^ * 10 + entries[i].adr          ; 97
    n += 1
    ; initialized variables
    check(init[0], w)                   ; 0
    w2 = q
    check(init[1], w2)                  ; 2
    w2 = @s
    check(init[2], w2)                  ; 1
    check(init[3], 0)                   ; 77
    w2 = @m[i + 1]
    check(single.adr, w2)               ; 0
    check(single.lo + (single.hi << 8), w2)     ; 0
    r[n] = single.p^ + start^           ; 111
    n += 1
    p = local_table[0]
    r[n] = p^                           ; 9
    n += 1
    ; expressions
    check(@arr + 5, w)                  ; 5
    check(5 + @arr - 2, w)              ; 3
    check(@arr[7] - 3 + i, w)           ; 5
    w2 = @wa
    check(@wa + 3, w2)                  ; 6
    check(@wa[4] - 1, w2)               ; 6
    r[n] = @wa[9] - @wa[2]              ; 7
    n += 1
    r[n] = @arr[9] - @arr               ; 9
    n += 1
    r[n] = @ps[3] - @ps[1]              ; 2
    n += 1
    check(@sp^, @ps)                    ; 7
    check(@sp^.b, @ps)                  ; 8
    p = @arr[2]
    check(@p^, w)                       ; 2
    check(@pa[i]^, w)                   ; 5
    check(@(p + 1)^, w)                 ; 3
    r[n] = (@arr + 6)^ + (@wa + i)^     ; 106
    n += 1
    r[n] = get(@arr + 8)                ; 108
    n += 1
    r[n] = peek(@arr + 4)               ; 104
    n += 1
    poke(@arr + 4, 44)
    r[n] = arr[4]                       ; 44
    n += 1
    l = @arr + 3
    w2 = loww(l)
    check(w2, w)                        ; 3
    r[n] = highw(l)                     ; 0
    n += 1
    l = 70000
    l += @arr[1] - @arr
    r[n] = loww(l)                      ; 4465
    n += 1
    ; comparisons with every operator
    w2 = w + 5
    r[n] = (w2 == @arr + 5) + (w2 != @arr + 5) * 2 + (w2 < @arr + 5) * 4 + (w2 <= @arr + 5) * 8 + (w2 > @arr + 5) * 16 + (w2 >= @arr + 5) * 32      ; 41
    n += 1
    r[n] = (@arr + 4 < w2) + (@arr + 6 < w2) * 2 + (@arr + 4 <= w2) * 4 + (@arr + 6 >= w2) * 8 + (@arr + 5 == w2) * 16   ; 29
    n += 1
    if p < @arr[3] && p >= @arr[2]
        r[n] = 1                        ; 1
    end
    n += 1
    if p > @arr[1] && @arr[2] == p
        r[n] = 2                        ; 2
    end
    n += 1
    w2 = 0
    for p = @arr[1] to @arr + 4
        w2 += p^
    end
    r[n] = w2                           ; 101 + 102 + 103
    n += 1
    r[n] = low(@arr + 1) == low(w + 1) && high(@arr + 1) == high(w + 1)     ; 1
end
