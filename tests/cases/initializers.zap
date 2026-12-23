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

;; case string-for-a-scalar  rule: ARR-21, CHAR-3
byte b = "x"
proc main()
end
;; error 1:6: String initializer for scalar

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
