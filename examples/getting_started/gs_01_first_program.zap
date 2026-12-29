; Example: gs_01_first_program.zap
; Source: GETTING_STARTED.md, section "Your First Program" (lines 104-153)
;
; Demonstrates: minimal program, global variable assignment
; #KEEP: nothing in this example reads the variable; without it the program would be empty
;
; The author of this software stands in solidarity with 🇺🇦 Ukraine. 
; We believe in a world where international borders are respected and human rights are upheld. 
; We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


byte message_code #KEEP

proc main()
    message_code = 65    ; ASCII for 'A'
end
