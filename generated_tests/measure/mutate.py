"""Sensitivity of the test suite: one fault per mutant, run in-process with a fork for every compilation.
usage: mutate.py COUNT SEED JOBS OUT.json       (COUNT 0: control run without a fault)"""
import ast, collections, glob, importlib.util, json, multiprocessing as mp, os, random, re, runpy, shlex, signal, sqlite3, subprocess, sys, tempfile, time
SP = os.path.dirname(os.path.abspath(__file__)); BASE = SP + '/base'; SIM = '/home/dusan/src/6502_cmd_line_simulator'
sys.dont_write_bytecode = True
sys.path.insert(0, BASE)
V = ('', '-6502', '-O1', '-6502 -O1')
SKIP = {'ast_nodes.py', 'version.py', 'token_types.py', 'sema_types.py'}
def flags_of(b): return shlex.split(open(b + '.flags').read().splitlines()[0]) if os.path.exists(b + '.flags') else []
TESTS = {}
for p in sorted(glob.glob(BASE + '/tests/pass/*/*.zap') + glob.glob(BASE + '/tests/fail/*/*.zap')):
    p = os.path.relpath(p, BASE); kind = p.split('/')[1]
    TESTS.setdefault(f"{kind}:{p.split('/')[2]}", []).append((kind, p, p[:-4]))

# ---- mutations
CMP = {ast.Eq: ast.NotEq, ast.NotEq: ast.Eq, ast.Lt: ast.LtE, ast.LtE: ast.Lt, ast.Gt: ast.GtE, ast.GtE: ast.Gt, ast.Is: ast.IsNot, ast.IsNot: ast.Is, ast.In: ast.NotIn, ast.NotIn: ast.In}
def sites(tree):
    """(line, description, function that changes the tree)"""
    out = []
    for n in ast.walk(tree):
        for f, value in ast.iter_fields(n):
            if isinstance(value, list) and f in ('body', 'orelse') and not isinstance(n, (ast.Module, ast.ClassDef, ast.Lambda, ast.IfExp)):
                for i, s in enumerate(value):
                    if isinstance(s, ast.Expr) and isinstance(s.value, ast.Call) or isinstance(s, (ast.AugAssign,)):
                        out.append((s.lineno, 'delete statement', lambda v=value, i=i, s=s: v.__setitem__(i, ast.copy_location(ast.Pass(), s))))
                    if isinstance(s, (ast.Return, ast.Continue, ast.Break)) and isinstance(n, ast.If) and len(value) == 1:
                        out.append((s.lineno, f'delete {type(s).__name__.lower()}', lambda v=value, i=i, s=s: v.__setitem__(i, ast.copy_location(ast.Pass(), s))))
        if isinstance(n, ast.Compare) and type(n.ops[0]) in CMP:
            out.append((n.lineno, f'{type(n.ops[0]).__name__}->{CMP[type(n.ops[0])].__name__}', lambda n=n: n.ops.__setitem__(0, CMP[type(n.ops[0])]())))
        elif isinstance(n, ast.BoolOp):
            for i in range(len(n.values)):
                out.append((n.values[i].lineno, f'drop operand {i} of {type(n.op).__name__}', lambda n=n, i=i: setattr(n, 'values', (n.values[:i] + n.values[i + 1:]) * (2 if len(n.values) == 2 else 1))))
        elif isinstance(n, (ast.If, ast.While)) :
            out.append((n.test.lineno, 'negate condition', lambda n=n: setattr(n, 'test', ast.copy_location(ast.UnaryOp(ast.Not(), n.test), n.test))))
        elif isinstance(n, ast.BinOp) and isinstance(n.op, (ast.Add, ast.Sub)) and not any(isinstance(x, (ast.JoinedStr, ast.List)) or isinstance(x, ast.Constant) and isinstance(x.value, str) for x in (n.left, n.right)):
            out.append((n.lineno, 'swap + -', lambda n=n: setattr(n, 'op', ast.Sub() if isinstance(n.op, ast.Add) else ast.Add())))
        elif isinstance(n, ast.Constant) and type(n.value) is int:
            out.append((n.lineno, f'{n.value}->{n.value + 1}', lambda n=n: setattr(n, 'value', n.value + 1)))
        elif isinstance(n, ast.Constant) and type(n.value) is bool:
            out.append((n.lineno, f'{n.value}->{not n.value}', lambda n=n: setattr(n, 'value', not n.value)))
    return sorted(out, key=lambda s: (s[0], s[1]))
FILES = sorted(os.path.basename(p) for p in glob.glob(BASE + '/*.py') if os.path.basename(p) not in SKIP)

# ---- compile / run in forks
def child(fn, limit=25):
    """Run fn in a fork with captured output: (status, text, seconds)"""
    with tempfile.TemporaryFile() as t:
        pid = os.fork()
        if pid == 0:
            code = 98                       # an error of this tool
            try:
                os.dup2(t.fileno(), 1); os.dup2(t.fileno(), 2); signal.alarm(int(limit))
                sys.stdout = open(1, 'w', closefd=False, encoding='utf-8'); sys.stderr = open(2, 'w', closefd=False, encoding='utf-8')
                code = 0
                try: fn()
                except SystemExit as e: code = e.code if isinstance(e.code, int) else 0 if e.code is None else 1
                except BaseException as e: print('CRASH', type(e).__name__, e); code = 99
                sys.stdout.flush(); sys.stderr.flush()
            finally: os._exit(code)
        st = os.waitpid(pid, 0)[1]
        t.seek(0); st = os.waitstatus_to_exitcode(st)
        if st == 98: raise RuntimeError('fork: ' + t.read().decode('utf-8', 'replace')[-300:])
        return st, t.read().decode('utf-8', 'replace')
def compile_(code, args, limit=25):
    def go():
        sys.argv = ['compiler.py', *args]
        exec(code, {'__name__': '__main__', '__file__': 'compiler.py'})
    return child(go, limit)
def clean(s): return re.sub(r'(?m)^; .*(Command|compiler\.py|Generated|Date).*$', '', s)
def behave(kind, src, b, v, out):
    """None: as expected, else what is wrong (out.s was compiled)"""
    cpu = '6502' if '-6502' in v else '65c02'
    r = subprocess.run(['ca65', '-I', 'lib', '-I', os.path.dirname(src), '--bin-include-dir', os.path.dirname(src), '-t', 'none', '--cpu', cpu, '-g', out + '.s', '-o', out + '.o'], capture_output=True)
    if r.returncode: return 'ca65'
    hdr = SP + '/mut/exehdr_' + cpu + '.o'
    r = subprocess.run(['ld65', '-C', 'cfg/my_atari.cfg', hdr, out + '.o', '-o', out + '.com'], capture_output=True)
    if r.returncode: return 'ld65'
    if os.path.exists(out + '.txt'): os.unlink(out + '.txt')
    def go():
        sys.argv = ['sim', '--cpu', cpu, '--config', b + '.json', '--dump-file', out + '.txt', out + '.com']
        import simulator; simulator.main()
    st, text = child(go, 60)
    if st: return 'sim'
    if open(out + '.txt').read() != open(b + '.ref').read(): return 'dump'
    if os.path.exists(b + '.expect') and RT.check_expectations(RT.Path(b + '.expect'), open(out + '.s', encoding='utf-8').read(), RT.variant_name(v).lstrip('_')): return 'expect'
    return None
def judge(kind, src, b, v, out, st, text, ref):
    """(what is wrong or None, generated code differs from the reference)"""
    if kind == 'fail':
        if st == 0: return 'fail test accepted', False
        want = '\n'.join(l for l in open(b + '.err', encoding='utf-8').read().splitlines() if l)
        got = re.sub(r'^.*\.zap(?:lib)?:(?=[0-9])', '', text, flags=re.M)
        return (None if got.startswith(want) else 'message'), False
    if st: return ('compile error' if st == 1 else f'compile crash/timeout {st}'), False
    code = clean(open(out + '.s', encoding='utf-8').read())
    if ref and os.path.exists(ref) and code == open(ref, encoding='utf-8').read(): return None, False
    if ref and not os.path.exists(ref): open(ref, 'w', encoding='utf-8').write(code)
    return behave(kind, src, b, v, out), True
def ref_name(kind, b, v): return f"{SP}/mut/ref2/{kind}_{os.path.basename(os.path.dirname(b))}_{os.path.basename(b)}{v.replace(' ', '_')}"
def worker_setup():
    global RT
    os.chdir(BASE); sys.path.insert(0, SIM)
    import simulator                                                    # noqa: F401
    spec = importlib.util.spec_from_file_location('rt', BASE + '/tests/run_tests.py'); RT = importlib.util.module_from_spec(spec); sys.modules['rt'] = RT; spec.loader.exec_module(RT)
    for c in ('6502', '65c02'):
        if not os.path.exists(f'{SP}/mut/exehdr_{c}.o'): subprocess.run(['ca65', '-I', 'lib', '-t', 'none', '--cpu', c, '-g', 'lib/atari/exehdr.s', '-o', f'{SP}/mut/exehdr_{c}.o'], check=True)

def baseline(job):
    """One test and variant without a fault: (reference, verdict, seconds of the compilation)"""
    kind, src, b, v = job; worker_setup(); out = f"{SP}/mut/b{os.getpid()}"; ref = ref_name(kind, b, v); t = time.time()
    code = compile(open('compiler.py', encoding='utf-8').read(), 'compiler.py', 'exec')
    st, text = compile_(code, [*v.split(), *flags_of(b), src, '-o', out + '.s'], 300); sec = time.time() - t
    return ref, judge(kind, src, b, v, out, st, text, ref)[0] or 'ok', sec

SECONDS = json.load(open(SP + '/mut/seconds.json')) if os.path.exists(SP + '/mut/seconds.json') else {}
def mutant(job):
    n, file, index, tests = job; worker_setup(); t0 = time.time()
    tree = ast.parse(open(file, encoding='utf-8-sig').read()); s = (0, 'no change') if index < 0 else sites(tree)[index]; index < 0 or s[2](); ast.fix_missing_locations(tree)
    try: code = compile(tree, file, 'exec')
    except Exception: return dict(n=n, file=file, line=s[0], what=s[1], result='invalid')
    res = dict(n=n, file=file, line=s[0], what=s[1], tests=len(tests), asm=0, ran=0)
    if not tests: return {**res, 'result': 'not covered'}
    mod = file[:-3]; main = compile(open('compiler.py', encoding='utf-8').read(), 'compiler.py', 'exec')
    def load():
        import types
        if file != 'compiler.py':
            m = types.ModuleType(mod); m.__file__ = BASE + '/' + file; sys.modules[mod] = m
            exec(code, m.__dict__)
    try: load()
    except BaseException as e: return {**res, 'result': 'killed', 'by': 'import ' + type(e).__name__}
    if file == 'compiler.py': main = code
    try: import compiler_pipeline, module_system                          # noqa: F401  (loaded once, then forked)
    except BaseException as e: return {**res, 'result': 'killed', 'by': 'import ' + type(e).__name__}
    out = f"{SP}/mut/m{os.getpid()}"
    for kind, src, b in tests:
        for v in V:
            res['ran'] += 1
            ref = ref_name(kind, b, v)
            st, text = compile_(main, [*v.split(), *flags_of(b), src, '-o', out + '.s'], max(25, 6 * SECONDS.get(ref, 4)))
            by, changed = judge(kind, src, b, v, out, st, text, ref); res['asm'] += changed
            if by: return {**res, 'result': 'killed', 'by': by, 'test': os.path.basename(os.path.dirname(b)), 'variant': v, 'sec': round(time.time() - t0, 1)}
    return {**res, 'result': 'survived, code changed' if res['asm'] else 'survived, code the same', 'sec': round(time.time() - t0, 1)}

def safe(job):
    try: return mutant(job)
    except Exception as e: return dict(n=job[0], file=job[1], line=0, what='', result='tool error', by=f'{type(e).__name__}: {e}')
def main():
    count, seed, jobs, outfile = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
    os.chdir(BASE); ctx = mp.get_context('fork'); os.makedirs(SP + '/mut/ref2', exist_ok=True)
    if not count:
        worker_setup()
        with ctx.Pool(jobs, maxtasksperchild=1) as pool:
            r = pool.map(baseline, [(k, s, b, v) for l in TESTS.values() for k, s, b in l for v in V], 4)
        json.dump({x[0]: x[2] for x in r}, open(SP + '/mut/seconds.json', 'w')); bad = [x for x in r if x[1] != 'ok']
        print(len(r), collections.Counter(x[1] for x in r).most_common(12)); print(*bad[:20], sep='\n')
        print('slowest', *[(round(x[2], 1), os.path.basename(x[0])) for x in sorted(r, key=lambda x: -x[2])[:12]], sep='\n  '); sys.exit(bool(bad))
    db = sqlite3.connect(SP + '/cov_all'); cover = collections.defaultdict(lambda: collections.defaultdict(set))
    for path, context, arc0, arc1 in db.execute('select file.path, context.context, fromno, tono from arc join file on file.id = file_id join context on context.id = context_id'):
        for l in (arc0, arc1):
            if l > 0: cover[os.path.basename(path)][l].add(context)
    rnd = random.Random(seed); pool_ = []
    for f in FILES:
        t = ast.parse(open(f, encoding='utf-8-sig').read()); pool_ += [(f, i, s[0]) for i, s in enumerate(sites(t))]
    print('possible mutants', len(pool_)); tasks = []
    # line of a multi-line statement: coverage reports its first line
    starts = {f: sorted({n.lineno for n in ast.walk(ast.parse(open(f, encoding='utf-8-sig').read())) if isinstance(n, ast.stmt)}) for f in FILES}
    import bisect
    for n, (f, i, line) in enumerate(rnd.sample(pool_, count)):
        c = cover[f].get(line) or cover[f].get(starts[f][bisect.bisect_right(starts[f], line) - 1]) or set()
        names = sorted(sorted(c), key=lambda x: sum(SECONDS.get(ref_name(k, b, v), 0) for k, _, b in TESTS.get(x, []) for v in V)); tasks.append((n, f, i, [x for name in names for x in TESTS.get(name, [])]))
    tasks.insert(0, (-1, 'sema.py', -1, [x for l in TESTS.values() for x in l]))      # nothing changed: must survive with the same code
    res = []
    with ctx.Pool(jobs, maxtasksperchild=1) as pool:
        for r in pool.imap_unordered(safe, tasks, 1):
            res.append(r); json.dump(res, open(outfile, 'w'), indent=1)
            if len(res) % 50 == 0: print(len(res), dict(collections.Counter(x['result'] for x in res)), flush=True)
    print(collections.Counter(x['result'] for x in res))
if __name__ == '__main__': main()
