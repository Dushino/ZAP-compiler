; WHILE has its test at the end and is entered there: the number of evaluations of the condition,
; continue, break and loops without a pass must be as with the test at the beginning.
word r[20] @$9C40
word calls
byte a[40]
word g

func byte less(word x, word y)
  calls += 1
  return x < y
end

proc none(word from)
  word i = 0
  byte k = 200
  while i < from            ; not executed (0), the first test is not known
    i += 1
    g += 1000
  end
  while k < 100             ; not executed, known at compile time
    k += 1
    g += 1000
  end
  while 0
    g += 1000
  end
  r[0] = g + i + k          ; 200
end

proc evaluations()
  word i = 0
  while less(i, 5)
    i += 1
  end
  r[1] = calls * 100 + i    ; 605
  calls = 0
  i = 0
  while i < 10 && less(i, 4)
    i += 1
  end
  r[2] = calls * 100 + i    ; 504
  calls = 0
  i = 10
  while i < 10 && less(i, 4)
    i += 1
  end
  r[3] = calls * 100 + i    ; 10
  calls = 0
  i = 0
  while i == 2 || less(i, 6)
    i += 1
  end
  r[4] = calls * 100 + i    ; 606
end

proc jumps()
  byte i = 0
  byte j
  word s = 0
  while i < 10
    i += 1
    if i == 3 || i == 7
      continue              ; goes to the test
    end
    if i == 9
      break
    end
    s += i
  end
  r[5] = s * 100 + i        ; (1+2+4+5+6+8) * 100 + 9
  i = 0
  s = 0
  while i < 5
    j = i
    while j != 0
      j -= 1
      if j == 2
        break
      end
      s += 1
    end
    switch i
      case 2
        s += 100
        break
      case 3
        i += 1
        continue
      default
        s += 10
    end
    i += 1
  end
  r[6] = s                  ; see the model
  while 1
    i += 1
    if i > 20
      break
    end
  end
  r[7] = i                  ; 21
  i = 0
end

proc empty_body()
  byte ^p = @a
  a[7] = 0
  p = @a
  while p^ == 5 && p != @a[30]
    p += 1
  end
  r[8] = p - @a             ; 7
end

proc long_body(byte n)
  word s = 0
  byte i = 0
  while i < n
    s = s * 3 + i
    s = s * 5 + i
    s = s * 7 + i
    s = s * 3 + i
    s = s * 5 + i
    s = s * 7 + i
    s = s * 3 + i
    s = s * 5 + i
    s = s * 7 + i
    i += 1
  end
  r[9] = s
end

proc conditions()
  word w = 3
  long l = 70000
  byte b = 250
  byte n = 0
  while w
    w -= 1
    n += 1
  end
  while !(w == 4)
    w += 1
    n += 1
  end
  while l > 65536
    l -= 1000
    n += 1
  end
  while b                   ; passes 255 → 0
    b += 1
    n += 1
  end
  r[10] = n                 ; 3 + 4 + 5 + 6
  r[11] = loww(l)           ; 65000
end

proc main()
  byte i
  for i = 0 to 40
    a[i] = 5
  end
  g = 0
  none(0)
  evaluations()
  jumps()
  empty_body()
  long_body(9)
  conditions()
end
