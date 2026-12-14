#!/usr/bin/env python3
"""Compile+assemble+simulate every tests/pass test (4 variants) with a given compiler.py;
write JSON {test: {variant: [com_bytes, cycles, dump]}}.  Runs in a scratch work dir.
usage: bench.py <compiler.py> <out.json> <workdir> [test-glob-filter]"""
import glob, json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
comp, out_json, work = sys.argv[1], sys.argv[2], sys.argv[3]
flt = sys.argv[4] if len(sys.argv) > 4 else ''
os.makedirs(work, exist_ok=True)
VARS = {'default': [], '6502': ['-6502'], 'O1': ['-O1'], '6502_-O1': ['-6502', '-O1']}

def run(zap, vname):
    flags = VARS[vname]
    cpu = '6502' if '-6502' in flags else '65c02'
    base = os.path.join(work, os.path.basename(zap)[:-4] + '_' + vname)
    try:
        subprocess.run(['python3', comp, *flags, zap, '-o', base + '.s'], cwd=os.path.dirname(comp), check=True, capture_output=True)
        subprocess.run(['ca65', '-I', 'lib', '-t', 'none', '--cpu', cpu, base + '.s', '-o', base + '.o'], cwd=ROOT, check=True, capture_output=True)
        subprocess.run(['ca65', '-I', 'lib', '-t', 'none', '--cpu', cpu, 'lib/atari/exehdr.s', '-o', base + '_h.o'], cwd=ROOT, check=True, capture_output=True)
        subprocess.run(['ld65', '-C', 'cfg/my_atari.cfg', base + '_h.o', base + '.o', '-o', base + '.com'], cwd=ROOT, check=True, capture_output=True)
        r = subprocess.run(['6502_simulator', '--cpu', cpu, '--config', zap[:-4] + '.json', '--verbose', '--dump-file', base + '.txt', base + '.com'], cwd=ROOT, capture_output=True, text=True)
        cyc = int(re.search(r'Total cycles executed: (\d+)', r.stdout).group(1))
        dump = open(base + '.txt').read()
        return os.path.getsize(base + '.com'), cyc, dump
    except Exception as e:
        return None

tests = sorted(t for t in glob.glob(f'{ROOT}/tests/pass/*/*.zap') if flt in t and os.path.exists(t[:-4] + '.json'))
jobs = [(t, v) for t in tests for v in VARS]
res = {}
with ThreadPoolExecutor(max_workers=os.cpu_count() or 4) as ex:
    for (t, v), r in zip(jobs, ex.map(lambda j: run(*j), jobs)):
        res.setdefault(os.path.basename(t)[:-4], {})[v] = r
json.dump(res, open(out_json, 'w'))
fails = sorted({f'{t}:{v}' for t, vv in res.items() for v, r in vv.items() if r is None})
bad_ref = []
for t in tests:
    name = os.path.basename(t)[:-4]
    ref = t[:-4] + '.ref'
    if os.path.exists(ref):
        want = open(ref).read()
        bad_ref += [f'{name}:{v}' for v, r in res[name].items() if r is not None and r[2] != want]
print(f'{len(tests)} tests, failures: {fails}')
print(f'.ref mismatches: {bad_ref}')
