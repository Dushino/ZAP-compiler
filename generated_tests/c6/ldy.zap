long res[2] @40000
word bw[200]
long l1 = $12345678
word w2 = 300
byte iv
proc main()
    iv = 20
    res[0] = bw[iv]
    iv = 21
    bw[iv] = l1 / w2
    res[1] = bw[iv]
end
