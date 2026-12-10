byte r @40000
proc fill(byte^ d)
    d^ = 7
end
proc main()
    byte buf[4]
    fill(buf)
    r = buf[0]
end
