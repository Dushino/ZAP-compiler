; Names marked #NOEXPORT belong to their module: two modules (and this program) use the same names for
; different things.  Every file sees its own ones.
.include "uart.zaplib"
.include "disk.zaplib"

byte res[24] @$0600
byte state = 99                 ; public here, private in both modules
const byte SIZE = 7             ; an enum in disk.zaplib

struct Item
    byte a
    byte b
    byte c
end

func byte next(byte v = SIZE)   ; a procedure in uart.zaplib, a variable in disk.zaplib
    return v + 1
end

proc main()
    Item it = {1, 2, 3}
    uart_run(@res)
    disk_run(@res + 8)
    res[16] = state
    res[17] = SIZE
    res[18] = sizeof(Item)
    res[19] = it.c
    res[20] = next()
    res[21] = next(1)
    res[22] = uart_count()
    res[23] = disk_count()
end
