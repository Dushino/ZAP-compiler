# Benchmarks: ZAP! and Action!

The six tests of [pedromagician/Atari800-benchmarks](https://github.com/pedromagician/Atari800-benchmarks)
(`a.act` … `f.act`), written in ZAP! in [benchmarks.zap](benchmarks.zap). The values are those noted
in its comments.

- Built with `go.sh` / `go.bat`: `-6502 -O1`
- PAL Atari; the programs measure the time themselves in jiffies (1/50 s)
- Test E runs with the screen switched off (`SDMCTL = 0`) in both languages

| Test | What | Action! | ZAP! | ZAP! is faster |
| --- | --- | ---: | ---: | ---: |
| A | `puts` 500× | 10.44 s (522) | 5.98 s (299) | 1.75x |
| B | assignment | 0.10 s (5) | 0.04 s (2) | 2.50x * |
| C | increment | 0.10 s (5) | 0.04 s (2) | 2.50x * |
| D | arithmetic | 3.34 s (167) | 0.26 s (13) | 12.85x |
| E | sieve of Eratosthenes | 1.52 s (76) | 0.70 s (35) | 2.17x |
| F | screen fill | 0.52 s (26) | 0.10 s (5) | 5.20x |
| **Total** | | **16.02 s (801)** | **7.12 s (356)** | **2.25x** |

In parentheses: jiffies. "2.25x" means that the Action! program needs 2.25 times as long as the
ZAP! program (time of Action! divided by time of ZAP!). Test A writes 500 lines and scrolls the screen
for almost every one of them; it became faster with `memcpy` / `memset` of lib/string.zap (6.72 s → 6.00 s).

The variables of the tests B, C, D and E are marked `#KEEP`: since version 1.1.0 the compiler leaves out values that nobody
reads, and without it these tests would measure empty loops. With `#KEEP` every value is computed and stands in
memory, also the loop counter in every pass, which costs the jiffy that B, C and E need more than with version 1.0.0.

\* Tests B and C take only a few jiffies, below what the measurement can resolve: 1 jiffy can be
anything up to 2. Their factor is only a rough value.

## Test E: sieve of Eratosthenes

Both programs calculate 1899 primes. The sieve of BYTE magazine keeps only odd numbers: the flag
`i` stands for 2·i + 3, so 8192 flags are the odd numbers from 3 to 16385, and there are 1899 primes
among them (1900 with the 2). A calculator that counts the primes up to 8192 gives 1028; that is
another range, not an error.

The time of ZAP! over the development of the compiler:

| Version | Time |
| --- | ---: |
| before the peephole optimisations (screen on) | 1.88 s |
| peephole optimisations, 2026-03-25 | 1.204 s |
| 2026-03-30 | 0.830 s |
| 1.0.0, 2026-12-15 | 0.68 s |
| 1.1.0, 2026-12-29, all variables with `#KEEP` | 0.70 s |
