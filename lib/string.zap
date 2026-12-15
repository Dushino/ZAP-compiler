; ============================================================
; Module: string
; File:   lib/string.zap
; Platform: All
; Depends:  errno, types
;
; Description:
;   C string.h-inspired memory and string manipulation routines.
;   All strings are null-terminated byte arrays.
;   Functions that scan memory accept an explicit length or max limit.
;
; Exports (functions):
;   func byte^  memchr  (byte^ ptr, const byte val, const word len)
;   func byte   memcmp  (byte^ ptr1, byte^ ptr2, const word len)
;   func byte   strlen  (byte^ ptr, const byte max=255)
;   func byte   strncmp (byte^ str1, byte^ str2, const byte max)
;   func byte^  strnchr (byte^ ptr, const byte val, const byte max)
;
; Exports (procedures):
;   proc memcpy  (byte^ dst, byte^ src, const word len)
;   proc memset  (byte^ dst, const byte val, const word len)
;   proc strncat (byte^ dst, byte^ src, const byte max)
;   proc strncpy (byte^ dst, byte^ src, const byte max)
;
; Return value convention for comparison functions:
;   0 = equal,  1 = first argument is larger,  2 = second is larger
;
; Status: Complete
; ============================================================

.module "string"

.include "errno.zap"
.include "types.zap"



/*
    Returns a pointer to the first occurrence of a value in a block of memory
*/
func byte^ memchr(byte^ ptr, const byte val, const word len)
    byte i

    for i=0 to len
        if ptr^ == val
            return ptr
        end
    end

    return NULL
end


/*
    Compares two blocks of memory to determine which one represents a larger numeric value
    returns:
        0 = the same
        1 = first is bigger
        2 = second is bigger
*/
func byte memcmp(byte^ ptr1, byte^ ptr2, const word len)
    byte a1, a2
    word i

    for i = 0 to len
        a1 = ptr1^
        a2 = ptr2^
        if a1 > a2
            return 1
        elseif a1 < a2
            return 2
        end
        ptr1 += 1
        ptr2 += 1
    end

    return 0
end


/*
    Copy memory from source to destination        
*/
proc memcpy(byte^ dst, byte^ src, const word len)
    ; Overlap-safe: dst >= src copies backwards (from the end), dst < src forwards.
    ; Whole pages: 13.75 cycles per byte forwards (unrolled 4x), 16 backwards; the rest 18 and 16.
    asm
        lda _MEMCPY$DST+1
        cmp _MEMCPY$SRC+1
        bne memcpy_dir          ; the high bytes decide
        lda _MEMCPY$DST
        cmp _MEMCPY$SRC
memcpy_dir:
        bcs memcpy_bwd          ; dst >= src -> backward

        ; === FORWARD COPY (dst < src) ===
        ldy #$00
        ; Full pages (forward), 4 bytes per pass (256 = 64 * 4)
        lda _MEMCPY$LEN+1
        beq memcpy_fwd_rem      ; no full pages
        tax                     ; X = page counter
memcpy_fwd_page:
        lda (_MEMCPY$SRC),y
        sta (_MEMCPY$DST),y
        iny
        lda (_MEMCPY$SRC),y
        sta (_MEMCPY$DST),y
        iny
        lda (_MEMCPY$SRC),y
        sta (_MEMCPY$DST),y
        iny
        lda (_MEMCPY$SRC),y
        sta (_MEMCPY$DST),y
        iny
        bne memcpy_fwd_page
        inc _MEMCPY$SRC+1
        inc _MEMCPY$DST+1
        dex
        bne memcpy_fwd_page
memcpy_fwd_rem:
        ; Remaining bytes (forward), Y = 0
        ldx _MEMCPY$LEN
        beq memcpy_fwd_end
memcpy_fwd_tail:
        lda (_MEMCPY$SRC),y
        sta (_MEMCPY$DST),y
        iny
        dex
        bne memcpy_fwd_tail
memcpy_fwd_end:
        jmp memcpy_done

        ; === BACKWARD COPY (dst >= src): from the end ===
memcpy_bwd:
        ; Advance src and dst to point to end: ptr += len
        clc
        lda _MEMCPY$SRC
        adc _MEMCPY$LEN
        sta _MEMCPY$SRC
        lda _MEMCPY$SRC+1
        adc _MEMCPY$LEN+1
        sta _MEMCPY$SRC+1
        clc
        lda _MEMCPY$DST
        adc _MEMCPY$LEN
        sta _MEMCPY$DST
        lda _MEMCPY$DST+1
        adc _MEMCPY$LEN+1
        sta _MEMCPY$DST+1

        ; Full pages (backward), from the end: ptr - 256 + $FF .. ptr - 256 + 0
        ldx _MEMCPY$LEN+1       ; X = page counter
        beq memcpy_bwd_rem
memcpy_bwd_page:
        dec _MEMCPY$SRC+1
        dec _MEMCPY$DST+1
        ldy #$FF
memcpy_bwd_ploop:
        lda (_MEMCPY$SRC),y
        sta (_MEMCPY$DST),y
        dey
        bne memcpy_bwd_ploop
        lda (_MEMCPY$SRC),y     ; byte 0 of the page
        sta (_MEMCPY$DST),y
        dex
        bne memcpy_bwd_page
memcpy_bwd_rem:
        ; The rest lies at the start of the block, in front of the pointers: ptr - rest .. ptr - 1.
        ; Pointers - (rest + 1) (SBC with the carry clear), then Y = rest .. 1
        ldy _MEMCPY$LEN
        beq memcpy_done
        clc
        lda _MEMCPY$SRC
        sbc _MEMCPY$LEN
        sta _MEMCPY$SRC
        lda _MEMCPY$SRC+1
        sbc #0
        sta _MEMCPY$SRC+1
        clc
        lda _MEMCPY$DST
        sbc _MEMCPY$LEN
        sta _MEMCPY$DST
        lda _MEMCPY$DST+1
        sbc #0
        sta _MEMCPY$DST+1
memcpy_bwd_tail:
        lda (_MEMCPY$SRC),y
        sta (_MEMCPY$DST),y
        dey
        bne memcpy_bwd_tail
memcpy_done:
    end
end


/*
    Fill memory with byte value
*/
proc memset(byte^ dst, const byte val, const word len)
    ; Whole pages: 8.75 cycles per byte (unrolled 4x); the rest backwards: 11.
    asm
        lda _MEMSET$VAL
        ldx _MEMSET$LEN+1       ; X = number of whole pages
        beq memset_remainder
        ldy #$00
memset_page:
        sta (_MEMSET$DST),y
        iny
        sta (_MEMSET$DST),y
        iny
        sta (_MEMSET$DST),y
        iny
        sta (_MEMSET$DST),y
        iny
        bne memset_page
        inc _MEMSET$DST+1       ; next dest page
        dex
        bne memset_page
memset_remainder:
        ; the rest from its end: Y = rest - 1 .. 0 (DEY sets Z for the last one)
        ldy _MEMSET$LEN
        beq memset_done
memset_tail:
        dey
        sta (_MEMSET$DST),y
        bne memset_tail
memset_done:
    end
end


/*
    Appends one string to the end of another
*/
proc strncat(byte^ dst, byte^ src, byte max=255)
    byte i, m, v
    byte^ ptr

    m = strlen(dst)
    dst += m

    m = strlen(src)

    for i = 0 to m
        v = src^
        dst^ = v        
        if v == 0                        
            return
        end
        dst += 1
        src += 1
    end   

end


/*
    Returns a pointer to the first occurrence of a character in a string
*/
func byte^ strnchr(byte^ ptr, const byte val, const byte max)
    byte i, v

    for i=0 to max
        v = ptr^ 
        if v == 0
            return NULL
        end
        if  v == val
            return ptr
        end
    end

    return NULL
end


/*
    Compares the ASCII values of a specified number of characters in two strings to determine which string has a higher value
*/
func byte strncmp(byte^ str1, byte^ str2, const byte max)
    byte a1, a2
    byte i

    for i = 0 to max
        a1 = str1^
        a2 = str2^
        if a1 > a2
            return 1
        elseif a1 < a2
            return 2
        end
        str1 += 1
        str2 += 1
    end

    return 0
end


/*
    Copies a number of characters from one string into the memory of another string
*/
proc strncpy(byte^ dst, byte^ src, const byte max)
    byte i, v

    for i = 0 to max
        v = src^
        dst^ = v
        if v == 0
            return
        end
        dst += 1
        src += 1
    end
end


/*
    Return the length of a string
*/
func byte strlen(byte^ ptr, const byte max=255)

    byte i, val

    for i=0 to max
        val = ptr^
        if val == 0
            return i
        end
        ptr += 1
    end

    return 0
end

; EOF
