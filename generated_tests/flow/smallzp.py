#!/usr/bin/env python3
"""All tests of tests/pass once more with a small zero page: some variables and pointers are then
outside of it, other ones have to make room.  The results must be those of the .ref files.

usage: smallzp.py [compiler-dir]
"""
import concurrent.futures as cf, glob, os, re, subprocess, sys, tempfile

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ROOT = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else REPO
STARTS = ('0x82', '180', '205', '225', '240')


# One test with one size of zero page: 'ok', 'full' (zero page overflow) or an error.
def check(job):
    n, zap, start, options, work = job
    cpu, base = '6502' if '6502' in options else '65c02', os.path.join(work, str(n))

    def sh(*cmd):
        return subprocess.run(cmd, capture_output=True, text=True, cwd=REPO)

    c = sh(sys.executable, ROOT + '/compiler.py', *options.split(), '-ZPSTART', start, zap, '-o', base + '.s')
    if c.returncode:
        return zap, start, options, 'full' if 'ero page' in c.stdout + c.stderr else (c.stdout + c.stderr)[-200:]
    for cmd in (['ca65', '-I', 'lib', '-t', 'none', '--cpu', cpu, base + '.s', '-o', base + '.o'],
                ['ca65', '-I', 'lib', '-t', 'none', '--cpu', cpu, 'lib/atari/exehdr.s', '-o', base + '_h.o'],
                ['ld65', '-C', 'cfg/my_atari.cfg', base + '_h.o', base + '.o', '-o', base + '.com']):
        c = sh(*cmd)
        if c.returncode:
            # (_P),y in an ASM block (of the test or of an included library) needs a pointer for which there is no place
            full = 'Range error' in c.stderr and re.search(r'\(_\w+(\$\w+)?\),\s*y', open(base + '.s').read(), re.I)
            return zap, start, options, 'full' if full else c.stderr[-200:]
    sh('6502_simulator', '--cpu', cpu, '--config', zap[:-4] + '.json', '--dump-file', base + '.txt', base + '.com')
    try:
        same = open(base + '.txt').read().split() == open(zap[:-4] + '.ref').read().split()
    except OSError:
        same = False
    used = re.search(r'ZP usage: (\d+) of (\d+)', open(base + '.s').read())
    for f in glob.glob(base + '[._]*'):
        os.remove(f)
    return zap, start, options, 'ok' if same and used and int(used[1]) <= int(used[2]) else 'DIFFERS'


def main():
    tests = sorted(t for t in glob.glob(REPO + '/tests/pass/*/*.zap') if os.path.exists(t[:-4] + '.ref') and 'incbin' not in t)
    tally, bad = {'ok': 0, 'full': 0}, 0
    with tempfile.TemporaryDirectory() as work:
        jobs = [(n, *j, work) for n, j in enumerate((t, s, o) for t in tests for s in STARTS for o in ('', '-6502 -O1'))]
        with cf.ThreadPoolExecutor(os.cpu_count()) as ex:
            for zap, start, options, result in ex.map(check, jobs):
                if result in tally:
                    tally[result] += 1
                else:
                    bad += 1
                    print(f'{os.path.relpath(zap, REPO)} -ZPSTART {start} {options}: {result}', flush=True)
    print(f"{len(jobs)} runs: {tally['ok']} ok, {tally['full']} zero page too small, {bad} wrong")
    sys.exit(bad > 0)


if __name__ == '__main__':
    main()
