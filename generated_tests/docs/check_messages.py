#!/usr/bin/env python3
"""Compare docs/ERROR_MESSAGES.md with the messages in the compiler sources.

Prints the documented messages whose fixed text does not occur in any *.py file, and with
--missing the messages of the compiler that the document does not mention.
"""
import ast, glob, os, re, sys
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
doc = open(ROOT + '/docs/ERROR_MESSAGES.md', encoding='utf-8').read()

texts = {}      # message -> file:line
for f in glob.glob(ROOT + '/*.py'):
    for node in ast.walk(ast.parse(open(f, encoding='utf-8-sig').read())):
        if isinstance(node, (ast.Call, ast.Assign)):
            args = node.args if isinstance(node, ast.Call) else [node.value]
            name = getattr(getattr(node, 'func', None), 'attr', getattr(getattr(node, 'func', None), 'id', '')) if isinstance(node, ast.Call) else 'msg'
            if not re.search(r'error|warn|msg', name, re.I):
                continue
            for a in args:
                s = ''.join(v.value if isinstance(v, ast.Constant) else '\0' for v in a.values) if isinstance(a, ast.JoinedStr) else a.value if isinstance(a, ast.Constant) and isinstance(a.value, str) else None
                if s and len(s) > 8 and ' ' in s:
                    texts[s] = f"{os.path.basename(f)}:{node.lineno}"
documented = re.findall(r'^(?:error|warning): (.*)$', doc, re.M)


def matches(doc_msg, source):
    """All longer fixed parts of the source text occur in the documented message and make up
    a good part of it."""
    parts = [p.strip().lower() for p in re.split('\0', re.sub(r"'", '\0', source)) if len(p.strip()) > 3]
    return bool(parts) and all(p in doc_msg.lower() for p in parts) and sum(map(len, parts)) > 0.3 * len(doc_msg)


for m in documented:
    if not any(matches(m, s) for s in texts):
        print('NOT IN THE COMPILER:', m)
if '--missing' in sys.argv:
    for s, where in sorted(texts.items(), key=lambda x: x[1]):
        if not any(matches(m, s) for m in documented):
            print(f"{where:28s} {s.replace(chr(0), '…')[:150]}")
