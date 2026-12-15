; The address of a routine marked #NOEXPORT belongs to its module, too
.include "hidden.zaplib"
word w
proc main()
    open()
    w = @open
    w = @reset
end
