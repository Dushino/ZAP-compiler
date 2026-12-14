; The value of a constant decides, not the type it was declared with
const long SMALL = 5
const long FAR = 70000
byte arr[10]
byte ^p
proc main()
    p = @arr + SMALL
    p = @arr + FAR
end
