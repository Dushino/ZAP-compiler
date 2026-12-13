; A handler is started by the processor: there is nobody who could pass arguments.
byte n

proc vbi(byte a) #interrupt
    n = a
end

proc main()
    n = 0
end
