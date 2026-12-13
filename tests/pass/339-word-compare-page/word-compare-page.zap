; WORD compared with a multiple of 256: w <= 256 must look at the low byte, too.
word r[16] @$9C40
word g

func byte le(word w)
  byte q
  q = w <= 256
  return q
end

proc main()
  word w = 300
  word n = 0
  if w <= 256               ; false
    n = 1
  end
  r[0] = n                  ; 0
  r[1] = le(256) + le(255) * 2 + le(257) * 4 + le(511) * 8 + le(512) * 16 + le(0) * 32    ; 35
  n = 0
  while w > 256
    w -= 3
    n += 1
  end
  r[2] = w                  ; 255
  r[3] = n                  ; 15
  w = 300
  n = 0
  repeat
    w -= 3
    n += 1
  until w <= 256
  r[4] = w                  ; 255
  r[5] = n                  ; 15
  g = $80FF
  n = 0
  if g <= $8000
    n = 1
  end
  if !(g > $8000)
    n += 2
  end
  if $8000 >= g
    n += 4
  end
  r[6] = n                  ; 0
  g = 646                   ; the end of a loop counting down
  for w = g to 256 step -3
    n += 1
  end
  r[7] = w                  ; 256
  r[8] = n                  ; 130
end
