; A struct literal follows the rules of an initializer, also in a procedure that nobody calls.
struct Item
    byte code[3]
    byte count
end
proc show(Item i)
end
proc unused()
    show({{1,2,3}})
end
proc main()
end
