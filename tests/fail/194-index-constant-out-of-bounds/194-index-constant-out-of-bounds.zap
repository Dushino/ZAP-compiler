; Named constants and arithmetic with them are checked like numbers
const byte N = 10
byte arr[N]
proc main()
    byte b = arr[N - 1]
    arr[N] = b
end
