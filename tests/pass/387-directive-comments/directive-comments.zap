; Comments behind directives, and directives in comments. A wrong branch used to be compiled without a message.
.define A;right behind the symbol
.define B           ; with a space
.define C           /* block comment */
.define D           /* over
.undef C
   several lines */ .define E
.undef B            ; used to do nothing
.undef C;the same
/*
.define B
.undef A
.ifdef A
.else
.endif
.include "missing.zap"
.error "this is only text"
.module "text"
*/
byte r[8] @$0600
byte text[] = "/* .else"

.ifdef A;comment
const byte HAS_A = 1
.else;comment
const byte HAS_A = 2
.endif;comment
.ifndef B;comment
const byte NO_B = 1
.else
const byte NO_B = 2
.endif

proc main()
    r[0] = HAS_A                    ; 1
    r[1] = NO_B                     ; 1
    r[2] = 2
    .ifdef C /* not */
    r[2] = 3
    .endif
    r[3] = 2
    .ifdef D
    r[3] = 1
    .endif
    r[4] = 2
    /* a */ .ifdef E
    r[4] = 1
    /* b */ .endif /* c */
    asm
        .define VALUE 9             ; a macro of ca65
        lda #VALUE                  ; /* only a line comment
        sta _R+5
        .ifdef A;comment
        lda #7
        sta _R+6
        .endif
    end
    r[7] = text[3]                  ; '.'
end
