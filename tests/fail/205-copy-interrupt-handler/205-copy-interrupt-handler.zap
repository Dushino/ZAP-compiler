; #COPY makes copies for the interrupt handlers that call a routine; nothing calls a handler
volatile byte ticks
proc on_vbi() #interrupt #copy
    ticks += 1
end
proc main()
end
