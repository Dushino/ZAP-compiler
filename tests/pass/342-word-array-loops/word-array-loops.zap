; Loops over arrays of WORD, LONG and small structs: the position in the array is kept as a byte
; offset (2 * i, 4 * i) and pointers to pages, and a loop whose body does not need the counter
; counts down.  Every change of the counter, every page and every use behind the loop must agree.
struct Quad
  byte x
  word y
  byte z
end

; two views of the same 4 bytes: w is at 0..1, s.b at 1..2
struct Shifted
  byte pad
  word b
  byte last
end
union Cell
  word w
  long all
  Shifted s
end

word r[34] @$9C40
Cell cells[100]
word wa[400]
word wb[400]
long la[150]
Quad q[100]
word tiny[8]
word ^pw = @wa
word g

func word sum(word ^p, word n)
  word i
  word s = 0
  for i = 0 to n
    s += p[i]
  end
  return s
end

proc fill()
  word i
  byte b
  for i = 0 to 400                  ; crosses three pages, i is not used
    wa[i] = 1
  end
  r[0] = sum(@wa, 400) + i          ; 800
  for i = 0 to 256                  ; 256 passes
    wa[i] = 2
  end
  r[1] = sum(@wa, 400) + i          ; 400 + 256 + 256
  for i = 399 to 99 step -1         ; down, from an odd place in a page
    wa[i] = 3
  end
  r[2] = sum(@wa, 400) + i          ; 200 + 900 + 99
  for i = 10 to 300 step 3          ; 97 passes
    wa[i] = 0
  end
  r[3] = wa[10] + wa[12] + wa[13] + wa[298] + i     ; 0 + 2 + 0 + 0 + 301
  for b = 0 to 200                  ; BYTE counter, 400 bytes
    wb[b] = 7
  end
  r[4] = sum(@wb, 400) + b          ; 1600
  for b = 0 to 100                  ; all in one page
    wb[b] = b
  end
  r[5] = sum(@wb, 400)              ; 4950 + 700
  for i = 130 to 200                ; another page, constant
    wb[i] = 1
  end
  r[6] = sum(@wb, 400)              ; 4950 + 210 + 70
end

proc copies()
  word i
  for i = 0 to 400
    wa[i] = i
    wb[i] = 1000 - i
  end
  for i = 0 to 399
    wa[i] = wa[i + 1]               ; two distances from one counter
  end
  r[7] = wa[0] + wa[127] + wa[398] + wa[399]        ; 1 + 128 + 399 + 399
  for i = 0 to 400
    wa[i] = wb[i] + wa[i]           ; carry between the bytes
  end
  r[8] = wa[0] + wa[300]            ; 1001 + 1001
  for i = 0 to 400
    wa[i] -= wb[i]
    wb[i] = wb[i] ^ $FF00
  end
  r[9] = wa[255] + low(wb[3])       ; 256 + low(997)
  for i = 0 to 150
    la[i] = wa[i]
    la[i] += 70000
  end
  r[10] = loww(la[149]) - 4464      ; 150
  r[11] = highw(la[149])            ; 1
  for i = 0 to 150
    wb[i] = loww(la[i])
  end
  r[12] = wb[140] - 4464            ; 141
end

proc structs()
  word i
  byte k
  for i = 0 to 100
    q[i].x = low(i)
    q[i].y = i * 300
    q[i].z = 5
  end
  r[13] = q[99].x + q[99].y + q[99].z + q[64].y     ; 99 + 29700 + 5 + 19200
  for k = 0 to 100
    q[k].y += q[k].x
  end
  r[14] = q[99].y + q[0].y          ; 29799
  for i = 1 to 100
    q[i] = q[i - 1]
  end
  r[15] = q[99].y + q[99].z         ; 0 + 5
end

; the counter changes in the body, or its value is needed
proc counters(word n, byte e)
  word i
  word t = 0
  byte passes = 0
  for i = 0 to 300
    wa[i] = 1
    i += 2
  end
  r[16] = wa[0] + wa[3] + wa[6] + wa[297] + i       ; 4 + 300
  i = 5
  while i < 300
    t += wb[i] & 1
    i = i * 2
  end
  r[17] = i                         ; 320
  for i = 0 to n                    ; the number of passes in a variable
    passes += 1
  end
  r[18] = passes * 1000 + i         ; 600 = 88 + 2 * 256
  for i = n to 0 step -1
    passes += 1
  end
  r[19] = passes * 1000 + i         ; 176
  for i = 0 to e
    passes += 1
  end
  r[20] = passes * 1000 + i         ; 176 + 3
  for e = 10 to 250                 ; BYTE: 240 passes
    passes += 1
  end
  r[21] = passes * 1000 + e         ; 179 + 240 - 256
  for e = e to 1 step -1            ; 249 passes
    passes += 1
  end
  r[22] = passes * 1000 + e
  t = 0
  for i = 0 to 1000                 ; left by break: the value of i is needed
    t += 3
    if t > 100
      break
    end
  end
  r[23] = i                         ; 33
  for i = 0 to 0
    t = 0
  end
  for i = 5 to 5
    t = 0
  end
  r[24] = t + i                     ; 102 + 5
  n = 0
  for i = 0 to n
    t = 0
  end
  r[25] = t + i                     ; 102
end

proc others()
  word i, j
  word t = 0
  for j = 0 to 3
    for i = 0 to 300
      pw[i] = j
    end
    t += wa[299]
  end
  r[26] = t                         ; 3
  for i = 0 to 8                    ; a small array
    tiny[i] = i + 100
  end
  r[27] = sum(@tiny, 8)             ; 828
  g = 0
  for i = 0 to 400
    if wa[i] == 2
      continue
    end
    g += 1
  end
  r[28] = g                         ; 100
  t = 0
  for i = 0 to 300
    if wa[i]
      t += high(wa[i] + 255)
    end
  end
  r[29] = t                         ; 300
end

; the source and the target of a copy overlap partly
proc overlapping()
  word i
  word t = 0
  for i = 0 to 100
    cells[i].all = $44332211
  end
  for i = 0 to 100
    cells[i].s.b = cells[i].w       ; 11 22 33 44 → 11 11 22 44
  end
  r[30] = cells[99].s.b             ; $2211
  for i = 0 to 100
    cells[i].w = cells[i].s.b + cells[i].w      ; $2211 + $1111
  end
  r[31] = cells[0].w                ; $3322
  for i = 0 to 100
    t += cells[i].s.pad
  end
  r[32] = t                         ; 100 * $22
end

proc main()
  fill()
  copies()
  structs()
  counters(600, 3)
  others()
  overlapping()
end
