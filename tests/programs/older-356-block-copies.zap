; Structs of 1 to 255 bytes are copied between variables, elements, p^ and function results, arrays are copied and get
; their initial values: every byte must arrive and the bytes around must not change.
struct S1_T
    byte d[1]
end
struct S2_T
    byte d[2]
end
struct S3_T
    byte d[3]
end
struct S4_T
    byte d[4]
end
struct S5
    byte d[5]
end
struct S8
    byte d[8]
end
struct S127
    byte d[127]
end
struct S128
    byte d[128]
end
struct S129
    byte d[129]
end
struct S200
    byte d[200]
end
struct S255
    byte d[255]
end
word errors @$BB00
word checks @$BB02
byte at @$BB04
byte idx = 2
S1_T a1
byte g1a
S1_T b1
byte g1b
S1_T e1[4]
S1_T ^p1
S2_T a2
byte g2a
S2_T b2
byte g2b
S2_T e2[4]
S2_T ^p2
S3_T a3
byte g3a
S3_T b3
byte g3b
S3_T e3[4]
S3_T ^p3
S4_T a4
byte g4a
S4_T b4
byte g4b
S4_T e4[4]
S4_T ^p4
S5 a5
byte g5a
S5 b5
byte g5b
S5 e5[4]
S5 ^p5
S8 a8
byte g8a
S8 b8
byte g8b
S8 e8[4]
S8 ^p8
S127 a127
byte g127a
S127 b127
byte g127b
S127 e127[4]
S127 ^p127
S128 a128
byte g128a
S128 b128
byte g128b
S128 e128[4]
S128 ^p128
S129 a129
byte g129a
S129 b129
byte g129b
S129 e129[4]
S129 ^p129
S200 a200
byte g200a
S200 b200
byte g200b
S200 e200[4]
S200 ^p200
S255 a255
byte g255a
S255 b255
byte g255b
S255 e255[4]
S255 ^p255
byte x3[3]
byte h3a
byte y3[3]
byte h3b
byte x128[128]
byte h128a
byte y128[128]
byte h128b
byte x129[129]
byte h129a
byte y129[129]
byte h129b
byte x255[255]
byte h255a
byte y255[255]
byte h255b
byte x256[256]
byte h256a
byte y256[256]
byte h256b
byte x257[257]
byte h257a
byte y257[257]
byte h257b
byte x300[300]
byte h300a
byte y300[300]
byte h300b
byte t3[] = {3, 10, 17}
byte t4[] = {4, 11, 18, 25}
byte t5[] = {5, 12, 19, 26, 33}
byte t8[] = {8, 15, 22, 29, 36, 43, 50, 57}
byte t128[] = {128, 135, 142, 149, 156, 163, 170, 177, 184, 191, 198, 205, 212, 219, 226, 233, 240, 247, 254, 5, 12, 19, 26, 33, 40, 47, 54, 61, 68, 75, 82, 89, 96, 103, 110, 117, 124, 131, 138, 145, 152, 159, 166, 173, 180, 187, 194, 201, 208, 215, 222, 229, 236, 243, 250, 1, 8, 15, 22, 29, 36, 43, 50, 57, 64, 71, 78, 85, 92, 99, 106, 113, 120, 127, 134, 141, 148, 155, 162, 169, 176, 183, 190, 197, 204, 211, 218, 225, 232, 239, 246, 253, 4, 11, 18, 25, 32, 39, 46, 53, 60, 67, 74, 81, 88, 95, 102, 109, 116, 123, 130, 137, 144, 151, 158, 165, 172, 179, 186, 193, 200, 207, 214, 221, 228, 235, 242, 249}
byte t129[] = {129, 136, 143, 150, 157, 164, 171, 178, 185, 192, 199, 206, 213, 220, 227, 234, 241, 248, 255, 6, 13, 20, 27, 34, 41, 48, 55, 62, 69, 76, 83, 90, 97, 104, 111, 118, 125, 132, 139, 146, 153, 160, 167, 174, 181, 188, 195, 202, 209, 216, 223, 230, 237, 244, 251, 2, 9, 16, 23, 30, 37, 44, 51, 58, 65, 72, 79, 86, 93, 100, 107, 114, 121, 128, 135, 142, 149, 156, 163, 170, 177, 184, 191, 198, 205, 212, 219, 226, 233, 240, 247, 254, 5, 12, 19, 26, 33, 40, 47, 54, 61, 68, 75, 82, 89, 96, 103, 110, 117, 124, 131, 138, 145, 152, 159, 166, 173, 180, 187, 194, 201, 208, 215, 222, 229, 236, 243, 250, 1}
byte t255[] = {255, 6, 13, 20, 27, 34, 41, 48, 55, 62, 69, 76, 83, 90, 97, 104, 111, 118, 125, 132, 139, 146, 153, 160, 167, 174, 181, 188, 195, 202, 209, 216, 223, 230, 237, 244, 251, 2, 9, 16, 23, 30, 37, 44, 51, 58, 65, 72, 79, 86, 93, 100, 107, 114, 121, 128, 135, 142, 149, 156, 163, 170, 177, 184, 191, 198, 205, 212, 219, 226, 233, 240, 247, 254, 5, 12, 19, 26, 33, 40, 47, 54, 61, 68, 75, 82, 89, 96, 103, 110, 117, 124, 131, 138, 145, 152, 159, 166, 173, 180, 187, 194, 201, 208, 215, 222, 229, 236, 243, 250, 1, 8, 15, 22, 29, 36, 43, 50, 57, 64, 71, 78, 85, 92, 99, 106, 113, 120, 127, 134, 141, 148, 155, 162, 169, 176, 183, 190, 197, 204, 211, 218, 225, 232, 239, 246, 253, 4, 11, 18, 25, 32, 39, 46, 53, 60, 67, 74, 81, 88, 95, 102, 109, 116, 123, 130, 137, 144, 151, 158, 165, 172, 179, 186, 193, 200, 207, 214, 221, 228, 235, 242, 249, 0, 7, 14, 21, 28, 35, 42, 49, 56, 63, 70, 77, 84, 91, 98, 105, 112, 119, 126, 133, 140, 147, 154, 161, 168, 175, 182, 189, 196, 203, 210, 217, 224, 231, 238, 245, 252, 3, 10, 17, 24, 31, 38, 45, 52, 59, 66, 73, 80, 87, 94, 101, 108, 115, 122, 129, 136, 143, 150, 157, 164, 171, 178, 185, 192, 199, 206, 213, 220, 227, 234, 241}
byte t256[] = {0, 7, 14, 21, 28, 35, 42, 49, 56, 63, 70, 77, 84, 91, 98, 105, 112, 119, 126, 133, 140, 147, 154, 161, 168, 175, 182, 189, 196, 203, 210, 217, 224, 231, 238, 245, 252, 3, 10, 17, 24, 31, 38, 45, 52, 59, 66, 73, 80, 87, 94, 101, 108, 115, 122, 129, 136, 143, 150, 157, 164, 171, 178, 185, 192, 199, 206, 213, 220, 227, 234, 241, 248, 255, 6, 13, 20, 27, 34, 41, 48, 55, 62, 69, 76, 83, 90, 97, 104, 111, 118, 125, 132, 139, 146, 153, 160, 167, 174, 181, 188, 195, 202, 209, 216, 223, 230, 237, 244, 251, 2, 9, 16, 23, 30, 37, 44, 51, 58, 65, 72, 79, 86, 93, 100, 107, 114, 121, 128, 135, 142, 149, 156, 163, 170, 177, 184, 191, 198, 205, 212, 219, 226, 233, 240, 247, 254, 5, 12, 19, 26, 33, 40, 47, 54, 61, 68, 75, 82, 89, 96, 103, 110, 117, 124, 131, 138, 145, 152, 159, 166, 173, 180, 187, 194, 201, 208, 215, 222, 229, 236, 243, 250, 1, 8, 15, 22, 29, 36, 43, 50, 57, 64, 71, 78, 85, 92, 99, 106, 113, 120, 127, 134, 141, 148, 155, 162, 169, 176, 183, 190, 197, 204, 211, 218, 225, 232, 239, 246, 253, 4, 11, 18, 25, 32, 39, 46, 53, 60, 67, 74, 81, 88, 95, 102, 109, 116, 123, 130, 137, 144, 151, 158, 165, 172, 179, 186, 193, 200, 207, 214, 221, 228, 235, 242, 249}
byte t260[] = {4, 11, 18, 25, 32, 39, 46, 53, 60, 67, 74, 81, 88, 95, 102, 109, 116, 123, 130, 137, 144, 151, 158, 165, 172, 179, 186, 193, 200, 207, 214, 221, 228, 235, 242, 249, 0, 7, 14, 21, 28, 35, 42, 49, 56, 63, 70, 77, 84, 91, 98, 105, 112, 119, 126, 133, 140, 147, 154, 161, 168, 175, 182, 189, 196, 203, 210, 217, 224, 231, 238, 245, 252, 3, 10, 17, 24, 31, 38, 45, 52, 59, 66, 73, 80, 87, 94, 101, 108, 115, 122, 129, 136, 143, 150, 157, 164, 171, 178, 185, 192, 199, 206, 213, 220, 227, 234, 241, 248, 255, 6, 13, 20, 27, 34, 41, 48, 55, 62, 69, 76, 83, 90, 97, 104, 111, 118, 125, 132, 139, 146, 153, 160, 167, 174, 181, 188, 195, 202, 209, 216, 223, 230, 237, 244, 251, 2, 9, 16, 23, 30, 37, 44, 51, 58, 65, 72, 79, 86, 93, 100, 107, 114, 121, 128, 135, 142, 149, 156, 163, 170, 177, 184, 191, 198, 205, 212, 219, 226, 233, 240, 247, 254, 5, 12, 19, 26, 33, 40, 47, 54, 61, 68, 75, 82, 89, 96, 103, 110, 117, 124, 131, 138, 145, 152, 159, 166, 173, 180, 187, 194, 201, 208, 215, 222, 229, 236, 243, 250, 1, 8, 15, 22, 29, 36, 43, 50, 57, 64, 71, 78, 85, 92, 99, 106, 113, 120, 127, 134, 141, 148, 155, 162, 169, 176, 183, 190, 197, 204, 211, 218, 225, 232, 239, 246, 253, 4, 11, 18, 25}
word tw[] = {5, 776, 1547, 2318, 3089, 3860, 4631, 5402, 6173, 6944, 7715, 8486, 9257, 10028, 10799, 11570, 12341, 13112, 13883, 14654, 15425, 16196, 16967, 17738, 18509, 19280, 20051, 20822, 21593, 22364, 23135, 23906, 24677, 25448, 26219, 26990, 27761, 28532, 29303, 30074, 30845, 31616, 32387, 33158, 33929, 34700, 35471, 36242, 37013, 37784, 38555, 39326, 40097, 40868, 41639, 42410, 43181, 43952, 44723, 45494, 46265, 47036, 47807, 48578, 49349, 50120, 50891, 51662, 52433, 53204}
byte s0[] = "A"
byte s1[] = "AB"
byte s2[] = "ABC"
byte s3[] = "ABCD"
byte s4[] = "Hello, world"

; n bytes at p have to be 3 * k + seed
proc verify(byte ^p, word n, byte seed)
    byte want
    word k
    for k = 0 to n
        want = low(k) * 3 + seed
        if p^ != want
            errors += 1
        end
        p += 1
    end
    checks += n
end

proc fill(byte ^p, word n, byte seed)
    word k
    for k = 0 to n
        p^ = low(k) * 3 + seed
        p += 1
    end
end

proc same(byte ok)
    if ok == 0
        errors += 1
    end
    checks += 1
end

func S1_T f1(byte seed)
    S1_T v
    fill(@v.d, 1, seed)
    return v
end

func S2_T f2(byte seed)
    S2_T v
    fill(@v.d, 2, seed)
    return v
end

func S3_T f3(byte seed)
    S3_T v
    fill(@v.d, 3, seed)
    return v
end

func S4_T f4(byte seed)
    S4_T v
    fill(@v.d, 4, seed)
    return v
end

func S5 f5(byte seed)
    S5 v
    fill(@v.d, 5, seed)
    return v
end

func S8 f8(byte seed)
    S8 v
    fill(@v.d, 8, seed)
    return v
end

func S127 f127(byte seed)
    S127 v
    fill(@v.d, 127, seed)
    return v
end

func S128 f128(byte seed)
    S128 v
    fill(@v.d, 128, seed)
    return v
end

func S129 f129(byte seed)
    S129 v
    fill(@v.d, 129, seed)
    return v
end

func S200 f200(byte seed)
    S200 v
    fill(@v.d, 200, seed)
    return v
end

func S255 f255(byte seed)
    S255 v
    fill(@v.d, 255, seed)
    return v
end

proc test1()
    g1a = 77
    g1b = 88
    fill(@a1.d, 1, 1)
    b1 = a1
    verify(@b1.d, 1, 1)
    p1 = @b1
    fill(@a1.d, 1, 2)
    p1^ = a1
    verify(@b1.d, 1, 2)
    fill(@b1.d, 1, 3)
    a1 = p1^
    verify(@a1.d, 1, 3)
    fill(@e1[1].d, 1, 9)
    fill(@e1[3].d, 1, 8)
    e1[idx] = a1
    verify(@e1[2].d, 1, 3)
    verify(@e1[1].d, 1, 9)
    verify(@e1[3].d, 1, 8)
    a1 = e1[idx + 1]
    verify(@a1.d, 1, 8)
    e1[idx - 2] = e1[idx]
    verify(@e1[0].d, 1, 3)
    e1[1] = e1[3]
    verify(@e1[1].d, 1, 8)
    b1 = f1(40)
    verify(@b1.d, 1, 40)
    e1[idx] = f1(41)
    verify(@e1[2].d, 1, 41)
    p1^ = e1[idx]
    verify(@b1.d, 1, 41)
    same(g1a == 77)
    same(g1b == 88)
end

proc test2()
    g2a = 77
    g2b = 88
    fill(@a2.d, 2, 1)
    b2 = a2
    verify(@b2.d, 2, 1)
    p2 = @b2
    fill(@a2.d, 2, 2)
    p2^ = a2
    verify(@b2.d, 2, 2)
    fill(@b2.d, 2, 3)
    a2 = p2^
    verify(@a2.d, 2, 3)
    fill(@e2[1].d, 2, 9)
    fill(@e2[3].d, 2, 8)
    e2[idx] = a2
    verify(@e2[2].d, 2, 3)
    verify(@e2[1].d, 2, 9)
    verify(@e2[3].d, 2, 8)
    a2 = e2[idx + 1]
    verify(@a2.d, 2, 8)
    e2[idx - 2] = e2[idx]
    verify(@e2[0].d, 2, 3)
    e2[1] = e2[3]
    verify(@e2[1].d, 2, 8)
    b2 = f2(40)
    verify(@b2.d, 2, 40)
    e2[idx] = f2(41)
    verify(@e2[2].d, 2, 41)
    p2^ = e2[idx]
    verify(@b2.d, 2, 41)
    same(g2a == 77)
    same(g2b == 88)
end

proc test3()
    g3a = 77
    g3b = 88
    fill(@a3.d, 3, 1)
    b3 = a3
    verify(@b3.d, 3, 1)
    p3 = @b3
    fill(@a3.d, 3, 2)
    p3^ = a3
    verify(@b3.d, 3, 2)
    fill(@b3.d, 3, 3)
    a3 = p3^
    verify(@a3.d, 3, 3)
    fill(@e3[1].d, 3, 9)
    fill(@e3[3].d, 3, 8)
    e3[idx] = a3
    verify(@e3[2].d, 3, 3)
    verify(@e3[1].d, 3, 9)
    verify(@e3[3].d, 3, 8)
    a3 = e3[idx + 1]
    verify(@a3.d, 3, 8)
    e3[idx - 2] = e3[idx]
    verify(@e3[0].d, 3, 3)
    e3[1] = e3[3]
    verify(@e3[1].d, 3, 8)
    b3 = f3(40)
    verify(@b3.d, 3, 40)
    e3[idx] = f3(41)
    verify(@e3[2].d, 3, 41)
    p3^ = e3[idx]
    verify(@b3.d, 3, 41)
    same(g3a == 77)
    same(g3b == 88)
end

proc test4()
    g4a = 77
    g4b = 88
    fill(@a4.d, 4, 1)
    b4 = a4
    verify(@b4.d, 4, 1)
    p4 = @b4
    fill(@a4.d, 4, 2)
    p4^ = a4
    verify(@b4.d, 4, 2)
    fill(@b4.d, 4, 3)
    a4 = p4^
    verify(@a4.d, 4, 3)
    fill(@e4[1].d, 4, 9)
    fill(@e4[3].d, 4, 8)
    e4[idx] = a4
    verify(@e4[2].d, 4, 3)
    verify(@e4[1].d, 4, 9)
    verify(@e4[3].d, 4, 8)
    a4 = e4[idx + 1]
    verify(@a4.d, 4, 8)
    e4[idx - 2] = e4[idx]
    verify(@e4[0].d, 4, 3)
    e4[1] = e4[3]
    verify(@e4[1].d, 4, 8)
    b4 = f4(40)
    verify(@b4.d, 4, 40)
    e4[idx] = f4(41)
    verify(@e4[2].d, 4, 41)
    p4^ = e4[idx]
    verify(@b4.d, 4, 41)
    same(g4a == 77)
    same(g4b == 88)
end

proc test5()
    g5a = 77
    g5b = 88
    fill(@a5.d, 5, 1)
    b5 = a5
    verify(@b5.d, 5, 1)
    p5 = @b5
    fill(@a5.d, 5, 2)
    p5^ = a5
    verify(@b5.d, 5, 2)
    fill(@b5.d, 5, 3)
    a5 = p5^
    verify(@a5.d, 5, 3)
    fill(@e5[1].d, 5, 9)
    fill(@e5[3].d, 5, 8)
    e5[idx] = a5
    verify(@e5[2].d, 5, 3)
    verify(@e5[1].d, 5, 9)
    verify(@e5[3].d, 5, 8)
    a5 = e5[idx + 1]
    verify(@a5.d, 5, 8)
    e5[idx - 2] = e5[idx]
    verify(@e5[0].d, 5, 3)
    e5[1] = e5[3]
    verify(@e5[1].d, 5, 8)
    b5 = f5(40)
    verify(@b5.d, 5, 40)
    e5[idx] = f5(41)
    verify(@e5[2].d, 5, 41)
    p5^ = e5[idx]
    verify(@b5.d, 5, 41)
    same(g5a == 77)
    same(g5b == 88)
end

proc test8()
    g8a = 77
    g8b = 88
    fill(@a8.d, 8, 1)
    b8 = a8
    verify(@b8.d, 8, 1)
    p8 = @b8
    fill(@a8.d, 8, 2)
    p8^ = a8
    verify(@b8.d, 8, 2)
    fill(@b8.d, 8, 3)
    a8 = p8^
    verify(@a8.d, 8, 3)
    fill(@e8[1].d, 8, 9)
    fill(@e8[3].d, 8, 8)
    e8[idx] = a8
    verify(@e8[2].d, 8, 3)
    verify(@e8[1].d, 8, 9)
    verify(@e8[3].d, 8, 8)
    a8 = e8[idx + 1]
    verify(@a8.d, 8, 8)
    e8[idx - 2] = e8[idx]
    verify(@e8[0].d, 8, 3)
    e8[1] = e8[3]
    verify(@e8[1].d, 8, 8)
    b8 = f8(40)
    verify(@b8.d, 8, 40)
    e8[idx] = f8(41)
    verify(@e8[2].d, 8, 41)
    p8^ = e8[idx]
    verify(@b8.d, 8, 41)
    same(g8a == 77)
    same(g8b == 88)
end

proc test127()
    g127a = 77
    g127b = 88
    fill(@a127.d, 127, 1)
    b127 = a127
    verify(@b127.d, 127, 1)
    p127 = @b127
    fill(@a127.d, 127, 2)
    p127^ = a127
    verify(@b127.d, 127, 2)
    fill(@b127.d, 127, 3)
    a127 = p127^
    verify(@a127.d, 127, 3)
    fill(@e127[1].d, 127, 9)
    fill(@e127[3].d, 127, 8)
    e127[idx] = a127
    verify(@e127[2].d, 127, 3)
    verify(@e127[1].d, 127, 9)
    verify(@e127[3].d, 127, 8)
    a127 = e127[idx + 1]
    verify(@a127.d, 127, 8)
    e127[idx - 2] = e127[idx]
    verify(@e127[0].d, 127, 3)
    e127[1] = e127[3]
    verify(@e127[1].d, 127, 8)
    b127 = f127(40)
    verify(@b127.d, 127, 40)
    e127[idx] = f127(41)
    verify(@e127[2].d, 127, 41)
    p127^ = e127[idx]
    verify(@b127.d, 127, 41)
    same(g127a == 77)
    same(g127b == 88)
end

proc test128()
    g128a = 77
    g128b = 88
    fill(@a128.d, 128, 1)
    b128 = a128
    verify(@b128.d, 128, 1)
    p128 = @b128
    fill(@a128.d, 128, 2)
    p128^ = a128
    verify(@b128.d, 128, 2)
    fill(@b128.d, 128, 3)
    a128 = p128^
    verify(@a128.d, 128, 3)
    fill(@e128[1].d, 128, 9)
    fill(@e128[3].d, 128, 8)
    e128[idx] = a128
    verify(@e128[2].d, 128, 3)
    verify(@e128[1].d, 128, 9)
    verify(@e128[3].d, 128, 8)
    a128 = e128[idx + 1]
    verify(@a128.d, 128, 8)
    e128[idx - 2] = e128[idx]
    verify(@e128[0].d, 128, 3)
    e128[1] = e128[3]
    verify(@e128[1].d, 128, 8)
    b128 = f128(40)
    verify(@b128.d, 128, 40)
    e128[idx] = f128(41)
    verify(@e128[2].d, 128, 41)
    p128^ = e128[idx]
    verify(@b128.d, 128, 41)
    same(g128a == 77)
    same(g128b == 88)
end

proc test129()
    g129a = 77
    g129b = 88
    fill(@a129.d, 129, 1)
    b129 = a129
    verify(@b129.d, 129, 1)
    p129 = @b129
    fill(@a129.d, 129, 2)
    p129^ = a129
    verify(@b129.d, 129, 2)
    fill(@b129.d, 129, 3)
    a129 = p129^
    verify(@a129.d, 129, 3)
    fill(@e129[1].d, 129, 9)
    fill(@e129[3].d, 129, 8)
    e129[idx] = a129
    verify(@e129[2].d, 129, 3)
    verify(@e129[1].d, 129, 9)
    verify(@e129[3].d, 129, 8)
    a129 = e129[idx + 1]
    verify(@a129.d, 129, 8)
    e129[idx - 2] = e129[idx]
    verify(@e129[0].d, 129, 3)
    e129[1] = e129[3]
    verify(@e129[1].d, 129, 8)
    b129 = f129(40)
    verify(@b129.d, 129, 40)
    e129[idx] = f129(41)
    verify(@e129[2].d, 129, 41)
    p129^ = e129[idx]
    verify(@b129.d, 129, 41)
    same(g129a == 77)
    same(g129b == 88)
end

proc test200()
    g200a = 77
    g200b = 88
    fill(@a200.d, 200, 1)
    b200 = a200
    verify(@b200.d, 200, 1)
    p200 = @b200
    fill(@a200.d, 200, 2)
    p200^ = a200
    verify(@b200.d, 200, 2)
    fill(@b200.d, 200, 3)
    a200 = p200^
    verify(@a200.d, 200, 3)
    fill(@e200[1].d, 200, 9)
    fill(@e200[3].d, 200, 8)
    e200[idx] = a200
    verify(@e200[2].d, 200, 3)
    verify(@e200[1].d, 200, 9)
    verify(@e200[3].d, 200, 8)
    a200 = e200[idx + 1]
    verify(@a200.d, 200, 8)
    e200[idx - 2] = e200[idx]
    verify(@e200[0].d, 200, 3)
    e200[1] = e200[3]
    verify(@e200[1].d, 200, 8)
    b200 = f200(40)
    verify(@b200.d, 200, 40)
    e200[idx] = f200(41)
    verify(@e200[2].d, 200, 41)
    p200^ = e200[idx]
    verify(@b200.d, 200, 41)
    same(g200a == 77)
    same(g200b == 88)
end

proc test255()
    g255a = 77
    g255b = 88
    fill(@a255.d, 255, 1)
    b255 = a255
    verify(@b255.d, 255, 1)
    p255 = @b255
    fill(@a255.d, 255, 2)
    p255^ = a255
    verify(@b255.d, 255, 2)
    fill(@b255.d, 255, 3)
    a255 = p255^
    verify(@a255.d, 255, 3)
    fill(@e255[1].d, 255, 9)
    fill(@e255[3].d, 255, 8)
    e255[idx] = a255
    verify(@e255[2].d, 255, 3)
    verify(@e255[1].d, 255, 9)
    verify(@e255[3].d, 255, 8)
    a255 = e255[idx + 1]
    verify(@a255.d, 255, 8)
    e255[idx - 2] = e255[idx]
    verify(@e255[0].d, 255, 3)
    e255[1] = e255[3]
    verify(@e255[1].d, 255, 8)
    b255 = f255(40)
    verify(@b255.d, 255, 40)
    e255[idx] = f255(41)
    verify(@e255[2].d, 255, 41)
    p255^ = e255[idx]
    verify(@b255.d, 255, 41)
    same(g255a == 77)
    same(g255b == 88)
end

proc arr3()
    h3a = 77
    h3b = 88
    fill(@x3, 3, 5)
    y3 = x3
    verify(@y3, 3, 5)
    same(h3a == 77)
    same(h3b == 88)
end

proc arr128()
    h128a = 77
    h128b = 88
    fill(@x128, 128, 5)
    y128 = x128
    verify(@y128, 128, 5)
    same(h128a == 77)
    same(h128b == 88)
end

proc arr129()
    h129a = 77
    h129b = 88
    fill(@x129, 129, 5)
    y129 = x129
    verify(@y129, 129, 5)
    same(h129a == 77)
    same(h129b == 88)
end

proc arr255()
    h255a = 77
    h255b = 88
    fill(@x255, 255, 5)
    y255 = x255
    verify(@y255, 255, 5)
    same(h255a == 77)
    same(h255b == 88)
end

proc arr256()
    h256a = 77
    h256b = 88
    fill(@x256, 256, 5)
    y256 = x256
    verify(@y256, 256, 5)
    same(h256a == 77)
    same(h256b == 88)
end

proc arr257()
    h257a = 77
    h257b = 88
    fill(@x257, 257, 5)
    y257 = x257
    verify(@y257, 257, 5)
    same(h257a == 77)
    same(h257b == 88)
end

proc arr300()
    h300a = 77
    h300b = 88
    fill(@x300, 300, 5)
    y300 = x300
    verify(@y300, 300, 5)
    same(h300a == 77)
    same(h300b == 88)
end

proc initial()
    word k
    word sum
    sum = 0
    for k = 0 to 3
        sum = sum * 3 + t3[k]
    end
    same(sum == 74)
    sum = 0
    for k = 0 to 4
        sum = sum * 3 + t4[k]
    end
    same(sum == 286)
    sum = 0
    for k = 0 to 5
        sum = sum * 3 + t5[k]
    end
    same(sum == 1011)
    sum = 0
    for k = 0 to 8
        sum = sum * 3 + t8[k]
    end
    same(sum == 37692)
    sum = 0
    for k = 0 to 128
        sum = sum * 3 + t128[k]
    end
    same(sum == 20928)
    sum = 0
    for k = 0 to 129
        sum = sum * 3 + t129[k]
    end
    same(sum == 44097)
    sum = 0
    for k = 0 to 255
        sum = sum * 3 + t255[k]
    end
    same(sum == 728)
    sum = 0
    for k = 0 to 256
        sum = sum * 3 + t256[k]
    end
    same(sum == 55424)
    sum = 0
    for k = 0 to 260
        sum = sum * 3 + t260[k]
    end
    same(sum == 61854)
    sum = 0
    for k = 0 to 70
        sum = sum * 3 + tw[k]
    end
    same(sum == 11797)
    sum = 0
    for k = 0 to 2
        sum = sum * 3 + s0[k]
    end
    same(sum == 195)
    sum = 0
    for k = 0 to 3
        sum = sum * 3 + s1[k]
    end
    same(sum == 783)
    sum = 0
    for k = 0 to 4
        sum = sum * 3 + s2[k]
    end
    same(sum == 2550)
    sum = 0
    for k = 0 to 5
        sum = sum * 3 + s3[k]
    end
    same(sum == 7854)
    sum = 0
    for k = 0 to 13
        sum = sum * 3 + s4[k]
    end
    same(sum == 12740)
end

proc main()
    errors = 0
    checks = 0
    test1()
    test2()
    test3()
    test4()
    test5()
    test8()
    test127()
    test128()
    test129()
    test200()
    test255()
    arr3()
    arr128()
    arr129()
    arr255()
    arr256()
    arr257()
    arr300()
    initial()
    at = 1
end
