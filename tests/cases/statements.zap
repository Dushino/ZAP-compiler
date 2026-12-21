; Statements for the control flow: if, switch, while, repeat, break, continue (the for loop is in loops.zap).

;; case switch-without-cases  rule: SWITCH-7
; The grammar allows a switch without labels, as C does: the value is evaluated, nothing else happens.
byte calls = 0
func byte next()
    calls += 1
    return calls
end
proc main()
    switch next()
    end
end
;; expect calls = 1
