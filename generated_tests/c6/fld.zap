struct SS
    byte fb
    word fw
    long fl
end
SS st
word r[4] @40000
long b1 = 200
byte b2 = 100
long l1 = $12345678
proc main()
    st.fw = l1 + b2
    r[0] = st.fw
    st.fl = l1 + b2
    r[1] = loww(st.fl)
    r[2] = highw(st.fl)
end
