; An array name is an address, not a value: it cannot be a SWITCH selector
byte arr[4]
proc main()
    switch arr
        case 1
            arr[0] = 1
    end
end
