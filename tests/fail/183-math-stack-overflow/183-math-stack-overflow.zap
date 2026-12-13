; Nine intermediate results wait at the same time, MATH_STACK has room for eight.
long a = 5
long r

proc main()
    r = (a + 1) ^ ((a + 2) * ((a + 3) ^ ((a + 4) * ((a + 5) ^ ((a + 6) * ((a + 7) ^ ((a + 8) * (a + 9))))))))
    r = (a + 1) ^ ((a + 2) * ((a + 3) ^ ((a + 4) * ((a + 5) ^ ((a + 6) * ((a + 7) ^ ((a + 8) * ((a + 9) ^ (a + 10)))))))))
end
