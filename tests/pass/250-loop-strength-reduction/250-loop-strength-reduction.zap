; Regression: loop strength reduction (running pointer for arr[i] in for loops)
; 1) A call inside the loop body changes Y (3rd argument is passed in Y);
;    the running-pointer access must not assume Y = 0.
; 2) A constant fill loop must store the constant, not the loop counter
;    (the loop condition reloads A every iteration).
; 3) while v <= K / arr[v] = c / v = v + s  with BYTE and WORD loop variables:
;    stores must land in the array and v must hold its final value after the loop.
; Arrays are larger than 256 bytes so they are not accessed with abs,Y indexing.

byte big[300]
byte arr[300]
byte cnt     @40000 = 0
byte hits    @40001 = 0
byte f0      @40002 = 0
byte f9      @40003 = 0
byte f10     @40004 = 0
byte wi      @40005 = 0
byte w2      @40006 = 0
byte w5      @40007 = 0
byte w6      @40008 = 0
word ww      @40009 = 0

proc touch(byte a, byte b, byte c)
    cnt = cnt + c
end

proc main()
    byte i
    byte k = 2
    word w = 3

    ; --- 1) call in body (TMP2 running pointer) ---
    big[0] = 0
    big[1] = 7
    big[2] = 0
    big[3] = 7
    big[4] = 7
    big[5] = 7
    for i = 0 to 6
        if big[i] == 0
            touch(1, 2, 3)
            hits = hits + 1
        end
    end

    ; --- 2) constant fill (TMP0 running pointer) ---
    for i = 0 to 10
        big[i] = 5
    end
    f0 = big[0]
    f9 = big[9]
    f10 = big[10]

    ; --- 3) while loops ---
    while k <= 5
        arr[k] = 9
        k = k + 1
    end
    wi = k
    w2 = arr[2]
    w5 = arr[5]
    w6 = arr[6]
    while w <= 8
        arr[w] = 4
        w = w + 1
    end
    ww = w
end
