#!/bin/bash
# Build+simulate one .zap in all 4 variants; print memory dump per variant.
# usage: run1.sh file.zap   (needs file.json next to it)
cd /home/dusan/src/ZAP-compiler
f=$1; b=${f%.zap}
for v in "" "-6502" "-O1" "-6502 -O1"; do
  n=$(echo "x$v" | tr -d ' -'); cpu=$(echo "$v" | grep -q 6502 && echo 6502 || echo 65c02)
  out=$(python3 compiler.py $v $f -o ${b}_$n.s 2>&1) || { echo "[$v] COMPILE FAIL: $out"; continue; }
  ca65 -I lib -t none --cpu $cpu ${b}_$n.s -o ${b}_$n.o || { echo "[$v] CA65 FAIL"; continue; }
  ca65 -I lib -t none --cpu $cpu lib/atari/exehdr.s -o ${b}_${n}_hdr.o
  ld65 -C cfg/my_atari.cfg ${b}_${n}_hdr.o ${b}_$n.o -o ${b}_$n.com || { echo "[$v] LD65 FAIL"; continue; }
  cyc=$(6502_simulator --cpu $cpu --config ${b}.json --verbose --dump-file ${b}_$n.txt ${b}_$n.com | grep -o "Total cycles executed: [0-9]*" | grep -o "[0-9]*$")
  sz=$(stat -c %s ${b}_$n.com)
  echo "[${v:-default}] $(cat ${b}_$n.txt | tr '\n' ' ')  (cycles $cyc, com $sz B)"
  rm -f ${b}_$n.o ${b}_${n}_hdr.o
done
