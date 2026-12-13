#!/bin/bash
rm -f *.s
rm -f *.o
rm -f *.atr
rm -f *.d65
rm -f *.map
rm -f *.xex

chmod a+rwx dir2atr
python3 ../compiler.py -O1 -I lib -6502 -D AUTOSTART -cfg ../cfg/my_atari.cfg -o benchmarks.s benchmarks.zap || exit
ca65 benchmarks.s -o benchmarks.o || exit
ld65 -C ../cfg/my_atari.cfg -m benchmarks.map benchmarks.o -o benchmarks.xex || exit
da65 -m -v -v -v -S 0x4000 --comments 3 benchmarks.xex -o benchmarks.d65
cp benchmarks.xex ./disk/AUTORUN.SYS
./dir2atr -E -b Dos25 benchmarks.atr disk
atari800 -xl -nobasic benchmarks.atr
./adir -1 -r -t benchmarks.atr 
