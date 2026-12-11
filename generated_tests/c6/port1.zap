port byte AUDF1 @$D200
port byte JOY @$D300 #RD
port byte SND @$D400 #WR
port struct VIA
    byte ORB
    byte ORA #RD
    byte CTRL #WR
end
VIA VIA1 @$9C00
struct OLD #PORT
    byte A
end
byte r @40000
proc main()
    AUDF1 = 1
    r = JOY
    SND = 3
    VIA1.ORB = 4
    r = VIA1.ORA
    VIA1.CTRL = 5
end
