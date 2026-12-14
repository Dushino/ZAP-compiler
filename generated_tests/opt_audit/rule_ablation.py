#!/usr/bin/env python3
"""Rule ablation for peephole_optimize: disable one rule / pass at a time and measure.

Rules = top-level `if` statements inside the main `while i < len(self.code)` loop of
CodeGen.peephole_optimize (each rewrites a pattern and `continue`s) plus the helper passes
called by it (`optimized = self._pass(optimized)`).  For every rule a copy of the compiler
with that rule disabled is built in <work>/<rule>/ and all tests/pass tests are compiled
and simulated in the -O1 variants (peephole runs only there).

usage: rule_ablation.py <work-dir> [--list] [rule-id ...]
output: <work-dir>/ablation.json  {rule: {"bytes":…, "cycles":…, "bad_ref":[…], "fail":[…]}}
"""
import ast, glob, json, os, re, shutil, subprocess, sys
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.path.join(ROOT, 'codegen_expr.py')
VARS = {'O1': ['-O1'], '6502_-O1': ['-6502', '-O1']}


def find_rules(src: str):
    """[(rule_id, kind, node_info, title)] for loop rules and helper passes."""
    tree = ast.parse(src)
    lines = src.splitlines()
    fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == 'peephole_optimize')
    loop = next(n for n in fn.body if isinstance(n, ast.While))
    rules = []
    for st in loop.body:
        if not isinstance(st, ast.If):
            continue
        has_continue = any(isinstance(x, ast.Continue) for x in ast.walk(st))
        if not has_continue:
            continue
        # title: nearest comment block above
        k = st.lineno - 2
        title = ''
        while k >= 0 and lines[k].strip().startswith('#'):
            title = lines[k].strip().lstrip('# ').strip() if not title else lines[k].strip().lstrip('# ').strip()
            k -= 1
        first = lines[k + 1].strip().lstrip('# ').strip() if k + 1 < st.lineno - 1 else lines[st.lineno - 1].strip()
        rules.append((f"L{st.lineno}", 'if', st, first[:90]))
    for st in fn.body:
        if (isinstance(st, ast.Assign) and isinstance(st.value, ast.Call)
                and isinstance(st.value.func, ast.Attribute) and st.value.func.attr.startswith('_')):
            rules.append((st.value.func.attr, 'pass', st, st.value.func.attr))
    return rules


def disabled_source(src: str, rule) -> str:
    """Source with one rule disabled."""
    rid, kind, st, _ = rule
    lines = src.splitlines(keepends=True)
    if kind == 'if':
        t = st.test
        # insert ")" at the end of the test first (positions stay valid for the start)
        el, ec = t.end_lineno - 1, t.end_col_offset
        lines[el] = lines[el][:ec] + ')' + lines[el][ec:]
        sl, sc = t.lineno - 1, t.col_offset
        lines[sl] = lines[sl][:sc] + 'False and (' + lines[sl][sc:]
    else:
        target = st.targets[0]
        arg = ast.unparse(st.value.args[0]) if st.value.args else 'None'
        sl = st.lineno - 1
        indent = lines[sl][:len(lines[sl]) - len(lines[sl].lstrip())]
        for k in range(st.lineno - 1, st.end_lineno):
            lines[k] = ''
        lines[sl] = f"{indent}{ast.unparse(target)} = {arg}\n"
    return ''.join(lines)


def build_tree(work: str, name: str, src: str) -> str:
    """Copy of the compiler sources with the given codegen_expr.py; returns compiler.py path."""
    d = os.path.join(work, name)
    os.makedirs(d, exist_ok=True)
    for f in glob.glob(os.path.join(ROOT, '*.py')):
        shutil.copy(f, d)
    open(os.path.join(d, 'codegen_expr.py'), 'w').write(src)
    return os.path.join(d, 'compiler.py')


def run_one(comp: str, zap: str, vname: str, out: str):
    """compile + assemble + link + simulate; (bytes, cycles, dump) or None."""
    flags = VARS[vname]
    cpu = '6502' if '-6502' in flags else '65c02'
    base = os.path.join(out, os.path.basename(zap)[:-4] + '_' + vname)
    try:
        subprocess.run(['python3', comp, *flags, zap, '-o', base + '.s'], cwd=os.path.dirname(comp), check=True, capture_output=True, timeout=300)
        subprocess.run(['ca65', '-I', 'lib', '-t', 'none', '--cpu', cpu, base + '.s', '-o', base + '.o'], cwd=ROOT, check=True, capture_output=True)
        subprocess.run(['ca65', '-I', 'lib', '-t', 'none', '--cpu', cpu, 'lib/atari/exehdr.s', '-o', base + '_h.o'], cwd=ROOT, check=True, capture_output=True)
        subprocess.run(['ld65', '-C', 'cfg/my_atari.cfg', base + '_h.o', base + '.o', '-o', base + '.com'], cwd=ROOT, check=True, capture_output=True)
        r = subprocess.run(['6502_simulator', '--cpu', cpu, '--config', zap[:-4] + '.json', '--verbose', '--dump-file', base + '.txt', base + '.com'], cwd=ROOT, capture_output=True, text=True, timeout=300)
        cyc = int(re.search(r'Total cycles executed: (\d+)', r.stdout).group(1))
        return os.path.getsize(base + '.com'), cyc, open(base + '.txt').read()
    except Exception:
        return None


def measure(comp: str, out: str) -> dict:
    """Totals over all tests (O1 variants) and correctness against .ref."""
    os.makedirs(out, exist_ok=True)
    tests = sorted(t for t in glob.glob(f'{ROOT}/tests/pass/*/*.zap') if os.path.exists(t[:-4] + '.json'))
    jobs = [(t, v) for t in tests for v in VARS]
    with ThreadPoolExecutor(max_workers=os.cpu_count() or 4) as ex:
        res = list(ex.map(lambda j: run_one(comp, j[0], j[1], out), jobs))
    total_b = total_c = 0
    per = {}
    bad, fail = [], []
    for (t, v), r in zip(jobs, res):
        name = os.path.basename(t)[:-4]
        if r is None:
            fail.append(f'{name}:{v}')
            continue
        total_b += r[0]
        total_c += r[1]
        per[f'{name}:{v}'] = [r[0], r[1]]
        ref = t[:-4] + '.ref'
        if os.path.exists(ref) and open(ref).read() != r[2]:
            bad.append(f'{name}:{v}')
    return {'bytes': total_b, 'cycles': total_c, 'bad_ref': bad, 'fail': fail, 'per': per}


def main():
    work = sys.argv[1]
    os.makedirs(work, exist_ok=True)
    src = open(SRC).read()
    rules = find_rules(src)
    if '--list' in sys.argv:
        for r in rules:
            print(f"{r[0]:40s} {r[1]:5s} {r[3]}")
        return
    want = [a for a in sys.argv[2:] if not a.startswith('--')]
    out_json = os.path.join(work, 'ablation.json')
    results = json.load(open(out_json)) if os.path.exists(out_json) else {}
    if 'BASELINE' not in results:
        comp = build_tree(work, 'BASELINE', src)
        results['BASELINE'] = measure(comp, os.path.join(work, 'BASELINE', 'out'))
        json.dump(results, open(out_json, 'w'))
    base = results['BASELINE']
    print(f"BASELINE bytes {base['bytes']} cycles {base['cycles']} bad {len(base['bad_ref'])} fail {len(base['fail'])}", flush=True)
    for rule in rules:
        rid = rule[0]
        if want and rid not in want:
            continue
        if rid in results:
            continue
        comp = build_tree(work, rid, disabled_source(src, rule))
        r = measure(comp, os.path.join(work, rid, 'out'))
        results[rid] = r
        json.dump(results, open(out_json, 'w'))
        shutil.rmtree(os.path.join(work, rid, 'out'), ignore_errors=True)
        print(f"{rid:40s} dB {r['bytes'] - base['bytes']:+6d} dC {r['cycles'] - base['cycles']:+7d} "
              f"bad {len(r['bad_ref'])} fail {len(r['fail'])}  {rule[3][:60]}", flush=True)


if __name__ == '__main__':
    main()
