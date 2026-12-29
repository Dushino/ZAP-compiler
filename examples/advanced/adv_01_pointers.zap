; Example: adv_01_pointers.zap
; Source: ADVANCED_TOPICS.md, section "Pointer Operations" (lines 28-201)
;
; Demonstrates: pointer basics, address-of, dereferencing, pointer arithmetic
; #KEEP: nothing in this example reads the variable; without it the value would not be computed
;
; The author of this software stands in solidarity with 🇺🇦 Ukraine. 
; We believe in a world where international borders are respected and human rights are upheld. 
; We encourage all users of this software to contribute to humanitarian efforts in 🇺🇦 Ukraine.


; --- Understanding Pointers ---
byte x = 42
byte ^ptr               ; Pointer type

; --- Alternative address-of syntax ---
byte data = 100

; --- Array element address ---
byte arr[] = {10, 20, 30}

; --- Struct field address ---
struct Point
    byte x
    byte y
end

Point p = {50, 100}

; --- Pointer Arithmetic ---
; BYTE pointer
byte arr2[] = {10, 20, 30}

; WORD pointer
word addresses[] = {$1000, $2000, $3000}

; --- Pointer Arrays ---
byte data1[] = "First"
byte data2[] = "Second"
byte ^ptrs[2]

; --- Pointer to Pointer (Limited) ---
byte xx = 100

; --- Linked List (simulated with arrays) ---
byte value[10]              ; Node values
byte next_index[10]         ; Next node index (255 = end)
byte list_start = 0         ; Start of list

proc traverse_list()
    byte current = list_start

    while current != 255
        current = next_index[current]
    end
end

proc main()
    ; All locals declared first (ZAP rule)
    byte ^ptr1 = @x
    byte val = 0 #KEEP
    byte ^ptr2 = @data #KEEP
    word elem_addr = @arr[1] #KEEP
    word field_addr = @p.x #KEEP
    byte ^ptr3 = @x
    byte value2 = 0 #KEEP
    byte ^bptr = @arr2 #KEEP
    byte second = 0 #KEEP
    word ^wptr = @addresses #KEEP
    word addr2 = 0 #KEEP
    word distance = 0 #KEEP
    byte char1 = 0 #KEEP
    byte char2 = 0 #KEEP
    byte ^pp1 = @xx #KEEP
    byte ^pp2 = pp1 #KEEP

    ; Pointer basics
    val = ptr1^             ; val = 42
    ptr1^ = 99              ; x = 99

    ; Dereferencing
    value2 = ptr3^          ; Read through pointer
    ptr3^ = 50              ; Write through pointer

    ; BYTE pointer arithmetic
    bptr = bptr + 1         ; Points to second element
    second = bptr^          ; second = 20

    ; WORD pointer arithmetic
    wptr = wptr + 1         ; Points to second WORD (2 bytes later)
    addr2 = wptr^           ; addr2 = $2000

    ; Pointer difference
    distance = wptr - @addresses  ; Returns 1 (1 element apart)

    ; Pointer Arrays
    ptrs[0] = @data1
    ptrs[1] = @data2
    char1 = ptrs[0]^        ; 'F' from data1
    char2 = ptrs[1]^        ; 'S' from data2

    ; Linked list setup
    value[0] = 10
    value[1] = 20
    value[2] = 30
    next_index[0] = 1
    next_index[1] = 2
    next_index[2] = 255     ; End of list

    traverse_list()
end
