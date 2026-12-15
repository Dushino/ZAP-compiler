; The condition of a loop compares two WORD variables high bytes first (9 cycles while they differ);
; every relation in WHILE and REPEAT, bounds below and above 256 and across a page.
word i, n
word res[40] @ $0200
byte k

proc run(word lo, word hi)
    word c
    ; i < n
    c = 0
    i = lo
    n = hi
    while i < n
        c += 1
        i += 1
    end
    res[k] = c
    ; i <= n
    c = 0
    i = lo
    while i <= n
        c += 1
        i += 3
    end
    res[k + 1] = c
    ; n > i
    c = 0
    i = lo
    while n > i
        c += 1
        i += 7
    end
    res[k + 2] = c
    ; n >= i (counting down)
    c = 0
    i = hi
    n = lo
    while i >= n
        c += 1
        if i < 5
            break
        end
        i -= 5
    end
    res[k + 3] = c
    ; repeat … until i >= n
    c = 0
    i = lo
    n = hi
    repeat
        c += 1
        i += 2
    until i >= n
    res[k + 4] = c
    k += 5
end

proc main()
    k = 0
    run(0, 7)
    run(0, 255)
    run(0, 256)
    run(250, 600)
    run(300, 301)
    run(511, 513)
    run(1000, 999)
    run(65000, 65530)
end
