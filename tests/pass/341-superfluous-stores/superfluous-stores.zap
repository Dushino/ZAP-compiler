; The value that a procedure leaves in its parameter must not be taken for the next argument,
; and stores of a value that a variable has on every path are superfluous only there.
word r[12] @$9C40
word g
long total

proc twice(byte ^q, word n)
  n = n * 2
  g += n
  q^ += 1
  n = 5
end

proc shared(byte ^q, word n, word m)
  word t
  t = n + m
  g = t
  q^ += 1
  t = 9
  m = 3
  n = 1
end

proc in_loops()
  byte i = 0
  word w
  long l = 0
  w = 7
  while i < 3               ; w is 7 in every pass
    w = 7
    l += 1
    g += w
    i += 1
  end
  r[6] = g                  ; 21
  r[7] = loww(l)            ; 3
  i = 0
  while i <= 9              ; i < 10
    w = 7
    if i > 4                ; i >= 5
      w = 8
    end
    g += w
    i += 1
  end
  r[8] = g                  ; 21 + 35 + 40
  r[9] = w                  ; 8
  w = 1000
  while w > 255             ; w >= 256: only the high byte
    w -= 100
  end
  r[10] = w                 ; 200
  i = 255
  w = 0
  while i > 0 && w <= 300
    i -= 1
    w += 2
  end
  r[11] = i + w             ; 104 + 302
end

proc main()
  byte b = 0
  word u
  g = 0
  twice(@b, 5)
  twice(@b, 5)
  r[0] = g                  ; 20
  twice(@b, 5)
  r[1] = g                  ; 30
  shared(@b, 1, 3)
  r[2] = g                  ; 4
  shared(@b, 1, 3)
  r[3] = g                  ; 4
  u = 9
  shared(@b, 2, u)
  r[4] = g                  ; 11
  r[5] = b                  ; 6
  g = 0
  in_loops()
end
