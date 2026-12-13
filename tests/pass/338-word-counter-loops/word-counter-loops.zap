; Loops with a WORD counter: arr[i] goes through a hidden pointer that moves with the counter.
; The pointer must follow every change of the counter, also in the body, and loops inside
; or in called routines must not disturb it.
struct Item
  byte c
  word x
  byte z[3]
end

word r[40] @$9C40
byte a[700]
byte b[700]
word wa[300]
long la[100]
Item pts[90]
byte m[4][130]
byte small[20]
byte ^scr = @a
byte ^far = @b
word g

func word count(byte ^p, word n)
  word i
  word s = 0
  for i = 0 to n
    s += p[i]
  end
  return s
end

proc clear_all()
  word k
  for k = 0 to 700
    a[k] = 0
    b[k] = 0
  end
end

; its own hidden pointer
proc inner_loop()
  word k
  for k = 0 to 270
    b[k] += 1
  end
end

proc step_g()
  g += 2
end

proc step_var(word ^p)
  p^ += 4
end

proc fill()
  word i
  clear_all()
  for i = 0 to 700          ; end is not a multiple of 256
    a[i] = 1
  end
  r[0] = count(@a, 700)                         ; 700
  for i = 0 to 512          ; end is a multiple of 256
    a[i] = 2
  end
  r[1] = count(@a, 700)                         ; 1212
  r[2] = i                                      ; 512
  for i = 250 to 260        ; crosses a page
    a[i + 3] = low(i)
    b[i - 1] = a[i + 3]
  end
  r[3] = a[253] + b[258] + a[262]               ; 250 + 3 + 3
  for i = 600 to 100 step -1
    a[i] = 0
  end
  r[4] = count(@a, 700) + i                     ; 100*2 + 2 + 99 + 100
  for i = 0 to 700 step 7
    a[i] = 9
  end
  r[5] = a[0] + a[693] + a[694] + i             ; 9 + 9 + 1 + 700
end

; the counter changes in the body
proc changed_counter()
  word i
  word t = 0
  byte d = 5
  clear_all()
  for i = 0 to 600
    a[i] = 1
    i += 1
  end
  r[6] = count(@a, 700)                         ; 300
  r[7] = a[100] + a[101] * 2 + a[598] * 4       ; 5
  for i = 0 to 600
    if a[i]
      t += 1
      i += 3
    end
  end
  r[8] = t                                      ; 150
  i = 0
  while i < 600
    b[i] = 3
    i += d
  end
  r[9] = count(@b, 700)                         ; 360
  i = 3
  while i < 600
    b[i] = 1
    i = i * 2 + 300
  end
  r[10] = b[3] * 10 + b[306] + count(@b, 700)   ; 10 + 1 + 362
  for i = 0 to 40
    step_var(@i)
    b[i] = 100
  end
  r[11] = b[4] + b[9] + b[39] + b[34]           ; 4 * 100
  for g = 0 to 300
    step_g()
    a[g] = 7
  end
  r[12] = a[2] + a[5] + a[299] + a[256]         ; 7 + 7 + 7 + (1)
end

; called routines and nested loops
proc nested()
  word i, j
  word t = 0
  clear_all()
  for i = 0 to 600 step 100
    a[i] = 1
  end
  for i = 0 to 600
    if a[i]
      t += 1
      inner_loop()
    end
  end
  r[13] = t * 100 + b[269] + b[270]             ; 606
  t = 0
  for i = 0 to 600
    if a[i]
      for j = 299 to 400
        t += a[j] + a[i]
      end
    end
  end
  r[14] = t                                     ; 6 * (1 + 101)
end

proc elements()
  word i
  byte k
  for i = 0 to 300
    wa[i] = i
  end
  r[15] = wa[0] + wa[128] + wa[299]             ; 427
  for i = 1 to 300
    wa[i] += wa[i - 1]
  end
  r[16] = wa[299]                               ; 44850
  for i = 0 to 100
    la[i] = i
    la[i] += 70000
  end
  r[17] = la[99] - 70000                        ; 99
  for i = 0 to 90
    pts[i].c = low(i)
    pts[i].x = i * 3
    pts[i].z[2] = 5
  end
  r[18] = pts[89].c + pts[89].x + pts[89].z[2] + pts[0].z[2]     ; 89 + 267 + 10
  for k = 0 to 90           ; the same with a BYTE counter
    pts[k].x = k
  end
  r[19] = pts[89].x + pts[88].c                 ; 177
  k = 2
  for i = 0 to 130
    m[k][i] = 1
    m[3][i] = low(i)
  end
  r[20] = count(@m[2][0], 130) + m[3][129]      ; 259
  for i = 0 to 20           ; a small array: the high byte of i is 0
    small[i] = low(i)
  end
  r[21] = count(@small, 20) + i                 ; 190 + 20
end

; pointers, PEEK and POKE
proc pointers()
  word i
  clear_all()
  for i = 0 to 300
    poke(scr + i, 1)
    far[i + 2] = peek(scr + i)
  end
  r[22] = count(@a, 700) + count(@b, 700)       ; 600
  for i = 0 to 20
    far[i] = 4
    if i == 9
      far += 100            ; the base of the address changes
    end
  end
  r[23] = b[9] + b[10] + b[110] + b[119]        ; 4 + 1 + 4 + 4
end

; loops that must not run, the end in a variable
proc bounds(word n, byte e, word from)
  word i
  byte passes = 0
  clear_all()
  for i = 0 to n
    passes += 1
  end
  r[24] = passes                                ; 0
  for i = from to 10
    passes += 1
  end
  r[25] = passes                                ; 0
  for i = 0 to e
    a[i] = 1
  end
  r[26] = count(@a, 700) + i                    ; 400
  for i = from to 0 step -1
    a[i] = 2
  end
  r[27] = count(@a, 700)                        ; 1 + 600
  n = 257
  for i = 0 to n
    if i == 256
      continue
    end
    if a[i] == 0
      break
    end
    passes += 1
  end
  r[28] = passes + i                            ; 256 + 257 (passes wraps)
end

proc main()
  fill()
  changed_counter()
  nested()
  elements()
  pointers()
  bounds(0, 200, 300)
end
