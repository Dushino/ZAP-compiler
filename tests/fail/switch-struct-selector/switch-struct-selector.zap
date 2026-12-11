; A whole struct cannot be a SWITCH selector (a scalar field can)
struct S
    byte a
end
S st
proc main()
    switch st
        case 1
            st.a = 1
    end
end
