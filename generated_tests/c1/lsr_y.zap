; LSR (TMP2 slot) assumes Y=0 in the whole loop body; a call passing 3 args sets Y
byte big[300]
byte cnt @40000 = 0
byte hits @40001 = 0

proc touch(byte a, byte b, byte c)
    cnt = cnt + c
end

proc main()
    byte i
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
end
