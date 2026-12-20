; The value of an enum member can use the members above it.
.include "state.zaplib"

enum Flags
    READ = 1
    WRITE = Flags.READ << 1
    BOTH = Flags.READ | Flags.WRITE
    NEXT                                ; BOTH + 1
    LAST = flags.next * 2 + ONE         ; upper and lower case do not matter
    COUNT = Flags.LAST + 1
end
const byte ONE = Address.TOP - $07BF    ; the constant and its enum are declared later

enum word Address
    PAGE = $0400
    TOP = Address.PAGE + 40 * 24
    BELOW
end

byte res[12] @$0600
byte table[Flags.BOTH]

proc main()
    static byte s = Flags.WRITE
    res[0] = Flags.READ                 ; 1
    res[1] = s                          ; 2
    res[2] = Flags.BOTH                 ; 3
    res[3] = Flags.NEXT                 ; 4
    res[4] = Flags.LAST                 ; 9
    res[5] = Flags.COUNT                ; 10
    res[6] = LOW(Address.BELOW)         ; $07C1
    res[7] = HIGH(Address.BELOW)
    switch s
        case Flags.READ
            res[8] = 1
        case Flags.WRITE
            res[8] = 2
    end
    state_test()                        ; an enum with the same name, private in a module
    for s = 0 to Flags.BOTH             ; the size of table
        table[s] = s
        res[11] += s + 1                ; 1 + 2 + 3
    end
end
