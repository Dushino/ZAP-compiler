; The author of this software stands in solidarity with 🇺🇦 Ukraine. We believe in a world where international borders are respected and human rights are upheld. We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


; https://github.com/pedromagician/Atari800-benchmarks/blob/main/a.act

.ifndef ATARI
    .define ATARI
.endif


.include "../lib/stdio.zap"
.include "../lib/types.zap"
.include "../lib/string.zap"
.include "../lib/atari/atari_gtia.zap"


; ---------------------------------------------------
byte time[3] @18    ; Atari timer
byte SDMCTL @559


; ---------------------------------------------------
proc start()

    ; wait for VBI to have solid measurement start
    asm
            lda 20
        _start_loop:
            cmp 20
            beq _start_loop
    end

    time[0] = 0
    time[1] = 0
    time[2] = 0
end


; ---------------------------------------------------
proc finish(byte id)
    byte t1, t2, t3

    t1 = time[0]
    t2 = time[1]
    t3 = time[2]

    puts("\n")
    putchar(id)
    putchar(':')

    putx(t1)    
    putx(t2)
    putx(t3)
    puts("\n")

    getc()
end


; ---------------------------------------------------
; https://github.com/pedromagician/Atari800-benchmarks/blob/main/a.act
; Action!:     522      = 10.44s
; Zap! $012B = 299 / 50 =  5.98s
proc test_a()
  word I

  start()
  FOR I=1 TO 501
    puts("HELLO\n")
  end
  finish('A')
end


; ---------------------------------------------------
; https://github.com/pedromagician/Atari800-benchmarks/blob/main/b.act
; Action!: 5 = 0.10s
; Zap! $0002 = 2 / 50 = 0.01s
proc test_b()
    word I,X #KEEP

    start()
    FOR I=1 TO 3001 
        X=45
    end    
    finish('B')
end


; ---------------------------------------------------
; https://github.com/pedromagician/Atari800-benchmarks/blob/main/c.act
; Action!: 5 = 0.10s
; Zap! $0002 = 2 / 50 = 0.02s
proc test_c()
    word I,X = 0 #KEEP

    start()
    FOR I=1 TO 3001
        X=X+1
    end
    finish('C')
end


; ---------------------------------------------------
; https://github.com/pedromagician/Atari800-benchmarks/blob/main/d.act
; Action!: 167 = 3.34s; 
; Zap! $000D =  13 / 50 = 0.26s
proc test_d()
    word A,B,X,C #KEEP

    start()
    FOR A=1 TO 16
        X=0 
        C=0
        FOR B=1 TO 201
          C=B+2*B
          X=X+B*2
          C=(C-B)/2
        end
    end    
    finish('D')
end


; ---------------------------------------------------
; https://github.com/pedromagician/Atari800-benchmarks/blob/main/e.act
; Action!: 76 = 1.52s
; Zap! $0023 =  35 / 50 = 0.70s
; 1899 prime numbers calculated - correct! (interval is 1 - 16384)
; https://pocitat.cz/prvocisla-kalkulacka/
proc test_e()
    const word max = 8192
    byte flags[max] #KEEP
    word count = 0 #KEEP
    word i, prime, k #KEEP
    
    start()
    SDMCTL = 0
    for i=0 to max
        flags[i] = 1
    end

    for i=0 to max
        if flags[i]
            prime = i*2+3
            k = i + prime
    
            while k <= max-1
                flags[k] = 0
                k += prime
            end
            count += 1
        end
    end
    SDMCTL = 34
    ;putx(high(count))    
    ;putx(low(count))
    finish('E')    
end


; ---------------------------------------------------
; https://github.com/pedromagician/Atari800-benchmarks/blob/main/f.act
; Action!: 26 = 0.52s
; Zap! $0005 =   5 / 50 = 0.10s
proc test_f()
    byte i,j
    word scrstart @88
    word scr

    GRAPHICS(24)
    scr = scrstart
    start()    
    FOR i=0 TO 32
        FOR j=0 TO 240
            POKE(scr + j, 255)
        end
        scr += 240
    end    
    GRAPHICS(0)
    finish('F')      
end


; ---------------------------------------------------
proc main()

    test_a()
    test_b()
    test_c()
    test_d()
    test_e()
    test_f()
    puts("Done")
end
