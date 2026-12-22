; Structs of 1 to 7 bytes copied from and to elements of small arrays; the neighbours stay unchanged.
struct S1
    byte a[1]
end
struct S2
    byte a[2]
end
struct S3
    byte a[3]
end
struct S4
    byte a[4]
end
struct S5
    byte a[5]
end
struct S6
    byte a[6]
end
struct S7
    byte a[7]
end
S1 p1[6]
S1 v1
S2 p2[6]
S2 v2
S3 p3[6]
S3 v3
S4 p4[6]
S4 v4
S5 p5[6]
S5 v5
S6 p6[6]
S6 v6
S7 p7[6]
S7 v7
S3 big[100]
byte i, j, k
word at
byte res[300] @$9C40

func byte next()
    i += 1
    return i
end

proc main()
    for i = 0 to 6
        for k = 0 to 1
            p1[i].a[k] = i * 16 + k + 1
        end
    end
    i = 4
    j = 1
    v1 = p1[i]
    p1[j] = v1
    p1[j + 1] = p1[i + 1]
    v1 = p1[0]
    p1[i] = v1
    p1[5] = p1[j]
    i = 2
    p1[next()] = p1[j - 1]
    v1 = p1[i - 1]
    for i = 0 to 6
        for k = 0 to 1
            res[at] = p1[i].a[k]
            at += 1
        end
    end
    for k = 0 to 1
        res[at] = v1.a[k]
        at += 1
    end
    for i = 0 to 6
        for k = 0 to 2
            p2[i].a[k] = i * 16 + k + 2
        end
    end
    i = 4
    j = 1
    v2 = p2[i]
    p2[j] = v2
    p2[j + 1] = p2[i + 1]
    v2 = p2[0]
    p2[i] = v2
    p2[5] = p2[j]
    i = 2
    p2[next()] = p2[j - 1]
    v2 = p2[i - 1]
    for i = 0 to 6
        for k = 0 to 2
            res[at] = p2[i].a[k]
            at += 1
        end
    end
    for k = 0 to 2
        res[at] = v2.a[k]
        at += 1
    end
    for i = 0 to 6
        for k = 0 to 3
            p3[i].a[k] = i * 16 + k + 3
        end
    end
    i = 4
    j = 1
    v3 = p3[i]
    p3[j] = v3
    p3[j + 1] = p3[i + 1]
    v3 = p3[0]
    p3[i] = v3
    p3[5] = p3[j]
    i = 2
    p3[next()] = p3[j - 1]
    v3 = p3[i - 1]
    for i = 0 to 6
        for k = 0 to 3
            res[at] = p3[i].a[k]
            at += 1
        end
    end
    for k = 0 to 3
        res[at] = v3.a[k]
        at += 1
    end
    for i = 0 to 6
        for k = 0 to 4
            p4[i].a[k] = i * 16 + k + 4
        end
    end
    i = 4
    j = 1
    v4 = p4[i]
    p4[j] = v4
    p4[j + 1] = p4[i + 1]
    v4 = p4[0]
    p4[i] = v4
    p4[5] = p4[j]
    i = 2
    p4[next()] = p4[j - 1]
    v4 = p4[i - 1]
    for i = 0 to 6
        for k = 0 to 4
            res[at] = p4[i].a[k]
            at += 1
        end
    end
    for k = 0 to 4
        res[at] = v4.a[k]
        at += 1
    end
    for i = 0 to 6
        for k = 0 to 5
            p5[i].a[k] = i * 16 + k + 5
        end
    end
    i = 4
    j = 1
    v5 = p5[i]
    p5[j] = v5
    p5[j + 1] = p5[i + 1]
    v5 = p5[0]
    p5[i] = v5
    p5[5] = p5[j]
    i = 2
    p5[next()] = p5[j - 1]
    v5 = p5[i - 1]
    for i = 0 to 6
        for k = 0 to 5
            res[at] = p5[i].a[k]
            at += 1
        end
    end
    for k = 0 to 5
        res[at] = v5.a[k]
        at += 1
    end
    for i = 0 to 6
        for k = 0 to 6
            p6[i].a[k] = i * 16 + k + 6
        end
    end
    i = 4
    j = 1
    v6 = p6[i]
    p6[j] = v6
    p6[j + 1] = p6[i + 1]
    v6 = p6[0]
    p6[i] = v6
    p6[5] = p6[j]
    i = 2
    p6[next()] = p6[j - 1]
    v6 = p6[i - 1]
    for i = 0 to 6
        for k = 0 to 6
            res[at] = p6[i].a[k]
            at += 1
        end
    end
    for k = 0 to 6
        res[at] = v6.a[k]
        at += 1
    end
    for i = 0 to 6
        for k = 0 to 7
            p7[i].a[k] = i * 16 + k + 7
        end
    end
    i = 4
    j = 1
    v7 = p7[i]
    p7[j] = v7
    p7[j + 1] = p7[i + 1]
    v7 = p7[0]
    p7[i] = v7
    p7[5] = p7[j]
    i = 2
    p7[next()] = p7[j - 1]
    v7 = p7[i - 1]
    for i = 0 to 6
        for k = 0 to 7
            res[at] = p7[i].a[k]
            at += 1
        end
    end
    for k = 0 to 7
        res[at] = v7.a[k]
        at += 1
    end
    i = 1
    big[90] = p3[i]
    p3[i + 2] = big[90]
    for k = 0 to 3
        res[at] = p3[3].a[k]
        at += 1
    end
    ; in a loop: rotate
    v4 = p4[0]
    for i = 0 to 5
        p4[i] = p4[i + 1]
    end
    p4[5] = v4
    for i = 0 to 6
        res[at] = p4[i].a[0]
        res[at + 1] = p4[i].a[3]
        at += 2
    end
end
