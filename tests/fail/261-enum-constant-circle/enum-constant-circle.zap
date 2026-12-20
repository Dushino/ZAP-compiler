; The constant needs the enum and the enum the constant.
const byte SPEED = Mode.SLOW * 2
const byte LAST = SPEED
enum Mode
    SLOW = 1
    FAST = LAST + 1
end
proc main()
end
