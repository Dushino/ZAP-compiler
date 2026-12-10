; Probe: struct arrays with variable index, field updates
struct Sprite
    byte x
    byte y
    byte dx
    byte dy
end

Sprite sprites[8]
byte result @40000 = 0

proc init_sprites()
    byte i
    for i = 0 to 8
        sprites[i].x = i
        sprites[i].y = i + 10
        sprites[i].dx = 1
        sprites[i].dy = 2
    end
end

proc move_sprites()
    byte i
    for i = 0 to 8
        sprites[i].x = sprites[i].x + sprites[i].dx
        sprites[i].y = sprites[i].y + sprites[i].dy
        if sprites[i].x > 200
            sprites[i].dx = 0
        end
    end
end

proc main()
    init_sprites()
    move_sprites()
    move_sprites()
    result = sprites[3].x + sprites[7].y
end
