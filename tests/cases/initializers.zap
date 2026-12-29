; Initial values of variables and constants.  The runner fills the memory with random bytes before the start, so a byte
; without its initial value is noticed.

;; case string-fills-array  rule: ARR-17
byte short[3] = "a"
byte exact[4] = "abc"
byte medium[12] = "hello"
byte long_rest[40] = "hello"
byte page[262] = "hello"                    ; the rest is exactly 256 bytes
byte pages[700] = "hello"
byte all_zero[300] = ""
byte guard = 99
proc main()
end
;; expect short = {'a', 0, 0}, exact = {"abc", 0}, medium = {"hello", 0, 0, 0, 0, 0, 0, 0}
;; expect guard = 99
;; expect long_rest = {byte "hello", 0, ...}, page = {byte "hello", 0, ...}, pages = {byte "hello", 0, ...}

;; case string-rest-is-zero  rule: ARR-17
byte long_rest[40] = "hello"
byte page[262] = "hello"
byte pages[700] = "hello"
byte all_zero[300] = ""
byte rows[2][150] = "hello"
word sums[5]
byte i
word k
proc main()
    for k = 0 to 5
        sums[k] = 0
    end
    for i = 0 to 40
        sums[0] += long_rest[i]
    end
    for k = 0 to 262
        sums[1] += page[k]
    end
    for k = 0 to 700
        sums[2] += pages[k]
    end
    for k = 0 to 300
        sums[3] += all_zero[k]
        sums[4] += rows[k / 150][k % 150]
    end
end
;; expect sums = {532, 532, 532, 0, 532}

;; case local-string-at-every-call  rule: ARR-17, DECL-9
byte first[6], second[6]
byte calls = 0
proc fill()
    byte text[20] = "ab"
    byte i
    for i = 0 to 6
        if calls == 0
            first[i] = text[i + 1]
        else
            second[i] = text[i + 1]
        end
    end
    for i = 0 to 20
        text[i] = 'z'
    end
    calls += 1
end
proc main()
    fill()
    fill()
end
;; expect first = {'b', 0, 0, 0, 0, 0}, second = {'b', 0, 0, 0, 0, 0}, calls = 2

;; case string-in-struct-field  rule: STRUCT-11
struct Player
    byte name[12]
    word score
end
Player one = {"Ann", 100}
const Player two = {"Bob", 200}
Player now
byte n = 7
byte copy[14]
proc main()
    byte ^p = @two.name[0]
    byte i
    now = {"Cyril", n}
    for i = 0 to 14
        copy[i] = p[i]
    end
end
;; expect one = {byte "Ann", 0, 0, 0, 0, 0, 0, 0, 0, 0, word 100}
;; expect now = {byte "Cyril", 0, 0, 0, 0, 0, 0, 0, word 7}
;; expect copy = {"Bob", 0, 0, 0, 0, 0, 0, 0, 0, 0, 200, 0}

;; case strings-as-rows  rule: ARR-19, ARR-3
byte names[][6] = {"one", "two", "three"}
byte mixed[3][4] = {"ab", {1, 2, 3, 4}, ""}
byte cube[2][2][3] = {{"a", "bc"}, {{1, 2, 3}, "d"}}
proc main()
end
;; expect names = {"one", 0, 0, 0, "two", 0, 0, 0, "three", 0}
;; expect mixed = {"ab", 0, 0, 1, 2, 3, 4, 0, 0, 0, 0}
;; expect cube = {'a', 0, 0, "bc", 0, 1, 2, 3, 'd', 0, 0}

;; case constant-strings-as-rows  rule: ARR-19, STRUCT-11
struct Person
    byte name[4]
    byte age
    byte tags[2][3]
end
const byte names[][6] = {"one", "two", "three"}
const Person staff[2] = {{"Ann", 30, {"x", "yz"}}, {"Bob", 35, {1, 2, 3, 4, 5, 6}}}
byte row[6], first[11], count
proc main()
    byte i
    byte ^p = @staff[0].name[0]
    for i = 0 to 6
        row[i] = names[2][i]
    end
    for i = 0 to 11
        first[i] = p[i]
    end
    count = staff[1].tags[1][2]
end
;; expect row = {"three", 0}, first = {"Ann", 0, 30, 'x', 0, 0, "yz", 0}, count = 6

;; case strings-of-pointers-are-addresses  rule: ARR-20
byte ^names[2] = {"red", "green"}
word places[2] = {"red", "green"}
byte letter, same
proc main()
    letter = (names[1] + 2)^
    same = places[0] == names[0]
end
;; expect letter = 'e', same = 1

;; case table-of-texts-as-a-constant  rule: ARR-20, CONST-1, CONST-5
; The linker knows the address of a text like that of a variable.
struct Item
    byte ^text
    word value
end
const byte ^names[3] = {"red", "green", "red"}
const word places[2] = {"red", 5}
const Item items[2] = {{"one", 1}, {"two", $1234}}     ; 'o' + 't' = 227
byte letter, same, sum = 0
word value
proc main()
    byte i
    letter = names[1][4]
    same = names[0] == names[2] && places[0] == names[0]
    for i = 0 to 2
        sum += items[i].text^
    end
    value = items[1].value
end
;; expect letter = 'n', same = 1, sum = 227, value = $1234

;; case data-of-unused-constants  rule: CONST-1, CONST-5
; What only the initializer of an unused constant mentions is not in the program.
const byte other[4] = {$11, $22, $33, $44}
const word unused[2] = {"text of nobody", @other[1]}
const byte table[6] = {9, 8, 7, 6, 5, 4}
byte i = 2, n
proc main()
    n = table[i]
end
;; expect n = 7
;; code * =0 text of nobody|\$22, \$33

;; case strings-at-run-time  rule: ARR-19, STRUCT-11, STRUCT-15
struct Person
    byte name[8]
    byte age
    byte tags[2][3]
end
byte years = 41
Person made, assigned
byte table[2][5]
func Person clerk(byte age)
    return {"Dan", age, {"", "s"}}
end
proc main()
    byte local[2][5] = {"four", "five"}
    byte i
    made = clerk(years)
    assigned = {"Eva", years + 1, {"tu", "v"}}
    for i = 0 to 5
        table[0][i] = local[0][i]
        table[1][i] = local[1][i]
    end
end
;; expect made = {"Dan", 0, 0, 0, 0, 0, 41, 0, 0, 0, 's', 0, 0}
;; expect assigned = {"Eva", 0, 0, 0, 0, 0, 42, "tu", 0, 'v', 0, 0}
;; expect table = {"four", 0, "five", 0}

;; case union-fields  rule: UNION-1, UNION-3, UNION-4
; Without a name the value belongs to the first field; the bytes behind a shorter field are 0.
union U
    byte b
    word w
    long l
    byte include[3]
end
word at_start = 700
U first = {200}
U named = {.w = $1234}
U own_line = {
    .include = {1, 2, 3},
}
U text = {.include = "xy"}
U several[3] = {{5}, {.l = $11223344}, {.w = at_start + 70}}
proc main()
end
;; expect first = long 200, named = long $1234, own_line = {1, 2, 3, 0}, text = {"xy", 0, 0}
;; expect several = {5, $11223344, 770}

;; case union-constants  rule: UNION-3, UNION-4
union Pair
    word both
    byte part[2]
end
struct Item
    byte kind
    Pair size
    byte last
end
const Pair pairs[2] = {{.part = {7, 8}}, {$0A0B}}
const Item thing = {1, {.part = "a"}, 9}
word sums[2]
byte item_bytes[4]
proc main()
    byte i
    byte ^p = @thing.kind
    sums[0] = pairs[0].both
    sums[1] = pairs[1].both
    for i = 0 to 4
        item_bytes[i] = p[i]
    end
end
;; expect sums = {$0807, $0A0B}, item_bytes = {1, 'a', 0, 9}

;; case union-at-run-time  rule: UNION-2, UNION-3, UNION-4, STRUCT-15
; Assignment, argument, result, local and static variables: always all bytes of the union.
union U
    byte b
    word w
    long l
end
struct Item
    byte kind
    U data
end
byte k = 9
U assigned, named, copied, returned[2], of_local, of_static
Item thing
proc take(U x)
    copied = x
end
func U make(byte n)
    if n == 0
        return {n + 1}
    end
    return {.w = n * 300}
end
proc main()
    U here = {.w = k * 100}
    static U still = {.b = 77}
    assigned = {.l = $FFFFFFFF}
    assigned = {k}
    named = {.w = k}
    take({.l = $01020304 + k})
    returned[0] = make(0)
    returned[1] = make(5)
    of_local = here
    of_static = still
    thing = {k, {.b = k}}
end
;; expect assigned = long 9, named = long 9, copied = long $0102030D, returned = {1, 1500}
;; expect of_local = long 900, of_static = long 77, thing = {byte 9, long 9}

;; case union-two-values  rule: UNION-3
; The fields share their memory: only one of them can have a value.
union U
    byte b
    word w
end
U v = {1, 2}
proc main()
end
;; error 6:3: Union 'U' takes one value, for its first field or for a named one { .FIELD = value }

;; case union-two-named-values  rule: UNION-3
; The same with names.
union U
    byte b
    word w
end
U v = {.b = 1, .w = 2}
proc main()
end
;; error 6:16: Only one field of a union can have a value

;; case union-unknown-field  rule: UNION-3
; The named field does not exist.
union U
    byte b
    word w
end
proc main()
    U v
    v = {.x = 1}
end
;; error 8:9: Union 'U' has no field 'X'

;; case struct-named-value  rule: UNION-5
; A struct needs a value for every field in their order.
struct Point
    byte x
    byte y
end
Point p = {.x = 1}
proc main()
end
;; error 6:11: Only a value for a union can name its field

;; case string-row-too-long  rule: ARR-18
; The terminating 0 needs its place, too.
const byte names[2][5] = {"one", "three"}
proc main()
end
;; error 2:34: String length 5 + 1 = 6 exceeds array size 5

;; case string-and-values-mixed  rule: ARR-14
; A row is a string or a list.
byte names[2][3] = {"on", 1, 2, 3}
proc main()
end
;; error 2:27: Array initializer mixes lists and values

;; case unused-constant-with-variable  rule: CONST-1, CONST-8
; The values are checked also when nothing uses the constant.
byte v
const byte table[2] = {1, v}
proc main()
end
;; error 3:27: Initializer of constant data must be a constant expression

;; case unused-local-constant-with-variable  rule: CONST-1, CONST-8
; The same for a local constant that nothing uses.
word w
proc main()
    const byte table[2] = {w, 1}
end
;; error 4:28: Initializer of constant data must be a constant expression

;; case lists-of-computed-values  rule: ARR-5
; Values that are known at run time only.
byte x = 5
word y = 1000
func byte twice(byte n)
    return n * 2
end
byte bytes[4] = {x, x + 1, 2, twice(x)}
word words[3] = {y, y + x, 3}
long longs[2] = {y, x + 100000}
byte ^pointers[2] = {@bytes[1], @x}
byte guard = 99
byte behind
proc main()
    byte local[3] = {x, 7, x * 2}
    behind = local[0] + local[1] * 10 + local[2]
    guard = pointers[0]^
end
;; expect bytes = {5, 6, 2, 10}, words = {1000, 1005, 3}, longs = {1000, 100005}, guard = 6, behind = 85

;; case string-as-one-element  rule: ARR-21
byte a[2] = {"A", 1}
proc main()
end
;; error 1:14: A string cannot be one element of a BYTE array (one character is 'A')

;; case list-for-a-scalar-field  rule: STRUCT-6
struct P
    byte x
    byte y
end
P pt = {{1}, 2}
proc main()
end
;; error 5:9: Initializer of a scalar must be an expression

;; case number-for-an-array-field  rule: STRUCT-11
struct S
    byte a[2]
end
S st = {5}
proc main()
end
;; error 4:9: Initializer of an array must be a list

;; case list-for-a-scalar  rule: ARR-6
byte b = {1}
proc main()
end
;; error 1:6: List initializer for scalar

;; case text-as-the-initial-value-of-a-pointer  rule: ARR-20
; As in C: the address of the text, also as a part of an expression and in a word.
byte ^p = "hello"
word w = "abc" + 1
byte r1, r2, r3, r4, calls = 0
proc show(byte ^text = "xyz")
    r4 = text[2]
end
proc main()
    byte ^q = "second"
    static byte ^s = "kept"
    byte copy[4] = ("two")
    byte ^second = w
    r1 = p[4]
    r2 = second^
    r3 = q[3] + s[1] - copy[2]
    show()
end
;; expect r1 = 'o', r2 = 'b', r3 = 'e', r4 = 'z'

;; case text-as-a-scalar-constant  rule: CONST-8, ARR-20
; The address is known only to the linker; a table of texts can be a constant.
const byte ^NAME = "hello"
proc main()
end
;; error 2:20: Constant expression required

;; case part-of-a-text-for-an-array  rule: ARR-6
byte a[4] = "abc" + 1
proc main()
end
;; error 1:6: Invalid array initializer

;; case string-for-a-scalar  rule: ARR-21, CHAR-3
byte b = "x"
proc main()
end
;; error 1:10: A string is an address, it does not fit into a BYTE (one character is 'A')

;; case empty-list  rule: ARR-3
byte a[] = {}
proc main()
end
;; error 1:12: Array initializer must have at least one element

;; case number-for-a-union-field  rule: UNION-3, STRUCT-6
; A union in a list has its own list, like a nested struct.
union U
    byte b
    word w
end
struct S
    U u
    byte c
end
S st = {5, 1}
proc main()
end
;; error 10:9: Initializer of union 'U' must be a list

;; case union-field-with-two-values  rule: UNION-3
; The message points to the inner list.
union U
    byte b
    word w
end
struct S
    U u
    byte c
end
S st = {{1, 2}, 3}
proc main()
end
;; error 10:9: Union 'U' takes one value, for its first field or for a named one { .FIELD = value }

;; case named-value-for-an-array-of-unions  rule: UNION-5
; A name belongs to the list of one union, not to the list of an array.
union U
    byte b
    word w
end
U a[2] = {.b = 1}
proc main()
end
;; error 6:10: Only a value for a union can name its field

;; case named-value-for-a-pointer-to-a-union  rule: UNION-5
union U
    byte b
    word w
end
U ^p[1] = {{.b = 1}}
proc main()
end
;; error 5:12: Only a value for a union can name its field

;; case named-value-for-a-byte-field  rule: UNION-5
struct S
    byte x
    byte y
end
S st = {{.x = 1}, 2}
proc main()
end
;; error 5:9: Only a value for a union can name its field

;; case list-for-a-pointer-to-a-struct  rule: STRUCT-6
; A pointer is a scalar, also one to a struct.
struct P
    byte x
    byte y
end
P ^ptr = {1, 2}
proc main()
end
;; error 6:4: List initializer for scalar

;; case struct-lists-with-computed-values-in-every-field  rule: STRUCT-6, STRUCT-15
; a local struct with a list of computed values for a byte, word, long, pointer, array, nested struct and array of structs,
; then a list assigned to it (from the older test 311)
struct P
    byte x
    word y
end
struct ST
    byte b
    word w
    long l
    byte ^p
    byte q[3]
    P in
    P arr[2]
end
byte b1 = 200
byte b2 = 100
word first_y, last_y, rw
long first_l, rl
byte first_q, rb, rp, rx
byte rq[3]
word rin
func byte f(byte x)
    return x + 1
end
proc show(word i, ST ^s)
    rw = s^.w + i - 16
end
proc main()
    ST s = {b1 + b2, b1 + b2, b1 + b2, @b1, {b1, ~b2, f(b1)}, {1, b1 * b2}, {{f(1), 2}, {3, -b1}}}
    first_l = s.l
    first_q = s.q[2]
    first_y = s.arr[1].y
    s = {b1 - b2, b2 - b1, b2 - b1, @b2, {1, f(2), 3}, {f(1), f(2)}, {{b2 + b1, 2}, {3, b1 << 2}}}
    show(16, @s)
    rb = s.b
    rl = s.l
    rp = s.p == @b2
    rq[0] = s.q[0]
    rq[1] = s.q[1]
    rq[2] = s.q[2]
    rin = s.in.x + s.in.y
    rx = s.arr[0].x
    last_y = s.arr[1].y
end
;; expect first_l = 300, first_q = 201, first_y = 65336, rb = 100, rw = 65436, rl = 4294967196, rp = 1, rq = {1, 3, 3}, rin = 5, rx = 44, last_y = 800

;; case negative-values-in-lists  rule: EXPR-7, ARR-13
; negative numbers have ones in all higher bits, also in lists of long arrays and constant byte arrays, and as a long result
; (from the older tests 278, 279, 287, 325)
const byte K = 3
long l2[1][2] = {{-1, $10203}}
long lb[4] = {-1, -2, K * 2, -K}
const byte neg[3] = {-1, K, 3 + 4}
const byte CA[2] = {-1, -128}
long rl
byte rn[5]
func long fl()
    return -5
end
proc main()
    rl = fl()
    rn[0] = neg[0]
    rn[1] = neg[1]
    rn[2] = neg[2]
    rn[3] = CA[0]
    rn[4] = CA[1]
end
;; expect l2 = {long -1, $10203}, lb = {long -1, -2, 6, -3}, rl = -5, rn = {255, 3, 7, 255, 128}

;; case unused-local-whose-initializer-calls-a-function  rule: DECL-9
; the initializer runs although its variable is never read: g() is called at every call of h(), as in C
byte calls = 0
func byte g()
    calls += 1
    return 1
end
proc h()
    byte m = g()
    byte l[2] = {g(), 0}
end
proc main()
    h()
    h()
end
;; expect calls = 4
;; warning 8:10: The value of 'M' is never used (declare it with #KEEP when it has to be computed all the same)

;; case local-long-array-with-computed-values  rule: DECL-9, EXPR-7
; more than 8 bytes of values that are not constant are computed, not copied from data (from the older test 278)
long r[3]
proc main()
    byte i = 2
    long lx[3] = {i, -i, i * 300}
    r[0] = lx[0]
    r[1] = lx[1]
    r[2] = lx[2]
end
;; expect r = {2, -2, 600}

;; case call-in-a-nested-list-of-a-local-initializer  rule: DECL-10, ARR-5
; seven() is called only in the inner list: it stays in the program, and its locals keep away from those of main
func byte seven()
    byte t1 = 101, t2 = 102
    return t1 + t2 - 196
end
byte r1, r2
proc main()
    byte a = 1
    byte m[2][2] = {{seven(), 2}, {3, 4}}
    r1 = m[0][0] + m[1][1]
    r2 = a
end
;; expect r1 = 11, r2 = 1

;; case addresses-with-an-offset-in-constant-data  rule: CONST-8
;; expect r0 = 1
;; expect r1 = 1
;; expect r2 = 1
struct S byte b  byte ^p  end
byte a[300]
const S one = {7, @a[290]}
const byte ^q[2] = {@a[290], @a[3]}
S v[3] = {{1, @a[290]}, {2, @a[280]}, {3, @a[270]}}
byte r0, r1, r2
proc main()
    r0 = one.p == @a + 290
    r1 = q[0] == @a + 290 && q[1] == @a + 3
    r2 = v[1].p == @a + 280 && v[2].p == @a + 270 && v[0].p == @a + 290
end

;; case constant-data-that-depends-on-the-width-of-its-place  rule: CONST-13, CONST-12
; -5 is $FB, $FFFB or $FFFFFFFB; ~5 is $FA; ~$FF is 0 in 8 bits, ~$FFFF in 16, ~$FFFFFFFF in 32
struct Mixed
    byte b
    word w
    long l
end
const byte cb[3] = {-5 >> 1, ~5 >> 1, ~$FF}
const word cw[3] = {-5 >> 1, ~$FFFF, ~$FF}
const long cl[3] = {-5 >> 1, ~$FFFFFFFF, ~$FFFF}
const Mixed cs = {~$FF, -5 >> 1, ~$FFFFFFFF}
byte b0, b1, b2, sb
word w0, w1, w2, sw
long l0, l1, l2, sl, g = ~$FFFFFFFF
byte i
proc main()
    i = 1
    b0 = cb[i - 1] b1 = cb[i] b2 = cb[i + 1]
    w0 = cw[i - 1] w1 = cw[i] w2 = cw[i + 1]
    l0 = cl[i - 1] l1 = cl[i] l2 = cl[i + 1]
    sb = cs.b sw = cs.w sl = cs.l
end
;; expect b0 = 125, b1 = 125, b2 = 0, sb = 0
;; expect w0 = 32765, w1 = 0, w2 = 65280, sw = 32765
;; expect l0 = 2147483645, l1 = 0, l2 = 4294901760, sl = 0, g = 0

;; case arguments-that-depend-on-the-width-of-the-parameter  rule: CONST-13, CONST-12, CALL-6
; a list of a local variable and arguments have the width of their places, too
long l, m
word w
byte b
func long more(long x, byte y)
    return x + y
end
func word twice(word x, byte y)
    return x * 2 + y
end
func byte part(byte x)
    return x
end
proc main()
    byte t[2] = {-5 >> 1, ~$FF}
    l = more(~$FFFFFFFF, 1)
    m = more(-5 >> 1, 2)
    w = twice(-5 >> 14, ~$FF)
    b = part(~5 >> 1) + t[0] - t[1]
end
;; expect l = 1, m = 2147483647, w = 6, b = 250

;; case values-without-a-comma  rule: ARR-4
byte a[2] = {1 2}
proc main()
end
;; error 1:16: Expected '}', got number

;; case list-of-512-bytes-copied-from-rom  rule: ARR-5, ARR-4
; two whole pages: nothing behind the array is written
proc main()
    long table[128] = {
        0, 1000003, 2000006, 3000009, 4000012, 5000015, 6000018, 7000021,
        8000024, 9000027, 10000030, 11000033, 12000036, 13000039, 14000042, 15000045,
        16000048, 17000051, 18000054, 19000057, 20000060, 21000063, 22000066, 23000069,
        24000072, 25000075, 26000078, 27000081, 28000084, 29000087, 30000090, 31000093,
        32000096, 33000099, 34000102, 35000105, 36000108, 37000111, 38000114, 39000117,
        40000120, 41000123, 42000126, 43000129, 44000132, 45000135, 46000138, 47000141,
        48000144, 49000147, 50000150, 51000153, 52000156, 53000159, 54000162, 55000165,
        56000168, 57000171, 58000174, 59000177, 60000180, 61000183, 62000186, 63000189,
        64000192, 65000195, 66000198, 67000201, 68000204, 69000207, 70000210, 71000213,
        72000216, 73000219, 74000222, 75000225, 76000228, 77000231, 78000234, 79000237,
        80000240, 81000243, 82000246, 83000249, 84000252, 85000255, 86000258, 87000261,
        88000264, 89000267, 90000270, 91000273, 92000276, 93000279, 94000282, 95000285,
        96000288, 97000291, 98000294, 99000297, 100000300, 101000303, 102000306, 103000309,
        104000312, 105000315, 106000318, 107000321, 108000324, 109000327, 110000330, 111000333,
        112000336, 113000339, 114000342, 115000345, 116000348, 117000351, 118000354, 119000357,
        120000360, 121000363, 122000366, 123000369, 124000372, 125000375, 126000378, 127000381}
    byte behind[4] = {1, 2, 3, 4}
    byte k
    sum = 0
    for k = 0 to 128
        sum += table[k]
        table[k] = 0
    end
    fill(@table)
    last = table[127]
    b = behind[0] + behind[3]
end
long sum, last
byte b, neighbours[8] = {1, 2, 3, 4, 5, 6, 7, 8}
proc fill(long ^p)
    (p + 127)^ = 5
end
;; expect sum = 3833057088, last = long 5, b = 5, neighbours = {1, 2, 3, 4, 5, 6, 7, 8}

;; case known-addresses-and-distances-in-constant-data  rule: ADDR-6, ADDR-5, PTR-4
; Places behind a constant pointer and the distance of two elements are numbers, also in a long and as an argument
struct Pos
    byte x
    word y
end
byte data[4] = {10, 20, 30, 40}
const Pos ^SCREEN = $0610
const word places[3] = {@SCREEN^.y, @SCREEN[1], @data[3] - @data[1]}
const byte parts[3] = {low(@SCREEN^.y), high(@SCREEN^.y), @data[3] - @data[1]}
const long wide[2] = {@SCREEN^.y, @data}
word passed, w2, w3
byte r, s, t, u
long l
word high_part
proc take(word a)
    passed = a
end
proc main()
    byte i = 1
    take(@SCREEN^.y)
    w2 = places[i]
    w3 = places[i + 1]
    r = parts[i - 1]
    s = parts[i]
    t = parts[i + 1]
    l = wide[i - 1]
    high_part = highw(wide[i])
    u = loww(wide[i]) == @data
end
;; expect passed = $0611
;; expect w2 = $0613
;; expect w3 = 2
;; expect r = $11
;; expect s = 6
;; expect t = 2
;; expect l = $0611
;; expect high_part = 0
;; expect u = 1

;; case distance-of-two-variables-in-a-byte-of-constant-data  rule: ADDR-6
; Only the linker knows it
byte data[4]
byte other[4]
const byte b[2] = {@data - @other, 1}
byte r
proc main()
    byte i = 1
    r = b[i]
end
;; error 4:26: An address does not fit into a BYTE, use LOW() or HIGH()

;; case distance-of-two-variables-in-constant-data  rule: ADDR-6
; The linker writes it into the program; a byte of it is taken with low()
byte first[4]
byte second[4]
const word far[2] = {@second[1] - @first, 5}
const byte near[2] = {low(@second[1] - @first), 6}
byte there, same
proc main()
    byte i = 0
    there = @first + far[i] == @second[1]
    same = near[i] == low(@second[1] - @first)
end
;; expect there = 1
;; expect same = 1

;; case long-distance-in-a-byte-of-constant-data  rule: ADDR-6, TYPE-6
word wide[400]
const byte b[3] = {@wide[255] - @wide[0], @wide[300] - @wide[0], 1}
byte r
proc main()
    byte i = 1
    r = b[i]
end
;; error 2:54: Constant value 300 (0x12C) does not fit in BYTE (0-255)

;; case distances-in-bytes-of-a-list-of-a-variable  rule: ADDR-6, TYPE-7
; Computed when the program runs, as the right side of an assignment: the byte takes the low byte
struct Pair
    byte a
    byte b
end
byte first[4]
byte second[4]
word wide[400]
byte list[2] = {@second - @first, 7}
byte large[2] = {@wide[300] - @wide[0], 8}
Pair p, q
byte direct
byte in_list, in_own, in_struct, in_argument
proc take(Pair x)
    q = x
end
proc main()
    byte own[2] = {@second - @first, 9}
    word far = @second - @first
    direct = low(far)
    p = {@second - @first, 10}
    take({@second - @first, 11})
    in_list = list[0] == direct
    in_own = own[0] == direct && own[1] == 9
    in_struct = p.a == direct
    in_argument = q.a == direct
end
;; expect in_list = 1
;; expect in_own = 1
;; expect in_struct = 1
;; expect in_argument = 1
;; expect large = {44, 8}

;; case constant-array-with-a-constant-that-a-local-hides  rule: CONST-1, DECL-13
; The names in an initializer belong to the place of its declaration
const byte K = 1
const byte t[3] = {K, K + 1, 9}
byte r, s, u
proc main()
    const byte K = 7
    const byte own[2] = {K, K + 1}
    byte i = 1
    r = t[i]
    s = own[i]
    u = K
end
;; expect r = 2
;; expect s = 8
;; expect u = 7

;; case text-constant-with-several-dimensions  rule: ARR-19, ARR-17, CONST-5
; The characters fill the rows one after the other, behind them follow zeros; the data begin behind the last ones without a gap
const byte grid[2][4] = "abcdefg"
const byte odd[5] = "xy"
const byte after[3] = {1, 2, 3}
byte a, b, z, o, zero, first
proc main()
    byte i = 1
    a = grid[0][i]
    b = grid[i][2]
    z = grid[i][3]
    o = odd[i]
    zero = odd[i + 3]
    first = after[i - 1]
end
;; expect a = 'b'
;; expect b = 'g'
;; expect z = 0
;; expect o = 'y'
;; expect zero = 0
;; expect first = 1

;; case nine-constants-in-a-row  rule: ARR-4, ARR-5
; Up to 8 bytes are stored one by one, more are copied
byte r8[8], r9[9]
proc main()
    byte t8[8] = {1, 2, 3, 4, 5, 6, 7, 8}
    byte t9[9] = {11, 12, 13, 14, 15, 16, 17, 18, 19}
    byte i
    for i = 0 to 8
        r8[i] = t8[i]
    end
    for i = 0 to 9
        r9[i] = t9[i]
    end
end
;; expect r8 = {1, 2, 3, 4, 5, 6, 7, 8}
;; expect r9 = {11, 12, 13, 14, 15, 16, 17, 18, 19}

;; case volatile-array-gets-its-initial-values-upwards  rule: VOL-4
; Without `volatile` the loop counts down
byte sum
proc plain()
    byte t[9] = {1, 2, 3, 4, 5, 6, 7, 8, 9}
    sum += t[sum & 7]
end
proc registers()
    volatile byte t[9] = {1, 2, 3, 4, 5, 6, 7, 8, 9}
    sum += t[sum & 7]
end
proc main()
    sum = 1
    plain()
    registers()
end
;; expect sum = 7
;; code plain =1 \bDEX$
;; code registers =1 \bINX$

;; case names-of-array-fields-in-global-initializers  rule: ARR-16, DECL-8
; The name of an array field is its address, also with an offset, in a list and as an argument: constant data, no code.
struct Box
    byte n
    byte data[3]
end
struct Dual
    byte ^p
    word w
end
Box s = {1, "ab"}
Box t = {2, {4, 5, 6}}
Box many[3]
byte ^p1 = s.data + 1
byte ^ps[3] = {s.data, t.data + 2, many[1].data}
Dual two = {t.data, 7}
Dual twos[2] = {{s.data, 1}, {many[2].data, 2}}
byte k = 1
byte ^p2 = t.data + k
byte ^p3 = many[k].data
byte v = peek(s.data)
byte r[10]
proc main()
    many[1].data[0] = 11
    many[2].data[0] = 12
    r[0] = p1^
    r[1] = ps[0]^
    r[2] = ps[1]^
    r[3] = ps[2]^
    r[4] = two.p^
    r[5] = twos[0].p^
    r[6] = twos[1].p^
    r[7] = p2^
    r[8] = p3^
    r[9] = v
end
;; expect r = {98, 97, 6, 11, 4, 97, 12, 5, 11, 97}
;; code * =1 \.word \$FFFF&\(_S\+1\), \$FFFF&\(_T\+3\), \$FFFF&\(_MANY\+5\)
;; code * =1 \.word \$FFFF&\(_S\+1\), \$0001, \$FFFF&\(_MANY\+9\), \$0002

;; case call-beside-a-variable-in-the-initial-value-of-a-global-variable  rule: DECL-8, EXPR-23
;; expect less = 290, more = 310, product = 2990, long_less = 99990, smaller = 1
byte a = 5
byte t[2] = {1, 2}
word w = 300
long l = 100000
word less = w - twice(a)
word more = twice(a) + w
word product = (w - 1) * twice(a)
long long_less = l - twice(a)
byte smaller = t[0] < twice(a)

func word twice(byte n)
    return n * 2
end

proc main()
end
