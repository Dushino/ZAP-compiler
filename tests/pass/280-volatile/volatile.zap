; VOLATILE variables: global, local, static, array, struct, FOR bound, SWITCH selector,
; array index.  The simulator has no interrupts, so this test checks that programs using
; volatile variables still compute the right results in all variants; that every access
; is kept is checked on the generated code by generated_tests/volatile/check_volatile.py.
struct PT
    byte x
    byte y
end
volatile byte flag
volatile word cnt
volatile byte vi
volatile byte vbuf[4]
volatile PT vp
byte g
byte arr[8]
byte rb[12] @40000
word rw[2] @40012

proc bump()
    static volatile byte calls = 0
    calls += 1
    rb[11] = calls
end

proc main()
    volatile byte loc
    byte a, b, i, n
    flag = 1
    flag = 2                    ; both stores performed
    g = 1
    g = 2
    a = flag
    b = flag
    rb[0] = a + b               ; 04
    cnt = 1000
    cnt = cnt + 1
    rw[0] = cnt                 ; 03E9
    vi = 3
    arr[vi] = 7
    arr[vi] = arr[vi] + 1
    rb[1] = arr[3]              ; 08
    for i = 0 to 4
        vbuf[i] = i * 3
    end
    rb[2] = vbuf[3]             ; 09
    vp.x = 5
    vp.y = vp.x + 1
    rb[3] = vp.y                ; 06
    loc = 7
    loc = loc * 2
    rb[4] = loc                 ; 0E
    n = 0
    flag = 3
    for i = 0 to flag           ; bound read once: 3 passes
        n += 1
    end
    rb[5] = n                   ; 03
    switch flag
        case 3
            rb[6] = $33
    end                         ; 33
    vi = 0
    while vi < 5
        vi += 2
    end
    rb[7] = vi                  ; 06
    bump()
    bump()                      ; rb[11] = 02
    rb[8] = g                   ; 02
    rw[1] = cnt - 1             ; 03E8
end
