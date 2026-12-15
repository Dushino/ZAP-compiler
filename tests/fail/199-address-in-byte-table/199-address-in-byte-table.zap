; An address has two bytes
proc handler()
end
const byte low_bytes[1] = {low(@handler)}
const byte table[2] = {1, @handler}
proc main()
    byte i = 1
    i = low_bytes[0]
    i = table[i]
end
