; FOR loops whose variable is global, or a WORD that is read in every pass.  A global variable counts the
; remaining passes when nobody can read it during the loop; behind the loop, after BREAK and after RETURN
; it must have the usual value.  A called routine and a pointer must see every value.
word wa[400]
byte ba[40]
word i
byte b
byte c
byte n
long l
word last
word r[40] @$9C40
byte at

proc note(word v)
    r[at] = v
    at += 1
end

proc check()
    word k
    word sum
    sum = 0
    for k = 0 to 400
        sum = sum * 3 + wa[k]
    end
    note(sum)
end

proc seen()
    c += b
end

proc early()
    for b = 0 to 20
        c += 1
        if c == 7
            return
        end
    end
end

proc main()
    word j
    byte ^pb
    at = 0
    for i = 0 to 400
        wa[i] = $0707
    end
    check()
    note(i)
    for i = 0 to 300
        wa[i] = i
    end
    check()
    note(i)
    last = 257
    for i = 0 to last
        wa[i] = i + 5
    end
    check()
    note(i)
    for j = 10 to 310
        wa[j] = j
    end
    check()
    note(j)
    for i = 300 to 1 step -1
        wa[i] = i
    end
    check()
    note(i)
    for j = 5 to 260
        wa[j] = wa[j] + j
        wa[j - 5] = j
    end
    check()
    c = 0
    for b = 0 to 20             ; a called routine reads the counter
        seen()
    end
    note(c)
    note(b)
    c = 0
    early()                     ; RETURN out of the loop
    note(b)
    c = 0
    for b = 3 to 20             ; BREAK
        c += 2
        if c > 9
            break
        end
    end
    note(b)
    pb = @n
    c = 0
    for n = 0 to 20             ; a pointer reads the counter
        c += pb^
    end
    note(c)
    note(n)
    c = 0
    for i = 0 to 300 step 7     ; CONTINUE
        if (c & 1) == 0
            c += 3
            continue
        end
        c += 1
    end
    note(c)
    note(i)
    c = 0
    for b = 0 to 5
        for i = 0 to 3
            c += 1
        end
    end
    note(c)
    note(b)
    note(i)
    last = 0
    for i = 0 to last           ; no pass at all
        c += 1
    end
    note(c)
    note(i)
    for l = 0 to 300
        ba[3] += 1
        ba[4] += 2
    end
    note(ba[3])
    note(ba[4])
    note(loww(l))
    for b = 200 to 5 step -3
        c += 1
    end
    note(c)
    note(b)
end
