; target op= value evaluates the target once, like C: calls, PEEK, volatile variables, and variables
; that the right side changes.  target = target op value is written out by the user: two evaluations.
struct Node
    byte n
    word w
    byte ^p
    long l
end
byte a[10]
word wa[300]
byte grid[4][5]
Node nodes[3]
Node big[40]
byte ^ptrs[3]
word r[48] @$9C40
byte calls, i, j
byte order[8]
word gi
byte ^gp
Node ^np
long li
byte seed @$9CF0

func byte f(byte x)
    order[calls] = x
    calls += 1
    return x
end

func word fw(word x)
    calls += 1
    return x
end

; changes everything that a target can depend on
func byte move(byte x)
    i += 1
    j = 0
    gi += 7
    gp += 1
    np += 1
    li += 1
    ptrs[1] = @wa[0]
    nodes[0].p = @wa[0]
    return x
end

proc set()
    byte k
    for k = 0 to 10
        a[k] = k * 10
    end
    i = 2
    j = 1
    gi = 270
    gp = @a[4]
    np = @nodes[1]
    li = 5
    calls = 0
    ptrs[1] = @a[6]
    nodes[0].p = @a[7]
    nodes[1].n = 11
    nodes[2].n = 22
    nodes[1].w = 1000
    nodes[2].w = 2000
    nodes[1].l = 100000
    wa[270] = 500
    wa[277] = 600
    wa[0] = 0
end

; a local index: the function cannot change it
proc locals()
    byte k = 3
    static byte s = 1
    a[k] += move(1)
    a[s] += move(2)
    r[40] = a[3]
    r[41] = a[1]
end

; the address of a local variable is used: the function changes it
func byte inc(byte ^x)
    x^ += 1
    return x^
end

proc taken()
    byte k = 1
    a[k] += inc(@k)
    r[42] = a[1]
    r[43] = a[2]
    r[44] = k
end

proc main()
    byte k
    set()
    a[f(3)] += 1
    r[0] = a[3]
    r[1] = calls
    a[f(3)] = a[f(3)] + 1
    r[2] = a[3]
    r[3] = calls
    ; nested and several calls, from the left to the right
    calls = 0
    grid[f(1)][f(2) + 1] = 7
    grid[f(1)][f(2) + 1] *= f(3)
    r[4] = grid[1][3]
    r[5] = calls
    r[6] = order[2] * 100 + order[3] * 10 + order[4]
    calls = 0
    a[f(f(2))] -= 5
    r[7] = a[2]
    r[8] = calls
    ; the index is computed in 16 bits: 250 + 40
    wa[290] = 9
    wa[f(250) + 40] += 1000
    r[9] = wa[290]
    ; the right side of && is called only when it is needed
    set()
    a[f(0) && f(1)] += 3
    r[10] = a[0]
    r[11] = calls
    a[!f(0)] += 3
    r[12] = a[1]
    ; pointers in arrays and fields
    set()
    (gp + f(1))^ += 1
    gp[f(2)] += 2
    (np + f(1))^.w += 6
    ptrs[f(1)]^ += 4
    nodes[f(0)].p[f(1)] += 5
    nodes[f(1)].l -= f(1)
    r[13] = a[5]
    r[14] = a[6]
    r[15] = a[3]
    r[16] = a[8]
    r[17] = nodes[1].w
    r[18] = loww(nodes[1].l)
    r[19] = calls
    ; the right side changes the index or the pointer
    set()
    a[i] += move(1)
    r[20] = a[2]
    r[21] = a[3]
    set()
    wa[gi] += move(2)
    r[22] = wa[270]
    r[23] = wa[277]
    set()
    gp^ += move(3)
    r[24] = a[4]
    r[25] = a[5]
    set()
    np^.w += move(4)
    r[26] = nodes[1].w
    r[27] = nodes[2].w
    set()
    grid[j][i] = 50
    grid[j][i + 1] = 60
    grid[j][i] -= move(5)
    r[28] = grid[1][2]
    r[29] = grid[1][3]
    set()
    ptrs[1]^ += move(6)
    r[30] = a[6]
    nodes[0].p = @a[7]
    nodes[0].p^ += move(7)
    r[31] = a[7]
    set()
    a[loww(li)] += move(8)
    r[32] = a[5]
    r[33] = a[6]
    set()
    nodes[j].l += move(9)
    r[34] = loww(nodes[1].l)
    r[35] = nodes[0].n
    ; every index form in a loop
    set()
    for k = 0 to 5
        a[f(k)] += k
    end
    r[36] = a[4]
    r[37] = calls
    i = 0
    while i < 5
        a[i] += move(1)
    end
    r[38] = a[0]
    r[39] = a[4]
    set()
    locals()
    set()
    taken()
    ; PEEK and memory at a fixed address
    set()
    seed = 2
    a[peek($9CF0)] += 1
    a[seed] += 1
    r[45] = a[2]
    big[f(30)].w = 7
    big[f(30)].w <<= f(2)
    r[46] = big[30].w
    r[47] = calls
end
