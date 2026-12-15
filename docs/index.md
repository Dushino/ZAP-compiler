---
nav_order: 1
---

# ZAP!

A high-level language that compiles to **6502 / 65C02 assembly**, targeting **Atari 8-bit** computers. Combines high-level constructs (structs, enums, functions, loops) with low-level control (pointers, hardware registers, inline assembly) and produces tight, optimized 6502 code.

[Get started](GETTING_STARTED.md) · [View on GitHub](https://github.com/Dushino/ZAP-compiler)

---

## Quickstart

Save this as `hello.zap`:

```zap
.include "lib/atari/atari_stdio.zap"

proc main()
    puts("Hello, ZAP!")
end
```

Compile, assemble, and link:

```bash
zapc -6502 -O1 hello.zap -o hello.s
ca65 hello.s -o hello.o
ld65 -C cfg/my_atari.cfg hello.o -o hello.xex
```

`-6502` generates code for the 6502 of the 8-bit Atari; without it the compiler uses the
instructions of the 65C02. The Atari file header comes from the included library; a program
without it must also be linked with `lib/atari/exehdr.s`.

The resulting `hello.xex` runs on any Atari 8-bit emulator (Altirra, Atari800) or real hardware.

## Performance

In benchmark comparisons, ZAP! generates code that runs **about 2x as fast as Action!** on the Atari 8-bit platform (1.74x to 12.85x per test).

## Documentation

Browse the guides using the sidebar, or start with:

- [Getting Started Guide](GETTING_STARTED.md) — beginner tutorial
- [Language Reference](ZAP_LANGUAGE_REFERENCE.md) — complete language spec
- [Advanced Topics](ADVANCED_TOPICS.md) — pointers, inline assembly, optimization
- [Standard Library](STDLIB.md) — built-in functions and modules
- [Error Messages](ERROR_MESSAGES.md) — compiler error catalog
- [Known Limitations](KNOWN_LIMITATIONS.md) — current limitations
- [Architecture](ARCHITECTURE.md) — how the compiler works internally
- [IDE Integration](IDE_INTEGRATION.md) — VS Code setup

## License

ZAP! is released under the [GNU General Public License v3.0](https://github.com/Dushino/ZAP-compiler/blob/main/LICENSE).
