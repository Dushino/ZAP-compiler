; PORT as a prefix modifier (like const / static / volatile); #RD / #WR stay suffixes.
; Ports are placed in RAM at the dumped addresses so that reads and writes are visible.
; The deprecated #PORT suffix is still accepted (with a warning) — checked at the end.
port byte DATA @40000               ; read / write
port byte STATUS @40001 #RD         ; read-only
port byte CTRL @40002 #WR           ; write-only
port word TIMER @40004              ; 16-bit register

port struct CHIP #RD                ; struct default: read-only fields
    byte ID                         ; inherits #RD
    byte CMD #WR                    ; write-only
    byte REG #RD #WR                ; both
end
CHIP C1 @40006

port union PAIR
    byte LO
    word W
end
PAIR P1 @40010

struct MIXED                        ; a plain struct with one port field
    byte plain
    port byte hw
end
MIXED M @40012

port CHIP C2 @40014 #WR             ; instance override: unqualified fields write-only

; deprecated spellings (warnings, same meaning)
byte OLDP @40017 #PORT
struct OLDS #PORT
    byte F
end
OLDS O1 @40018

byte r[6] @40020

proc main()
    DATA = $11
    r[0] = DATA                     ; 11
    r[1] = STATUS                   ; 00 (RAM behind the port)
    CTRL = $22
    TIMER = $1234
    r[2] = low(TIMER)               ; 34
    C1.CMD = $33
    C1.REG = $44
    r[3] = C1.REG + C1.ID           ; 44
    P1.W = $5566
    r[4] = P1.LO                    ; 66
    M.plain = 1
    M.hw = $77
    C2.ID = $88                     ; write allowed through the #WR instance
    OLDP = $99
    O1.F = $AA
    r[5] = OLDP                     ; 99
end
