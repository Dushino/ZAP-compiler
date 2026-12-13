; -O1: a variable whose address is used can change through a pointer, also inside of a called
; procedure, in an assembler routine or with POKE; its value in a register must not be reused.
word r[14] @$9C40
struct S
    byte a
    word w
end
byte limit = 0
byte other = 0
word big = 0
byte arr[8]
byte ^table[2] = {@limit, @other}
S st = {3, 1000}

proc set(byte ^p, byte v)
    p^ = v
end

proc set_at(word address, byte v)
    POKE(address, v)
end

proc add_asm(byte ^p) #asm
    ldy #0
    lda (_ADD_ASM$P),y
    clc
    adc #2
    sta (_ADD_ASM$P),y
    rts
end

proc by_pointer()
    byte i = 0
    byte n = 0
    limit = 3
    while i < limit
        i += 1
        n += 1
        if i == 2
            set(@limit, 6)
        end
    end
    r[0] = n
end

proc by_poke()
    byte i
    byte x = 5
    word sum = 0
    for i = 0 to 4
        sum += x
        set_at(@x, x + 1)
    end
    r[1] = sum                  ; 5 + 6 + 7 + 8
end

proc by_asm()
    byte x = 1
    byte n = 0
    repeat
        add_asm(@x)
        n += 1
    until x > 9
    r[2] = n * 100 + x
end

proc by_table()
    byte i
    other = 7
    limit = 9
    for i = 0 to 2
        table[i]^ = table[i]^ + 1
    end
    r[3] = limit * 100 + other
end

proc by_word_pointer()
    word ^p = @big
    byte i
    big = 100
    for i = 0 to 3
        big += 1
        p^ = p^ + 10
    end
    r[4] = big
end

proc by_struct_pointer()
    S ^p = @st
    byte i
    for i = 0 to 3
        st.w += 1
        p^.w = p^.w + 5
        p^.a = st.a + 1
    end
    r[5] = st.w
    r[6] = st.a
end

proc by_element()
    byte ^p = @arr[2]
    byte i
    arr[2] = 1
    for i = 0 to 5
        p^ = arr[2] + arr[2]
    end
    r[7] = arr[2]
end

; the constant in the loop, A is needed for something else
proc constants()
    byte i
    byte low1 = 9
    word t = 0
    byte flag
    for i = 1 to 5
        flag = 0
        if arr[i] == 32
            flag = 5
        end
        low1 = low1 + flag
        t += i * 3
    end
    r[8] = t
    r[9] = low1
end

proc main()
    by_pointer()
    by_poke()
    by_asm()
    by_table()
    by_word_pointer()
    by_struct_pointer()
    by_element()
    constants()
end
