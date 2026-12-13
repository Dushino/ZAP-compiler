; Code called by an interrupt handler has its own local variables, temporaries and runtime
; routines.  The interrupt is simulated: return address and flags on the stack, JMP to the handler.
struct Point
  word x
  byte y
end

word r[16] @$9C40
word ticks
long total
word hist[8]
Point last
word seed = 7

; called only by the handler
func long scaled(long x, word n)
  long y
  y = x * n
  return y / 3
end

proc tick()
  word i
  byte k
  long l = 1000
  Point p
  ticks += 1
  for i = 0 to 8
    hist[i] += i
  end
  for k = 1 to 4
    l = scaled(l, k) + k
  end
  total += l
  p.x = ticks * 5
  p.y = 9
  last = p
end

proc handler() #keep #asm
    pha
    txa
    pha
    tya
    pha
    jsr _TICK
    pla
    tay
    pla
    tax
    pla
    rti
end

; used by both sides: a LONG result goes from one context to the other
func long triple(long x)
  return x * 3
end

proc slow_tick()
  seed = loww(triple(seed))
end

proc second_handler() #keep
  asm
    pha
    txa
    pha
    tya
    pha
  end
  slow_tick()
  asm
    pla
    tay
    pla
    tax
    pla
    rti
  end
end

word vector
word vector2

proc install() #asm
    lda #<_HANDLER
    sta _VECTOR
    lda #>_HANDLER
    sta _VECTOR+1
    lda #<_SECOND_HANDLER
    sta _VECTOR2
    lda #>_SECOND_HANDLER
    sta _VECTOR2+1
    rts
end

; as if an interrupt came here
proc interrupt() #asm
    lda #>@back
    pha
    lda #<@back
    pha
    php
    jmp (_VECTOR)
@back:
    rts
end

proc interrupt2() #asm
    lda #>@back
    pha
    lda #<@back
    pha
    php
    jmp (_VECTOR2)
@back:
    rts
end

func word work(word n)
  word i
  word s = 0
  byte k = 3
  long l = 5
  Point p
  p.x = 100
  p.y = 1
  for i = 0 to n
    s += i * k
    interrupt()
    l = l * 3 + s
    if (i & 3) == 0
      interrupt2()
    end
    p.x += p.y
  end
  r[0] = p.x                        ; 100 + n
  r[1] = loww(l)
  r[2] = highw(l)
  return s
end

proc main()
  word k
  for k = 0 to 8
    hist[k] = 0
  end
  ticks = 0
  total = 0
  install()
  r[3] = work(10)                   ; 3 * 45
  r[4] = ticks                      ; 10
  r[5] = loww(total)
  r[6] = highw(total)
  r[7] = hist[7]                    ; 70
  r[8] = last.x + last.y            ; 59
  r[9] = seed                       ; 7 * 27
  r[10] = loww(triple(100000))      ; 300000 & 65535
  r[11] = highw(triple(100000))     ; 4
end
