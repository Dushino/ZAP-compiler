; The TO bound and the STEP of a FOR loop are evaluated once, before the first pass.
; A variable bound is used directly only when the loop cannot change it; otherwise it is
; read once into a hidden temporary.  Each case counts the passes.
byte rb[12] @40000
byte g = 4

proc set_g()
    g = 10
end

proc noop()
end

proc main()
    byte i, n, k, cnt, s
    byte^ p
    ; 1: local bound changed in the body → 4 passes (bound read once)
    n = 4
    cnt = 0
    for i = 0 to n
        n = 10
        cnt += 1
    end
    rb[0] = cnt                     ; 04
    ; 2: global bound changed by a call in the body → 4 passes
    g = 4
    cnt = 0
    for i = 0 to g
        set_g()
        cnt += 1
    end
    rb[1] = cnt                     ; 04
    ; 3: global bound, no write in the body → used directly, 4 passes
    g = 4
    cnt = 0
    for i = 0 to g
        cnt += 1
    end
    rb[2] = cnt                     ; 04
    ; 4: local bound changed through a pointer → 3 passes
    n = 3
    p = @n
    cnt = 0
    for i = 0 to n
        p^ = 9
        cnt += 1
    end
    rb[3] = cnt                     ; 03
    ; 5: local bound (address not taken), a call in the body → used directly, 5 passes
    k = 5
    cnt = 0
    for i = 0 to k
        noop()
        cnt += 1
    end
    rb[4] = cnt                     ; 05
    ; 6: step changed in the body → step stays 2: 0, 2, 4 → 3 passes
    s = 2
    cnt = 0
    for i = 0 to 6 step s
        s = 1
        cnt += 1
    end
    rb[5] = cnt                     ; 03
    ; 7: bound used as the variable of a nested loop → 2 outer passes
    n = 2
    cnt = 0
    for i = 0 to n
        for n = 0 to 5
        end
        cnt += 1
    end
    rb[6] = cnt                     ; 02
    ; 8: bound changed in an ASM block → 3 passes
    n = 3
    cnt = 0
    for i = 0 to n
        asm
            lda #20
            sta _MAIN$N
        end
        cnt += 1
    end
    rb[7] = cnt                     ; 03
    rb[8] = n                       ; 14 (20, set by the ASM block)
    rb[9] = g                       ; 04
end
