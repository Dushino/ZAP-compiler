; An array field needs all values, too.
struct Item
    byte code[3]
    byte count
end
proc main()
    Item z = {{1,2},4}
end
