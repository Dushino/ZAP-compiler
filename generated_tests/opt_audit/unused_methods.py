#!/usr/bin/env python3
"""List functions / methods of the compiler whose name is mentioned nowhere else."""
import ast, glob, os, re
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
src = {f: open(f, encoding='utf-8-sig').read() for f in glob.glob(ROOT + '/*.py')}
words = {}
for t in src.values():
    for w in re.findall(r'\w+', t):
        words[w] = words.get(w, 0) + 1
for f, t in sorted(src.items()):
    for n in ast.walk(ast.parse(t)):
        if isinstance(n, ast.FunctionDef) and words[n.name] == 1 and not n.name.startswith('__'):
            print(f"{os.path.basename(f)}:{n.lineno} {n.name} ({n.end_lineno - n.lineno + 1} lines)")
