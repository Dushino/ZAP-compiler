struct H
    byte ^bp
    long ^lp
end
long la[3] = {100000, 200000, 300000}
H hh
H hs[2]
word rw[4] @40000
proc main()
    long ^fl
    H ^h = @hh
    byte i = 1
    hh.lp = @la
    fl = hh.lp
    rw[0] = fl - @la
    hh.lp = fl
    fl = h^.lp
    h^.lp = fl
    hs[i].lp = fl
    fl = hs[i].lp
end
