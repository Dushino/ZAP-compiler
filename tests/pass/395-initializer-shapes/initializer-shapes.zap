; Every correct form of an initializer, for global, constant, local and static variables.
struct Item
    byte code[3]
    byte count
end
struct Point
    byte x
    byte y
end
struct Line
    Point ends[2]
    byte colour
end
byte next
byte out[256] @$0700

; Copies n bytes behind the others.
proc keep(byte^ from, byte n)
    byte i
    for i = 0 to n
        out[next] = from[i]
        next += 1
    end
end
byte g_a[2][2] = {{1,2},{3,4}}
byte g_b[2][2] = {5,6,7,8}
byte g_d[][3] = {{1,2,3},{4,5,6}}
word g_e[][2] = {9,8,7,6}
byte g_f[2][2][2] = {{1,2,3,4},{{5,6},{7,8}}}
byte g_h[2][3] = "abcd"
Item g_k[2] = {{{1,2,3},4},{{5,6,7},8}}
Point g_m[][2] = {{{1,2},{3,4}},{{5,6},{7,8}}}
Line g_n = {{{1,2},{3,4}},5}
const byte c_a[2][2] = {{1,2},{3,4}}
const byte c_b[2][2] = {5,6,7,8}
const byte c_d[][3] = {{1,2,3},{4,5,6}}
const word c_e[][2] = {9,8,7,6}
const byte c_f[2][2][2] = {{1,2,3,4},{{5,6},{7,8}}}
const byte c_h[2][3] = "abcd"
const Item c_k[2] = {{{1,2,3},4},{{5,6,7},8}}
const Point c_m[][2] = {{{1,2},{3,4}},{{5,6},{7,8}}}
const Line c_n = {{{1,2},{3,4}},5}

proc main()
    byte l_a[2][2] = {{1,2},{3,4}}
    byte l_b[2][2] = {5,6,7,8}
    byte l_d[][3] = {{1,2,3},{4,5,6}}
    word l_e[][2] = {9,8,7,6}
    byte l_f[2][2][2] = {{1,2,3,4},{{5,6},{7,8}}}
    byte l_h[2][3] = "abcd"
    Item l_k[2] = {{{1,2,3},4},{{5,6,7},8}}
    Point l_m[][2] = {{{1,2},{3,4}},{{5,6},{7,8}}}
    Line l_n = {{{1,2},{3,4}},5}
    static byte s_a[2][2] = {{1,2},{3,4}}
    static byte s_b[2][2] = {5,6,7,8}
    static byte s_d[][3] = {{1,2,3},{4,5,6}}
    static word s_e[][2] = {9,8,7,6}
    static byte s_f[2][2][2] = {{1,2,3,4},{{5,6},{7,8}}}
    static byte s_h[2][3] = "abcd"
    static Item s_k[2] = {{{1,2,3},4},{{5,6,7},8}}
    static Point s_m[][2] = {{{1,2},{3,4}},{{5,6},{7,8}}}
    static Line s_n = {{{1,2},{3,4}},5}
    next = 0
    keep(@g_a, 4)
    keep(@g_b, 4)
    keep(@g_d, 6)
    keep(@g_e, 8)
    keep(@g_f, 8)
    keep(@g_h, 6)
    keep(@g_k, 8)
    keep(@g_m, 8)
    keep(@g_n, 5)
    keep(@c_a, 4)
    keep(@c_b, 4)
    keep(@c_d, 6)
    keep(@c_e, 8)
    keep(@c_f, 8)
    keep(@c_h, 6)
    keep(@c_k, 8)
    keep(@c_m, 8)
    keep(@c_n, 5)
    keep(@l_a, 4)
    keep(@l_b, 4)
    keep(@l_d, 6)
    keep(@l_e, 8)
    keep(@l_f, 8)
    keep(@l_h, 6)
    keep(@l_k, 8)
    keep(@l_m, 8)
    keep(@l_n, 5)
    keep(@s_a, 4)
    keep(@s_b, 4)
    keep(@s_d, 6)
    keep(@s_e, 8)
    keep(@s_f, 8)
    keep(@s_h, 6)
    keep(@s_k, 8)
    keep(@s_m, 8)
    keep(@s_n, 5)
end
