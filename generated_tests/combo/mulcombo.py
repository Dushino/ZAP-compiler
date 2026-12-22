#!/usr/bin/env python3
"""Products with constants: every n from 0 to 600 and special values x BYTE / WORD operand x BYTE / WORD target,
for operands with limit values, in all 4 variants; compared with Python.  Even constants are on the left side.
usage: mulcombo.py
"""
import sys
import concurrent.futures as cf, os
from combo import OUT, run

BYTES = [0, 1, 2, 3, 100, 127, 128, 129, 255]
WORDS = [0, 1, 2, 255, 256, 257, 12345, 32767, 32768, 65535]
NUMBERS = list(range(0, 601)) + [1 << k for k in range(10, 16)] + [(1 << k) - 1 for k in range(10, 17)] + [(1 << k) + 1 for k in range(10, 16)] + [
    768, 1280, 3840, 0xF000, 0xFF00, 0xFFF0, 0xFFFE, 1000, 10000, 40960, 50000]
FORMS = [('b', 'byte', BYTES, 1), ('b', 'word', BYTES, 2), ('w', 'byte', WORDS, 1), ('w', 'word', WORDS, 2)]     # operand, target


def program(numbers):
    """Every product is stored as a WORD."""
    count = len(numbers) * sum(len(f[2]) for f in FORMS)
    lines = [f'byte bv[{len(BYTES)}] = {{{", ".join(map(str, BYTES))}}}', f'word wv[{len(WORDS)}] = {{{", ".join(map(str, WORDS))}}}',
             f'word res[{count}] @40000', 'word ^r = @res', 'byte b', 'word w']
    expected = []
    for n in numbers:
        lines += [f'proc t{n}()', '    byte k', '    byte tb', '    word tw']
        for operand, target, values, width in FORMS:
            lines += [f'    for k = 0 to {len(values)}', f'        {operand} = {operand}v[k]', f'        t{target[0]} = {operand} * {n}' if n & 1 else f'        t{target[0]} = {n} * {operand}',
                      f'        r^ = t{target[0]}', '        r += 1', '    end']
            expected += [(f'{target} = {operand} * {n}, {operand} = {v}', v * n & (1 << 8 * width) - 1) for v in values]
        lines += ['end']
    return '\n'.join(lines + ['proc main()'] + [f'    t{n}()' for n in numbers] + ['end']) + '\n', expected


def main():
    """Build and run everything."""
    os.makedirs(OUT, exist_ok=True)
    jobs, total, failed = {}, 0, []
    with cf.ThreadPoolExecutor(os.cpu_count()) as pool:
        for k in range(0, len(NUMBERS), 30):
            text, expected = program(NUMBERS[k:k + 30])
            name = f'mul_{k // 30}'
            with open(os.path.join(OUT, name + '.zap'), 'w') as fh:
                fh.write(text)
            with open(os.path.join(OUT, name + '.json'), 'w') as fh:
                fh.write('{"max_cycles": 9000000, "verbose": false, "dump_memory": ["0x9C40-0x%04X"]}' % (0x9C40 + 2 * len(expected) - 1))
            for variant in ('', '-6502', '-O1', '-6502 -O1'):
                jobs[pool.submit(run, name, variant)] = expected, variant
        for job in cf.as_completed(jobs):
            (expected, variant), mem = jobs[job], job.result()
            if isinstance(mem, str):
                failed.append(f'[{variant}] {mem}')
                continue
            for k, (text, want) in enumerate(expected):
                total += 1
                got = mem.get(0x9C40 + 2 * k, 0) | mem.get(0x9C41 + 2 * k, 0) << 8
                if got != want:
                    failed.append(f'[{variant}] {text}: {got}, expected {want}')
    print(f'{total} products, {len(failed)} wrong')
    print('\n'.join(failed[:20]))
    if failed:
        sys.exit(1)


if __name__ == '__main__':
    main()
