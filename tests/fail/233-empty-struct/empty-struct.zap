; A struct without fields has the size 0: elements of an array would have one address.
struct Point
    byte x
end
struct Nothing
end
Nothing n
proc main()
end
