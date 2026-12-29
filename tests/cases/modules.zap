; Modules, included files, private names, constructors and the options of the command line.

;; case module-with-a-private-name  rule: MOD-1, MODIF-4
.include "counter.zap"
byte r
proc main()
    tick() tick()
    r = count()
end
;; expect r = 2
;; file counter.zap
.module "counter"
byte n = 0 #noexport
proc tick()
    n += 1
end
func byte count()
    return n
end

;; case module-name-without-quotes  rule: MOD-1
.module counter
proc main()
end
;; error 1:1: Invalid .module directive: module name must be enclosed in double quotes

;; case module-with-main  rule: MOD-2
.include "part.zap"
proc main()
end
;; error part.zap:2:1: Modules may not define 'main' procedure
;; file part.zap
.module "part"
proc main()
end

;; case module-checked-alone  rule: MOD-3, PROG-4
;; flags --module
;; compile
.module "alone"
byte n = 0
proc tick()
    n += 1
end

;; case error-in-a-module-checked-alone  rule: MOD-3
;; flags --module
.module "alone"
proc tick()
    n += 1
end
;; error 4:5: Undefined variable 'N'

;; case include-without-quotes  rule: MOD-4
.include part.zap
proc main()
end
;; error 1:1: Invalid .include directive: file name must be enclosed in double quotes

;; case include-of-a-file-that-does-not-exist  rule: MOD-4
.include "nothing.zap"
proc main()
end
;; error 1:10: Error loading include 'nothing.zap': File not found: nothing.zap (searched in: current dir, and 0 include directories)

;; case constructors-run-before-main  rule: MOD-5, MOD-6
; Initializers first, then the constructors, the deepest include first, then main().
.include "outer.zap"
byte order[4] = {0, 0, 0, 0}
byte at = 0
proc main()
    order[at] = 3
    at += 1
end
;; expect order = {1, 2, 3, 0}, at = 3, seen = 9
;; file outer.zap
.module "outer"
.include "inner.zap"
proc constructor()
    order[at] = 2
    at += 1
end
;; file inner.zap
.module "inner"
byte seen = 0
proc Constructor()
    seen = start + 2
    order[at] = 1
    at += 1
end
byte start = 7

;; case constructor-with-a-parameter  rule: MOD-7
.include "driver.zap"
proc main()
end
;; error driver.zap:3:23: 'CONSTRUCTOR' cannot have parameters: it is called by the start code, not by the program
;; file driver.zap
.module "driver"
byte state
proc Constructor(word start)
    state = low(start)
end

;; case constructor-outside-of-a-module  rule: MOD-7
proc constructor()
end
proc main()
end
;; error 1:1: Constructor procedure is only allowed in module files

;; case search-for-included-files  rule: MOD-4, MOD-8, PROG-4
; lib/a.zap includes b.zap of its own folder; c.zap is found through -I inc.
;; flags -I inc
.include "lib/a.zap"
.include "c.zap"
byte r
proc main()
    r = fa() + fc()
end
;; expect r = 23
;; file lib/a.zap
.include "b.zap"
func byte fa()
    return fb() + 1
end
;; file lib/b.zap
func byte fb()
    return 10
end
;; file inc/c.zap
func byte fc()
    return 12
end

;; case file-loaded-once  rule: MOD-9
.include "a.zap"
.include "b.zap"
byte r
proc main()
    r = shared + fa() + fb()
end
;; expect r = 7
;; file a.zap
.include "common.zap"
func byte fa()
    return shared
end
;; file b.zap
.include "common.zap"
func byte fb()
    return shared + 1
end
;; file common.zap
byte shared = 2

;; case files-that-include-each-other  rule: MOD-10
.include "a.zap"
byte r
proc main()
    r = fa() + fb()
end
;; expect r = 13
;; file a.zap
.module "a"
.include "b.zap"
struct SA
    byte x
end
func byte fa()
    SB t = {2}
    return t.y + va
end
byte va = 1
;; file b.zap
.module "b"
.include "a.zap"
struct SB
    byte y
end
func byte fb()
    return va + 9
end

;; case type-of-a-file-that-includes-this-one  rule: MOD-10
.include "a.zap"
proc main()
end
;; error b.zap:4:5: Unknown type 'SA'
;; file a.zap
.module "a"
.include "b.zap"
struct SA
    byte x
end
;; file b.zap
.module "b"
.include "a.zap"
func byte fb()
    SA s = {5}
    return s.x
end

;; case type-of-a-module-beside-this-one  rule: MOD-11
.include "a.zap"
.include "c.zap"
proc main()
end
;; error a.zap:2:1: Unknown type 'SC'
;; file a.zap
.module "a"
SC g
;; file c.zap
.module "c"
struct SC
    byte z
end

;; case members-and-sizes-of-a-module-beside-this-one  rule: MOD-11
.include "a.zap"
.include "c.zap"
byte r
proc main()
    r = fa()
end
;; expect r = 13
;; file a.zap
.module "a"
func byte fa()
    return Mode.SLOW + sizeof(SC) + cv
end
;; file c.zap
.module "c"
struct SC
    byte z
    word w
end
enum Mode
    SLOW = 7
end
byte cv = 3

;; case two-modules-with-one-name  rule: MOD-1
.include "a.zap"
.include "b.zap"
proc main()
end
;; error b.zap:1:9: Duplicate module name 'same' already declared in a.zap
;; file a.zap
.module "same"
;; file b.zap
.module "same"

;; case private-name-used-elsewhere  rule: MODIF-4
.include "hidden.zap"
proc main()
    open()
    counter = 1
end
;; error 4:5: 'COUNTER' is not exported by hidden.zap (#NOEXPORT)
;; file hidden.zap
.module "hidden"
byte counter #NOEXPORT
proc open()
    counter = 5
end

;; case private-names-in-two-modules  rule: MODIF-4
.include "a.zap"
.include "b.zap"
byte state = 99
byte r1, r2, r3
proc main()
    r1 = fa() r2 = fb() r3 = state
end
;; expect r1 = 10, r2 = 21, r3 = 99
;; file a.zap
.module "a"
byte state = 10 #noexport
func byte fa()
    return state
end
;; file b.zap
.module "b"
enum State #noexport
    BUSY = 21
end
func byte fb()
    return State.BUSY
end

;; case export-changes-nothing  rule: MODIF-5
.include "m.zap"
byte r
proc main()
    r = twice(4) + limit
end
;; expect r = 13
;; file m.zap
.module "m"
const byte limit = 5 #EXPORT
func byte twice(byte x) #export
    return x * 2
end

;; case unused-routines-and-variables-are-removed  rule: MODIF-3, MODIF-2
;; code * =0 ^_UNUSED:
;; code * =1 ^_KEPT:
;; code * =0 ^_IDLE:
;; code * =1 ^_HELD:
byte r, idle
byte held #keep
proc unused()
    r = 1
end
proc kept() #keep
    r = 2
end
proc main()
    r = 3
end
;; expect r = 3

;; case kept-function-keeps-what-it-calls  rule: MODIF-2, MODIF-3
; Nothing calls kept(): it stays, and with it helper() and only_here, which only kept() uses
;; code * =1 ^_KEPT:
;; code * =1 ^_HELPER:
;; code * =1 ^_ONLY_HERE:
byte r
byte only_here
func byte helper()
    return only_here
end
func byte kept() #keep
    return helper()
end
proc main()
    r = 1
end
;; expect r = 1

;; case routines-that-a-function-reaches-through-a-procedure  rule: MODIF-3
; f() calls the procedure p(), which calls g(); nothing else calls p() or g()
byte r, s
func byte g()
    return 5
end
proc p()
    s = g()
end
func byte f()
    p()
    return s + 1
end
proc main()
    r = f()
end
;; expect r = 6, s = 5

;; case function-hidden-by-a-local-is-left-out  rule: MODIF-3
; The local f hides the function f, which nothing calls
;; code * =0 ^_F:
byte s
func byte f()
    return 1
end
proc main()
    byte f = 2
    s = -f
end
;; expect s = 254

;; case kept-routine-called-from-outside  rule: MODIF-6
; The asm block calls add() with another value than the ZAP call; -O1 must not use the value of its ZAP callers.
byte r1, r2
func byte add(byte x) #keep
    return x + 1
end
proc main()
    r1 = add(5)
    asm
        lda #20
        jsr _ADD
        sta _R2
    end
end
;; expect r1 = 6, r2 = 21

;; case unknown-option  rule: PROG-4
;; flags --fast
proc main()
end
;; error <cli>:1:1: Unknown option '--fast'

;; case second-source-file  rule: PROG-4
;; flags other.zap
proc main()
end
;; error <cli>:1:1: Unexpected argument 'second-source-file.zap': the source file is already 'other.zap'
;; file other.zap
proc main()
end

;; case option-without-a-value  rule: PROG-4
;; flags -D -I
proc main()
end
;; error <cli>:1:1: -D requires a symbol name

;; case symbol-with-a-value-on-the-command-line  rule: PROG-4, DIR-4
;; flags -D X=5
proc main()
end
;; error <cli>:1:1: Invalid symbol 'X=5' (letters, digits and _ only; a symbol has no value)

;; case include-folder-that-does-not-exist  rule: PROG-4
;; flags -I nowhere
byte r = 1
proc main()
end
;; warning <cli>:1:1: Include directory 'nowhere' does not exist
;; expect r = 1

;; case segments  rule: PROG-4
;; flags -SEGZ MYZP -SEGB MYBSS -SEGC MYCODE
;; compile
;; code * =1 ^\.segment "MYZP"
;; code * =1 ^\.segment "MYBSS"
;; code * >=1 ^\.segment "MYCODE"
;; code * =0 ^\.segment "ZEROPAGE"
byte a = 1
byte big[10]
proc main()
    a += big[a]
end

;; case pointers-beyond-the-zero-page  rule: PTR-14, PROG-5
; From $F8 there are 8 bytes: the pointers that do not fit are in BSS and are copied into the zero page for every access.
;; flags -ZPSTART 0xF8
;; code * >=1 ^_P5:
byte a[5] = {1, 2, 3, 4, 5}
byte ^p1 = @a, ^p2 = @a[1], ^p3 = @a[2], ^p4 = @a[3], ^p5 = @a[4]
proc main()
    p1^ = p2^ + p3^ + p4^ + p5^
    p5 += 0
end
;; expect a = {14, 2, 3, 4, 5}

;; case start-of-the-zero-page  rule: PROG-5, PROG-3
; From $FE there are 2 bytes: too few for the temporaries and the local variables.
;; flags -ZPSTART 254
proc main()
    word a, b
    a = 1
    b = a * 2
    poke($0600, low(b))
end
;; error 1:1: Zero page overflow: 4 bytes needed but only 2 bytes available (ZP range $FE-$FF)

;; case more-variables-than-the-zero-page-holds  rule: PROG-5
; 164 bytes of scalars: what does not fit into the zero page of the configuration ($82 to $FF) is placed elsewhere.
; The runner gives every case without its own zero page the configuration that it links with (-cfg cfg/my_atari.cfg).
long a0 = 0, a1 = 1, a2 = 2, a3 = 3, a4 = 4, a5 = 5, a6 = 6, a7 = 7, a8 = 8, a9 = 9
long a10 = 10, a11 = 11, a12 = 12, a13 = 13, a14 = 14, a15 = 15, a16 = 16, a17 = 17, a18 = 18, a19 = 19
long a20 = 20, a21 = 21, a22 = 22, a23 = 23, a24 = 24, a25 = 25, a26 = 26, a27 = 27, a28 = 28, a29 = 29
long a30 = 30, a31 = 31, a32 = 32, a33 = 33, a34 = 34, a35 = 35, a36 = 36, a37 = 37, a38 = 38, a39 = 39
long s
proc main()
    s = a0 + a1 + a2 + a3 + a4 + a5 + a6 + a7 + a8 + a9 + a10 + a11 + a12 + a13 + a14 + a15 + a16 + a17 + a18 + a19
    s += a20 + a21 + a22 + a23 + a24 + a25 + a26 + a27 + a28 + a29 + a30 + a31 + a32 + a33 + a34 + a35 + a36 + a37 + a38 + a39
end
;; expect s = 780

;; case zero-page-of-the-linker-configuration  rule: PROG-5, PROG-3
;; flags -cfg small.cfg
proc main()
    word a, b
    a = 1
    b = a * 2
    poke($0600, low(b))
end
;; error 1:1: Zero page overflow: 4 bytes needed but only 2 bytes available (ZP range $FE-$FF)
;; file small.cfg
MEMORY {
    ZP: start = $FE, size = $02, type = rw;
    RAM: start = $2000, size = $8000;
}
SEGMENTS {
    ZEROPAGE: load = ZP, type = zp;
    CODE: load = RAM, type = rw;
}

;; case zero-page-start-above-255  rule: PROG-5
;; flags -ZPSTART 300
proc main()
end
;; error <cli>:1:1: -ZPSTART value must be 0-255, got 300

;; case zero-page-start-that-is-no-number  rule: PROG-5
;; flags -ZPSTART low
proc main()
end
;; error <cli>:1:1: -ZPSTART value 'low' is not a valid integer

;; case configuration-that-does-not-exist  rule: PROG-5
;; flags -cfg nothing.cfg
proc main()
end
;; error <cli>:1:1: Cannot open 'nothing.cfg': No such file or directory

;; case configuration-without-a-zero-page  rule: PROG-5
;; flags -cfg nozp.cfg
proc main()
end
;; error <cli>:1:1: Cannot resolve ZEROPAGE start address from 'nozp.cfg'. Ensure MEMORY and SEGMENTS blocks define a ZEROPAGE segment with a literal start address.
;; file nozp.cfg
MEMORY {
    RAM: start = $2000, size = $8000;
}
SEGMENTS {
    CODE: load = RAM, type = rw;
}

;; case configuration-and-zero-page-start  rule: PROG-5
; -ZPSTART wins.
;; flags -cfg small.cfg -ZPSTART 0x80
byte r = 4
proc main()
    r += 1
end
;; warning <cli>:1:1: Both -cfg and -ZPSTART given; using -ZPSTART=128 (overrides cfg zp_start=254)
;; expect r = 5
;; file small.cfg
MEMORY {
    ZP: start = $FE, size = $02, type = rw;
    RAM: start = $2000, size = $8000;
}
SEGMENTS {
    ZEROPAGE: load = ZP, type = zp;
    CODE: load = RAM, type = rw;
}

;; case include-of-an-absolute-path-that-does-not-exist  rule: MOD-4
.include "/no/such/folder/part.zap"
proc main()
end
;; error 1:10: Error loading include '/no/such/folder/part.zap': File not found: /no/such/folder/part.zap

;; case configuration-with-0x  rule: PROG-5
; 0x is hexadecimal, a plain number decimal.
;; flags -cfg z.cfg -ZPSTART 0x80
;; compile
proc main()
end
;; warning <cli>:1:1: Both -cfg and -ZPSTART given; using -ZPSTART=128 (overrides cfg zp_start=240)
;; file z.cfg
MEMORY {
    ZP: start = 0xF0, size = 16, type = rw;
    RAM: start = $2000, size = $8000;
}
SEGMENTS {
    ZEROPAGE: load = ZP, type = zp;
    CODE: load = RAM, type = rw;
}

;; case configuration-with-a-decimal-start  rule: PROG-5
; A number without a prefix is decimal.
;; flags -cfg z.cfg -ZPSTART 0x80
;; compile
proc main()
end
;; warning <cli>:1:1: Both -cfg and -ZPSTART given; using -ZPSTART=128 (overrides cfg zp_start=200)
;; file z.cfg
MEMORY {
    ZP: start = 200, size = 16, type = rw;
    RAM: start = $2000, size = $8000;
}
SEGMENTS {
    ZEROPAGE: load = ZP, type = zp;
    CODE: load = RAM, type = rw;
}

;; case configuration-with-a-sum  rule: PROG-5
; One + or - is computed.
;; flags -cfg z.cfg -ZPSTART 0x80
;; compile
proc main()
end
;; warning <cli>:1:1: Both -cfg and -ZPSTART given; using -ZPSTART=128 (overrides cfg zp_start=246)
;; file z.cfg
MEMORY {
    ZP: start = $F0 + 6, size = $08, type = rw;
    RAM: start = $2000, size = $8000;
}
SEGMENTS {
    ZEROPAGE: load = ZP, type = zp;
    CODE: load = RAM, type = rw;
}

;; case configuration-with-a-difference  rule: PROG-5
; One + or - is computed.
;; flags -cfg z.cfg -ZPSTART 0x80
;; compile
proc main()
end
;; warning <cli>:1:1: Both -cfg and -ZPSTART given; using -ZPSTART=128 (overrides cfg zp_start=254)
;; file z.cfg
MEMORY {
    ZP: start = $100 - 2, size = $02, type = rw;
    RAM: start = $2000, size = $8000;
}
SEGMENTS {
    ZEROPAGE: load = ZP, type = zp;
    CODE: load = RAM, type = rw;
}

;; case configuration-with-comments  rule: PROG-5
; # begins a comment, not inside of quotes; entries without : and values without = are left out.
;; flags -cfg z.cfg -ZPSTART 0x80
;; compile
proc main()
end
;; warning <cli>:1:1: Both -cfg and -ZPSTART given; using -ZPSTART=128 (overrides cfg zp_start=192)
;; file z.cfg
MEMORY {
    # ZP: start = $10, size = $10;
    ZP: start = $C0, size = $40, type = rw, file = "a#b";   # behind it
    nothing here;
    OTHER: start = $9000, size;
    RAM: start = $2000, size = $8000;
}
SEGMENTS {
    ZEROPAGE: load = ZP, type = zp;
    CODE: load = RAM, type = rw;
}

;; case configuration-with-a-lower-case-segment  rule: PROG-5
; The name of the segment can be written in any case.
;; flags -cfg z.cfg -ZPSTART 0x80
;; compile
proc main()
end
;; warning <cli>:1:1: Both -cfg and -ZPSTART given; using -ZPSTART=128 (overrides cfg zp_start=144)
;; file z.cfg
MEMORY {
    ZP: start = $90, size = $70, type = rw;
    RAM: start = $2000, size = $8000;
}
SEGMENTS {
    zeropage: load = ZP, type = zp;
    CODE: load = RAM, type = rw;
}

;; case configuration-with-a-symbol  rule: PROG-5
; A start with a symbol of ld65 (%S) or with two operators cannot be computed.
;; flags -cfg z.cfg
proc main()
end
;; error <cli>:1:1: Cannot resolve ZEROPAGE start address from 'z.cfg'. Ensure MEMORY and SEGMENTS blocks define a ZEROPAGE segment with a literal start address.
;; file z.cfg
MEMORY {
    ZP: start = %S + 2, size = $10, type = rw;
    RAM: start = $2000 - $10 - $10, size = $8000;
}
SEGMENTS {
    ZEROPAGE: load = ZP, type = zp;
    CODE: load = RAM, type = rw;
}

;; case configuration-with-a-sum-of-three  rule: PROG-5
;; flags -cfg z.cfg
proc main()
end
;; error <cli>:1:1: Cannot resolve ZEROPAGE start address from 'z.cfg'. Ensure MEMORY and SEGMENTS blocks define a ZEROPAGE segment with a literal start address.
;; file z.cfg
MEMORY {
    ZP: start = $80 + 2 + 2, size = $10, type = rw;
}
SEGMENTS {
    ZEROPAGE: load = ZP, type = zp;
}

;; case zero-page-in-a-memory-area-that-does-not-exist  rule: PROG-5
;; flags -cfg z.cfg
proc main()
end
;; error <cli>:1:1: Cannot resolve ZEROPAGE start address from 'z.cfg'. Ensure MEMORY and SEGMENTS blocks define a ZEROPAGE segment with a literal start address.
;; file z.cfg
MEMORY {
    RAM: start = $2000, size = $8000;
}
SEGMENTS {
    ZEROPAGE: load = NOWHERE, type = zp;
}

;; case limits-of-the-zero-page-start  rule: PROG-5
; 0 and 255 are possible: a global scalar that does not fit goes to BSS.
;; flags -ZPSTART 255
byte r = 5
proc main()
    r += 2
end
;; expect r = 7

;; case zero-page-start-0  rule: PROG-5
;; flags -ZPSTART 0
byte r = 5
proc main()
    r += 2
end
;; expect r = 7

;; case zero-page-start-256  rule: PROG-5
;; flags -ZPSTART 256
proc main()
end
;; error <cli>:1:1: -ZPSTART value must be 0-255, got 256

;; case negative-zero-page-start  rule: PROG-5
;; flags -ZPSTART -1
proc main()
end
;; error <cli>:1:1: -ZPSTART value must be 0-255, got -1

;; case zero-page-start-1-and-a-configuration  rule: PROG-5
; Every -ZPSTART above 0 wins over -cfg.
;; flags -cfg z.cfg -ZPSTART 1
;; compile
proc main()
end
;; warning <cli>:1:1: Both -cfg and -ZPSTART given; using -ZPSTART=1 (overrides cfg zp_start=254)
;; file z.cfg
MEMORY {
    ZP: start = $FE, size = $02, type = rw;
}
SEGMENTS {
    ZEROPAGE: load = ZP, type = zp;
}

;; case private-name-of-three-modules  rule: MODIF-4
; Every file sees its own STATE; the program has a public one and STATE__A, so the private one of a becomes STATE__A2.
;; code * =1 ^_STATE:
;; code * =1 ^_STATE__A:
;; code * =1 ^_STATE__A2:
.include "a.zap"
.include "b.zap"
.include "c.zap"
byte state = 1, state__a = 2
byte r1, r2, r3
proc main()
    r1 = fa() r2 = fb() r3 = fc()
end
;; expect state = 1, state__a = 2, r1 = 10, r2 = 20, r3 = 30
;; file a.zap
.module "a"
byte state = 10 #noexport
func byte fa()
    return state
end
;; file b.zap
.module "b"
byte state = 20 #noexport
func byte fb()
    return state
end
;; file c.zap
.module "c"
byte state = 30 #noexport
func byte fc()
    return state
end

;; case private-names-only  rule: MODIF-4
; Without a public name the first file keeps the name.
;; code * =1 ^_COUNT:
;; code * =1 ^_COUNT__B:
.include "a.zap"
.include "b.zap"
byte r1, r2
proc main()
    r1 = fa() r2 = fb()
end
;; expect r1 = 3, r2 = 4
;; file a.zap
.module "a"
byte count = 3 #noexport
func byte fa()
    return count
end
;; file b.zap
.module "b"
byte count = 4 #noexport
func byte fb()
    return count
end

;; case private-name-in-an-asm-block  rule: MODIF-4, BLOCK-6
; _COUNT in the block of the module is its own count, the program has another one.
.include "a.zap"
byte count = 1
byte r
proc main()
    tick()
    r = seen()
end
;; expect count = 1, r = 8
;; file a.zap
.module "a"
byte count = 7 #noexport
proc tick()
    asm
        inc _COUNT
    end
end
func byte seen()
    return count
end

;; case error-in-a-private-routine  rule: MODIF-4
; The error is in b.zap, in the private routine that is renamed because a.zap has one, too.
.include "a.zap"
.include "b.zap"
proc main()
end
;; error b.zap:4:9: Use of uninitialized variable 'X'
;; file a.zap
.module "a"
proc helper() #noexport
end
;; file b.zap
.module "b"
proc helper() #noexport
    byte x, y
    y = x
end

;; case structs-of-one-name-in-two-files  rule: LEX-3
.include "a.zap"
.include "b.zap"
proc main()
end
;; error b.zap:1:1: Struct 'P' already defined
;; file a.zap
struct P
    byte x
end
;; file b.zap
struct P
    byte y
end

;; case struct-and-union-of-one-name  rule: LEX-3
struct P
    byte x
end
union P
    byte y
end
proc main()
end
;; error 4:1: Union 'P' conflicts with existing struct

;; case private-struct-used-elsewhere  rule: MODIF-4, MOD-11
.include "m.zap"
P g
proc main()
end
;; error 2:1: Unknown type 'P'
;; file m.zap
.module "m"
struct P #noexport
    byte x
end

;; case private-enum-used-elsewhere  rule: MODIF-4, MOD-11
.include "m.zap"
Mode g
proc main()
end
;; error 2:1: Unknown type 'MODE'
;; file m.zap
.module "m"
enum Mode #noexport
    ONE
end

;; case function-main-in-a-module  rule: MOD-2, LEX-3
.include "m.zap"
proc main()
end
;; error m.zap:2:1: Modules may not define 'main' procedure
;; file m.zap
.module "m"
func byte main()
    return 1
end

;; case constructors-of-similar-module-names  rule: MOD-5, MOD-1
; a-b and a_b are two modules: both constructors run.
;; code * =1 ^__CONSTRUCTOR__A_B:
.include "x.zap"
.include "y.zap"
byte r = 0
proc main()
end
;; expect r = 3
;; file x.zap
.module "a-b"
proc constructor()
    r += 1
end
;; file y.zap
.module "a_b"
proc constructor()
    r += 2
end

;; case module-directive-with-a-comment-behind-it  rule: MOD-1, LEX-7
.include "m.zap"
byte r
proc main()
    r = f()
end
;; expect r = 5
;; file m.zap
.module "m" /* the comment
goes on */
func byte f()
    return 5
end

;; case module-name-without-quotes-in-an-indented-line  rule: MOD-1
    .module counter
proc main()
end
;; error 1:5: Invalid .module directive: module name must be enclosed in double quotes

;; case text-behind-an-include  rule: MOD-4
.include "m.zap" more
proc main()
end
;; error 1:10: Unexpected text behind .include "m.zap"
;; file m.zap
byte x

;; case local-declared-twice-in-a-private-routine  rule: MODIF-4, CALL-5
.include "a.zap"
.include "b.zap"
proc main()
end
;; error b.zap:3:13: Duplicate local 'X' in procedure
;; file a.zap
.module "a"
proc helper() #noexport
end
;; file b.zap
.module "b"
proc helper() #noexport
    byte x, x
end

;; case configuration-with-a-quote  rule: PROG-5
; # inside of quotes begins no comment: the start behind it counts.
;; flags -cfg z.cfg -ZPSTART 0x80
;; compile
proc main()
end
;; warning <cli>:1:1: Both -cfg and -ZPSTART given; using -ZPSTART=128 (overrides cfg zp_start=192)
;; file z.cfg
MEMORY {
    ZP: file = "x#y", start = $C0, size = $40, type = rw;
    RAM: start = $2000, size = $8000;
}
SEGMENTS {
    ZEROPAGE: load = ZP, type = zp;
}

;; case configuration-without-blanks  rule: PROG-5
; 
;; flags -cfg z.cfg -ZPSTART 0x80
;; compile
proc main()
end
;; warning <cli>:1:1: Both -cfg and -ZPSTART given; using -ZPSTART=128 (overrides cfg zp_start=196)
;; file z.cfg
MEMORY {
    ZP:start=$C4,size=$20;
    RAM: start = $2000, size = $8000;
}
SEGMENTS {
    ZEROPAGE: load = ZP, type = zp;
}

;; case configuration-without-memory  rule: PROG-5
; Without a block MEMORY the zero page is nowhere.
;; flags -cfg z.cfg
proc main()
end
;; error <cli>:1:1: Cannot resolve ZEROPAGE start address from 'z.cfg'. Ensure MEMORY and SEGMENTS blocks define a ZEROPAGE segment with a literal start address.
;; file z.cfg
SEGMENTS {
    ZEROPAGE: load = ZP, type = zp;
}
;; case configuration-with-a-symbol-on-the-left  rule: PROG-5
; 
;; flags -cfg z.cfg
proc main()
end
;; error <cli>:1:1: Cannot resolve ZEROPAGE start address from 'z.cfg'. Ensure MEMORY and SEGMENTS blocks define a ZEROPAGE segment with a literal start address.
;; file z.cfg
MEMORY {
    ZP: start = BASE + 2, size = $10;
}
SEGMENTS {
    ZEROPAGE: load = ZP, type = zp;
}
;; case configuration-with-a-symbol-on-the-right  rule: PROG-5
; 
;; flags -cfg z.cfg
proc main()
end
;; error <cli>:1:1: Cannot resolve ZEROPAGE start address from 'z.cfg'. Ensure MEMORY and SEGMENTS blocks define a ZEROPAGE segment with a literal start address.
;; file z.cfg
MEMORY {
    ZP: start = $90 - BASE, size = $10;
}
SEGMENTS {
    ZEROPAGE: load = ZP, type = zp;
}
;; case two-symbols-on-the-command-line  rule: DIR-3, PROG-4
;; flags -D A -D B
.ifdef A
byte ra = 1
.endif
.ifdef B
byte rb = 2
.endif
proc main()
end
;; expect ra = 1, rb = 2

;; case private-name-of-one-module-only  rule: MODIF-4
; Nobody else has the name: it is not renamed.
;; code * =1 ^_SOLO:
.include "a.zap"
byte r
proc main()
    r = fa()
end
;; expect r = 4
;; file a.zap
.module "a"
byte solo = 4 #noexport
func byte fa()
    return solo
end

;; case private-names-of-similar-module-names  rule: MODIF-4
; a-b and a_b give the same internal name: the second one gets a number.
;; code * =1 ^_STATE__A_B:
;; code * =1 ^_STATE__A_B2:
.include "x.zap"
.include "y.zap"
byte state = 1
byte r1, r2
proc main()
    r1 = fx() r2 = fy()
end
;; expect state = 1, r1 = 10, r2 = 20
;; file x.zap
.module "a-b"
byte state = 10 #noexport
func byte fx()
    return state
end
;; file y.zap
.module "a_b"
byte state = 20 #noexport
func byte fy()
    return state
end

;; case internal-name-that-a-local-has  rule: MODIF-4, LEX-4
; The internal name of the private STATE must not be the name of a local variable of the module.
.include "a.zap"
byte state = 1
byte r
proc main()
    r = fa()
end
;; expect r = 11
;; file a.zap
.module "a"
byte state = 10 #noexport
func byte fa()
    byte state__a = 1
    return state + state__a
end

;; case private-types-and-routines-of-two-modules  rule: MODIF-4
.include "a.zap"
.include "b.zap"
byte r1, r2
proc main()
    r1 = fa() r2 = fb()
end
;; expect r1 = 6, r2 = 70
;; file a.zap
.module "a"
struct P #noexport
    byte x
end
func byte helper(byte v) #noexport
    return v + 1
end
func byte fa()
    P p = {5}
    return helper(p.x)
end
;; file b.zap
.module "b"
struct P #noexport
    word x
    byte y
end
func byte helper(byte v) #noexport
    return v * 10
end
func byte fb()
    P p = {300, 7}
    return helper(p.y)
end

;; case string-in-an-asm-block-of-a-module  rule: MODIF-4, BLOCK-1
; Only labels are renamed, the text "_COUNT" stays.
.include "a.zap"
byte count = 1
byte r
proc main()
    r = fa()
end
;; expect r = 0
;; file a.zap
.module "a"
byte count = 7 #noexport
func byte fa()
    byte k
    asm
        jmp skip
text:   .byte "_COUNT"
        .byte 0
skip:   lda text+6
        sta _FA$K
    end
    return k
end

;; case error-in-a-local-of-a-private-routine  rule: MODIF-4, TYPE-6
.include "a.zap"
.include "b.zap"
proc main()
end
;; error b.zap:3:14: Constant value 300 (0x12C) does not fit in BYTE (0-255)
;; file a.zap
.module "a"
proc helper() #noexport
end
;; file b.zap
.module "b"
proc helper() #noexport
    byte x = 300
end

;; case noexport-outside-of-a-module  rule: MODIF-4
; Only a module has private names: #noexport in another file changes nothing.
.include "plain.zap"
P g = {3}
byte r
proc main()
    r = x + g.v
end
;; expect r = 8
;; file plain.zap
byte x = 5 #noexport
struct P #noexport
    byte v
end

;; case directives-for-messages-between-declarations  rule: DIR-10
;; compile
.include "m.zap"
.warning "in the program"
.info "also"
proc main()
end
;; warning m.zap:2:1: in the module
;; warning 3:1: in the program
;; info 4:1: also
;; file m.zap
.module "m"
.warning "in the module"

;; case variable-with-the-name-of-a-symbol  rule: LEX-3
;; flags -D A
byte a
proc main()
end
;; error 2:6: Variable 'A' conflicts with .define symbol

;; case routine-with-the-name-of-a-symbol  rule: LEX-3
.define TICK
proc tick()
end
proc main()
end
;; error 2:1: Procedure 'TICK' conflicts with .define symbol

;; case struct-and-local-with-the-name-of-a-symbol  rule: LEX-3
.define A
struct A
    byte x
end
byte r
proc main()
    byte a = 4
    A s = {3}
    r = a + s.x
end
;; expect r = 7

;; case configuration-with-a-symbol-left-of-a-minus  rule: PROG-5
;; flags -cfg z.cfg
proc main()
end
;; error <cli>:1:1: Cannot resolve ZEROPAGE start address from 'z.cfg'. Ensure MEMORY and SEGMENTS blocks define a ZEROPAGE segment with a literal start address.
;; file z.cfg
MEMORY {
    ZP: start = BASE - 2, size = $10;
}
SEGMENTS {
    ZEROPAGE: load = ZP, type = zp;
}
;; case configuration-with-a-symbol-right-of-a-plus  rule: PROG-5
;; flags -cfg z.cfg
proc main()
end
;; error <cli>:1:1: Cannot resolve ZEROPAGE start address from 'z.cfg'. Ensure MEMORY and SEGMENTS blocks define a ZEROPAGE segment with a literal start address.
;; file z.cfg
MEMORY {
    ZP: start = $80 + BASE, size = $10;
}
SEGMENTS {
    ZEROPAGE: load = ZP, type = zp;
}
;; case error-in-a-static-of-a-private-routine  rule: MODIF-4, STATIC-4
; The place of the declaration is found under the new name of the routine.
.include "a.zap"
.include "b.zap"
proc main()
end
;; error b.zap:3:17: STATIC variable must have an initializer
;; file a.zap
.module "a"
proc helper() #noexport
end
;; file b.zap
.module "b"
proc helper() #noexport
    static byte s
end

;; case struct-main-in-a-module  rule: MOD-2, LEX-3
.include "m.zap"
proc main()
end
;; error 2:1: Procedure 'MAIN' conflicts with existing struct
;; file m.zap
.module "m"
struct main
    byte x
end

;; case noexport-in-a-plain-file-and-a-name-of-the-program  rule: MODIF-4, LEX-3
; Outside of a module #noexport makes no private name: the two are one name.
.include "plain.zap"
byte x
proc main()
end
;; error 3:6: Variable 'X' already defined
;; file plain.zap
byte x #noexport

;; case private-and-public-declaration-in-a-module  rule: MODIF-4, LEX-3
.include "m.zap"
proc main()
end
;; error m.zap:3:1: Procedure 'STATE' conflicts with existing variable
;; file m.zap
.module "m"
byte state #noexport
proc state()
end

;; case internal-name-that-is-a-symbol  rule: MODIF-4, LEX-3
; STATE__A is a symbol of .define: the private STATE of a becomes STATE__A2.
;; code * =1 ^_STATE__A2:
.define STATE__A
.include "a.zap"
byte state = 1
byte r
proc main()
    r = fa()
end
;; expect state = 1, r = 10
;; file a.zap
.module "a"
byte state = 10 #noexport
func byte fa()
    return state
end

;; case enum-of-an-included-module-as-a-type  rule: MOD-11, ENUM-11
; Like lib/types.zap with ERRNO of lib/errno.zap: the enum is a type of the fields, variables and parameters of the file that includes it.
.include "types.zap"
byte r
proc main()
    r = check(Code.FULL)
end
;; expect r = 5
;; file types.zap
.module "types"
.include "codes.zap"
struct File
    byte fd
    Code error
end
func byte check(Code c)
    File f = {1, c}
    Code d = f.error
    return d + f.fd
end
;; file codes.zap
.module "codes"
enum Code
    OK
    FULL = 4
end

;; case configuration-with-a-word-without-a-colon  rule: PROG-5
; A word without : is left out: it does not replace the area of its name.
;; flags -cfg z.cfg -ZPSTART 0x80
;; compile
proc main()
end
;; warning <cli>:1:1: Both -cfg and -ZPSTART given; using -ZPSTART=128 (overrides cfg zp_start=200)
;; file z.cfg
MEMORY {
    ZP: start = $C8, size = $20;
    ZP
}
SEGMENTS {
    ZEROPAGE: load = ZP, type = zp;
}

;; case configuration-with-an-attribute-without-a-value  rule: PROG-5
; An attribute without = is left out: it does not replace the start.
;; flags -cfg z.cfg -ZPSTART 0x80
;; compile
proc main()
end
;; warning <cli>:1:1: Both -cfg and -ZPSTART given; using -ZPSTART=128 (overrides cfg zp_start=202)
;; file z.cfg
MEMORY {
    ZP: start = $CA, size = $20, start;
}
SEGMENTS {
    ZEROPAGE: load = ZP, type = zp;
}

;; case private-enum-member-used-elsewhere  rule: MODIF-4
.include "hidden.zap"
byte n
proc main()
    n = Hidden.B
end
;; error 4:9: 'HIDDEN' is not exported by hidden.zap (#NOEXPORT)
;; file hidden.zap
.module "hidden"
enum Hidden #NOEXPORT
    A
    B
end

;; case hidden-procedure-called-elsewhere  rule: MODIF-4
.include "hidden.zap"
proc main()
    secret()
end
;; error 3:5: 'SECRET' is not exported by hidden.zap (#NOEXPORT)
;; file hidden.zap
.module "hidden"
proc secret() #NOEXPORT
end

;; case hidden-function-called-elsewhere  rule: MODIF-4
.include "hidden.zap"
byte r
proc main()
    r = twice(2)
end
;; error 4:9: 'TWICE' is not exported by hidden.zap (#NOEXPORT)
;; file hidden.zap
.module "hidden"
func byte twice(byte x) #NOEXPORT
    return x * 2
end

;; case address-of-a-hidden-procedure-elsewhere  rule: MODIF-4, ADDR-1
.include "hidden.zap"
word w
proc main()
    w = @secret
end
;; error 4:9: 'SECRET' is not exported by hidden.zap (#NOEXPORT)
;; file hidden.zap
.module "hidden"
proc secret() #NOEXPORT
end

;; case hidden-routines-used-in-their-module  rule: MODIF-4
.include "hidden.zap"
byte r
proc main()
    r = open(4)
end
;; expect r = 9
;; file hidden.zap
.module "hidden"
byte count #NOEXPORT
proc bump() #NOEXPORT
    count += 1
end
func byte twice(byte x) #NOEXPORT
    return x * 2
end
func byte open(byte x)
    count = 0
    bump()
    return twice(x) + count
end

;; case memcpy-and-memset-of-the-library  rule: MOD-8, MOD-4
; lib/string.zap through -I: memcpy also with overlapping places in both directions, memset (from the older test 379)
;; flags -I lib
.include "string.zap"
byte buf[12] = {0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11}
byte a[12], b[12], c[12]
proc main()
    a = buf
    memcpy(@a + 2, @a, 6)
    b = buf
    memcpy(@b, @b + 2, 6)
    c = buf
    memset(@c + 3, 170, 4)
end
;; expect a = {0, 1, 0, 1, 2, 3, 4, 5, 8, 9, 10, 11}, b = {2, 3, 4, 5, 6, 7, 6, 7, 8, 9, 10, 11}, c = {0, 1, 2, 170, 170, 170, 170, 7, 8, 9, 10, 11}

;; case dead-code-is-not-in-the-program  rule: PROG-1
; nothing stores to 710 to 713 ($2C6 to $2C9): the statements behind return, continue and break and the branch of a false constant are gone
const byte DEBUG = 0
byte n = 0
proc count()
    n += 1
    return
    POKE(710, 15)
end
proc main()
    byte i
    count()
    if DEBUG
        POKE(711, 15)
    end
    for i = 0 to 3
        n += 2
        continue
        POKE(712, 15)
    end
    while 1
        break
        POKE(713, 15)
    end
end
;; expect n = 7
;; code * =0 \$0?2C[6-9]\b|\b71[0-3]\b

;; case routine-that-only-dead-code-calls-is-not-in-the-program  rule: PROG-1
; trace() is called only behind RETURN, in a branch with a false constant and in a WHILE that never runs: it is left out
byte n = 0
proc trace()
    n = 99
end
proc count()
    n += 1
    return
    trace()
end
proc main()
    count()
    if 0
        trace()
    end
    while 0
        trace()
    end
end
;; expect n = 1
;; code * =0 ^_TRACE:

;; case routine-that-only-a-false-named-constant-calls-is-not-in-the-program  rule: PROG-1
; the condition is computed like everywhere: a constant, a member of an enum, an expression with them, a local constant
const byte DEBUG = 0
enum Level
    OFF, ON
end
byte n = 0
proc trace()
    n = 99
end
proc check()
    const byte VERBOSE = DEBUG + 2
    if VERBOSE > 2
        trace()
    elseif VERBOSE == 2
        n += 1
        return
    end
    trace()
end
proc main()
    check()
    if DEBUG
        trace()
    else
        n += 10
    end
    while Level.OFF || DEBUG
        trace()
    end
end
;; expect n = 11
;; code * =0 ^_TRACE:

;; case where-the-variables-are  rule: PROG-2
; cfg/my_atari.cfg puts the program (with its constant data) in front of BSS
struct Pair
    byte x
    byte y
end
const byte TABLE[3] = {1, 2, 3}
byte a = 1
word b = 2
byte arr[4]
Pair pt
byte scalars_in_zero_page = 0
byte array_in_bss = 0
byte struct_in_bss = 0
byte table_in_the_program = 0
proc main()
    arr[0] = a
    pt.x = LOW(b)
    pt.y = TABLE[1]
    scalars_in_zero_page = (@a < 256) + (@b < 256)
    array_in_bss = @arr >= 256
    struct_in_bss = @pt >= 256
    table_in_the_program = @TABLE < @arr
end
;; expect scalars_in_zero_page = 2, array_in_bss = 1, struct_in_bss = 1, table_in_the_program = 1

;; case scalars-in-bss-when-the-zero-page-is-full  rule: PROG-2
; 6 bytes of zero page for 8 words: some of them are in the zero page, the others in BSS
;; flags -ZPSTART 250
word w1 = 1
word w2 = 2
word w3 = 3
word w4 = 4
word w5 = 5
word w6 = 6
word w7 = 7
word w8 = 8
byte zero_page_used = 0
byte bss_used = 0
proc main()
    byte inside
    inside = (@w1 < 256) + (@w2 < 256) + (@w3 < 256) + (@w4 < 256) + (@w5 < 256) + (@w6 < 256) + (@w7 < 256) + (@w8 < 256)
    zero_page_used = inside > 0
    bss_used = inside < 8
end
;; expect zero_page_used = 1, bss_used = 1

;; case only-instructions-of-the-6502  rule: PROG-6
; the same program uses STZ, (zp) and INC A on the 65C02
;; only 6502, 6502-O1
byte arr[8]
byte n = 0
word w = 0
byte ^p
proc main()
    byte i
    p = @arr
    for i = 0 to 8
        arr[i] = 0
    end
    p^ = 7
    n = p^ + 1
    w = 0
    while n < 20
        n += 1
        w += n
    end
end
;; expect arr = {7, 0, 0, 0, 0, 0, 0, 0}, n = 20, w = 174
;; code * =0 ^\s+(STZ|BRA|PHX|PHY|PLX|PLY|TRB|TSB|INA|DEA|STP|WAI)\b
;; code * =0 \((_\w+|\$[0-9A-F]+)\)$
;; code * =0 ^\s+(INC|DEC)(\s+A)?$

;; case optimisation-keeps-the-values  rule: PROG-7
byte a = 5
byte b = 0
word total = 0
byte last = 0
func byte twice(byte v)
    return v + v
end
proc main()
    byte i
    for i = 0 to 10
        b = a
        a = b + 1
        if a == b + 1
            total += twice(i)
        end
        last = i
    end
end
;; expect a = 15, b = 14, total = 90, last = 9

;; case unknown-option-for-the-processor  rule: PROG-4
; from the older test 149: the option for the 6502 is -6502
;; flags --cpu 6502
proc main()
end
;; error <cli>:1:1: Unknown option '--cpu' (use -6502 to compile for the 6502; the default is the 65C02)

;; case private-name-in-a-message  rule: MODIF-4
; from the older test 220: the message shows the name of the source, not the internal one
.include "a.zaplib"
.include "b.zaplib"
proc main()
end
;; error b.zaplib:6:15: Enum 'STATE' has no member 'GONE'
;; file a.zaplib
.module "a"
enum State #noexport
    Gone
end
;; file b.zaplib
.module "b"
enum State #noexport
    Busy
end
proc f()
    x = State.Gone
end
byte x

;; case zero-page-for-the-variable-in-the-loop  rule: PROG-2
; One byte of zero page is left for globals: hot, which the loop uses, gets it; cold is declared first and used once
;; flags -ZPSTART 0xFE
byte cold, hot = 0, r
proc main()
    byte i
    cold = 1
    for i = 0 to 10
        hot += i
    end
    r = hot + cold
end
;; expect cold = 1, r = 46

;; case zero-page-for-the-step-of-a-loop  rule: PROG-2, FOR-6
; s is read in every pass of the loop: it gets the byte of zero page before cold, which is used three times outside of it
;; flags -ZPSTART 0xFE
byte cold, s = 3, r
proc main()
    byte i
    cold = 1
    cold += 1
    r = cold
    for i = 0 to 200 step s
    end
    r = i
end
;; expect cold = 2, r = 201

;; case zero-page-for-the-start-of-an-inner-loop  rule: PROG-2
; first is read in every pass of the outer loop: it gets the byte of zero page before cold, which is used three times
;; flags -ZPSTART 0xFC
byte cold, first = 2, r
proc main()
    byte i
    byte n = 0
    byte c = 0
    cold = 1
    cold += 1
    r = cold
    while n < 3
        for i = first to 5
            c += 1
        end
        n += 1
    end
    r = c
end
;; expect cold = 2, r = 9

;; case zero-page-for-the-condition-of-a-loop  rule: PROG-2
; lim is read in every pass: it gets the byte of zero page before cold
;; flags -ZPSTART 0xFE
byte cold, lim = 4, r
proc main()
    byte n = 0
    cold = 1
    cold += 1
    r = cold
    while n < lim
        n += 1
    end
    r = n
end
;; expect cold = 2, r = 4

;; case zero-page-for-a-pointer-of-an-asm-block  rule: PROG-2, PTR-14
; q is used with (q),Y in the block, which works only in zero page: it gets the place before p, which the loop uses
;; flags -ZPSTART 0xFB
byte data[4] = {1, 2, 3, 4}
byte ^p
byte ^q
byte r, s = 0
proc main()
    byte i
    p = @data
    q = @data
    for i = 0 to 4
        s += p[i]
    end
    asm
        LDY #2
        LDA (_Q),Y
        STA _R
    end
end
;; expect r = 3, s = 10

;; case loop-pointer-gets-what-is-left-of-the-zero-page  rule: PROG-2
; The hidden pointer of the loop only makes it faster: hot keeps its byte of zero page, the loop goes without the pointer
;; flags -ZPSTART 0xFA
byte big[600]
byte hot = 0
proc main()
    word i
    for i = 0 to 600
        big[i] = 1
        hot += 1
    end
end
;; expect hot = 88
;; code * =0 _FOR_PTR

;; case loop-without-room-in-a-routine-whose-address-is-used  rule: PROG-2, ADDR-8
; Its variables share no places, and the hidden pointer that found no room in the zero page gets no memory at all
;; flags -ZPSTART 0xFA
;; code * =0 _FOR_PTR
;; expect first = 1, last = 1, sum = 88
byte big[600]
byte first, last, sum = 0
word vector = @fill
proc fill()
    word i
    for i = 0 to 600
        big[i] = 1
        sum += 1
    end
end
proc main()
    asm
        jsr @call
        jmp @done
    @call:
        jmp (_VECTOR)
    @done:
    end
    first = big[0]
    last = big[599]
end

;; case left-out-statements-at-the-beginning  rule: PROG-1
byte n = 1
proc main()
    if 0
        n = 2
    end
    while 0
        n = 3
    end
    n += 4
end
;; expect n = 5

;; case routine-that-only-dead-code-inside-of-other-statements-calls  rule: PROG-1
; dead code is found in the branches of IF and SWITCH and in the bodies of all loops
byte n = 0
byte r = 0
proc never()
    r = 200
end
proc main()
    byte i
    repeat
        n += 1
        if n == 2
            r += 1
            if 0 never() end
        else
            r += 10
            if 0 never() end
        end
        switch n
            case 1
                r += 100
                break
                never()
        end
    until n == 3
    for i = 0 to 2
        r += 2
        continue
        never()
    end
    while n < 5
        n += 1
        if 0 never() end
    end
    repeat
        n += 1
        if 0 never() end
    until n > 5
end
;; expect n = 6, r = 125
;; code * =0 _NEVER\b

;; case result-of-a-routine-that-can-be-called-from-outside  rule: MODIF-6
; The program uses only the low byte of the results: -O1 leaves out the code for the high byte only where nobody else can call
;; compile
byte r
func word kept(byte n) #keep
    return $1234 + n
end
func word exported(byte n) #export
    return $5678 + n
end
proc main()
    r = low(kept(r)) + low(exported(r))
end
;; code KEPT =1 LDX #\$12
;; code EXPORTED =1 LDX #\$56

;; case variable-that-unknown-code-can-read  rule: MODIF-6
; -O1 may leave out a store in front of another one, but not when the routine of the system between them can read the variable
;; compile
byte kept #keep
byte exported #export
proc system()
    asm
        jsr $E000
    end
end
proc main()
    kept = 1
    exported = 2
    system()
    kept = 3
    exported = 4
end
;; code MAIN =2 STA _KEPT
;; code MAIN =2 STA _EXPORTED

;; case names-of-a-module-checked-alone-that-others-can-use  rule: MOD-3, MODIF-6
; -O1 knows that the programs with this module can use everything except the names with #NOEXPORT
;; flags --module
;; compile
.module "sound"
.include "plain.zap"
byte r
byte seen
byte secret #noexport
func word open(byte n)
    return $1234 + n
end
func word hidden(byte n) #noexport
    return $5678 + n
end
proc system()
    asm
        jsr $E000
    end
end
proc constructor()
    r = low(open(r)) + low(hidden(r)) + low(third(r))
    seen = 1
    secret = 2
    also = 3
    system()
    seen = 4
    secret = 5
    also = 6
end
;; code OPEN =1 LDX #\$12
;; code THIRD =1 LDX #\$33
;; code * =2 STA _SEEN
;; code * =2 STA _ALSO
;; file plain.zap
byte also
func word third(byte n)
    return $3344 + n
end

;; case file-with-two-module-names  rule: MOD-1
.include "a.zap"
proc main()
end
;; error a.zap:2:9: Second .module directive in this file, it is the module 'first' already
;; file a.zap
.module "first"
.module "second"

;; case include-of-the-assembler-in-an-asm-block  rule: BLOCK-2, MOD-4
; .include in a block belongs to ca65: the compiler does not look for the file
;; compile
proc main()
    asm
        .include "table.inc"
    end
end
;; code MAIN =1 \.include "table\.inc"$

;; case other-things-with-the-name-constructor  rule: MOD-5, LEX-3
; only a procedure is the constructor of a module: a function is called like any other, a struct is a type
.include "a.zap"
.include "b.zap"
byte r
proc main()
    r = constructor() + value()
end
;; expect r = 12, n = 0, c = 5
;; file a.zap
.module "a"
byte n = 4
func byte constructor()
    n = 0
    return 7
end
;; file b.zap
.module "b"
struct Constructor #noexport
    byte v
end
Constructor c = {5}
func byte value()
    return c.v
end

;; case private-names-in-the-head-of-a-routine  rule: MODIF-4, LEX-3
; the types of parameters and results and the default values mean the names of their module
.include "a.zap"
.include "b.zap"
byte ra
byte rb
proc main()
    ra = first()
    rb = second()
end
;; expect ra = 34, rb = 108
;; file a.zap
.module "a"
const byte PACE = 4 #noexport
struct Cell #noexport
    byte x
    byte y
end
Cell ca = {10, 20}
func Cell turned(Cell c) #noexport
    return {c.y, c.x}
end
func byte part(Cell ^p, byte n = PACE) #noexport
    return p^.x + p^.y + n
end
func byte first()
    ca = turned(ca)
    return part(@ca)
end
;; file b.zap
.module "b"
const byte PACE = 5 #noexport
struct Cell #noexport
    word w
    byte x
    byte y
end
Cell cb = {1000, 1, 2}
func Cell turned(Cell c) #noexport
    return {c.w, c.y, 100 + c.x}
end
func byte part(Cell ^p, byte n = PACE) #noexport
    return p^.x + p^.y + n
end
func byte second()
    cb = turned(cb)
    return part(@cb)
end

;; case private-name-behind-a-public-one  rule: LEX-3, MODIF-4
; every file sees its own one, whichever comes first
.include "a.zap"
.include "b.zap"
byte r
proc main()
    r = v() + f()
end
;; expect r = 10
;; file a.zap
.module "a"
func byte f()
    return 7
end
;; file b.zap
.module "b"
byte f = 3 #noexport
func byte v()
    return f
end

;; case zero-page-for-a-pointer-before-an-array-of-pointers  rule: PROG-2, PTR-14
; there is room for one of them: a pointer in BSS is copied for every access, the elements of the array are copied anyway
;; flags -ZPSTART 247
byte arr[8] = {1, 2, 3, 4, 5, 6, 7, 8}
byte ^pa[2]
byte ^p
byte r
byte inside
proc main()
    pa[0] = @arr
    pa[1] = @arr[4]
    p = @arr[2]
    r = pa[0]^ + pa[1]^ + p^ + p[1]
    inside = (@p < 256) + 2 * (@pa < 256)
end
;; expect r = 13, inside = 1

;; case zero-page-when-few-temporaries-are-needed  rule: PROG-2
; the compiler keeps room for all its temporaries; when a pointer does not fit then, it counts those that the program needs
;; flags -ZPSTART 200
byte arr[300]
byte ^p1
byte ^p2
byte ^p3
byte r
byte inside
proc main()
    p1 = @arr
    p2 = p1 + 1
    p3 = p2 + 1
    p1^ = 1
    p2^ = 2
    p3^ = 3
    r = p1^ + p2^ + p3^
    inside = (@p1 < 256) + (@p2 < 256) + (@p3 < 256)
end
;; expect r = 6, inside = 3

;; case function-named-constructor-with-a-parameter  rule: MOD-5
byte n
func byte constructor(byte a)
    return a + 1
end
proc main()
    n = constructor(4)
end
;; expect n = 5

;; case dead-code-inside-of-loops-and-switch  rule: PROG-1
; A branch with a false constant is left out wherever it stands, also as the first statement: nothing calls trace()
byte n = 0
proc trace()
    n = 99
end
proc main()
    byte i
    if 0
        trace()
    end
    for i = 0 to 2
        if 0
            trace()
        end
        n += 1
    end
    while n < 4
        if 0
            trace()
        end
        n += 1
    end
    repeat
        if 0
            trace()
        end
        n += 1
    until n > 5
    switch n
        case 6
            if 0
                trace()
            end
            n = 10
            break
        default
            if 0
                trace()
            end
            n = 20
    end
end
;; expect n = 10
;; code * =0 ^_TRACE:

;; case names-of-an-included-file-that-is-no-module  rule: MODIF-4, MODIF-6
; #NOEXPORT makes only the names of a module private: with -O1 the result of the function in the plain file stays complete.
;; flags --module
;; compile
.module "Tools"
.include "part.zap"
func word own(byte n) #noexport
    return $1234 + n
end
byte r
proc constructor()
    r = low(shared(r)) + low(own(r))
    asm
        ldx #0
    end
end
;; file part.zap
func word shared(byte n) #noexport
    return $5678 + n
end
;; code OWN =0 LDX #\$12
;; code SHARED =1 LDX #\$56
;; only O1, 6502-O1
