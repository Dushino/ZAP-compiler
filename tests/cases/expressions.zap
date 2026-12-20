; Expressions: what is defined about the order of evaluation.

;; case right-side-only-when-needed  rule: EVAL-LOGICAL
byte calls = 0, yes = 1, no = 0
byte after_and, after_or, both
func byte count(byte result)
    calls += 1
    return result
end
proc main()
    if no && count(1)
        after_and = 99
    end
    after_and = calls
    if yes || count(1)
        after_or = calls
    end
    both = (yes && count(0)) || count(5)
end
;; expect after_and = 0, after_or = 0, both = 1, calls = 2

;; case left-side-first  rule: EVAL-LOGICAL
; The left side makes the right one possible.
byte index = 200, checked = 0
byte table[4] = {1, 2, 3, 4}
func byte in_range()
    checked += 1
    return index < 4
end
func byte element()
    checked += 100
    return table[index & 3]
end
proc main()
    byte found = 0
    if in_range() && element() == 1
        found = 1
    end
    index = found
    if in_range() && element() == 1
        found = 2
    end
    index = found
end
;; expect checked = 102, index = 2

;; case arguments-before-the-call  rule: EVAL-ARGUMENTS
; The inner call has finished before the outer one gets its parameters.
word total = 0
func word add(word a, byte b)
    total += 1
    return a + b
end
proc main()
    word result = add(add(1000, 20), 3) + add(5, 1)
    total += result
end
;; expect total = 1032
