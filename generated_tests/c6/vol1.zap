volatile byte flag
volatile word cnt
byte arr[4]
proc main()
    volatile byte loc
    static volatile byte st = 1
    flag = 1
    cnt = cnt + 1
    loc = flag
end
