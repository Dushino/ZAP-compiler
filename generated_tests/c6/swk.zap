struct S
    byte a
end
S st
byte arr[4] = {7, 255, 0, 3}
byte r @40000
proc main()
    byte i = 0
    byte^ p = @i
    st.a = 7
    switch @i
        case 7
            r = 1
    end
end
