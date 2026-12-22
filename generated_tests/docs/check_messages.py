#!/usr/bin/env python3
"""Compare docs/ERROR_MESSAGES.md with the messages in the compiler sources.

Prints the documented messages whose fixed text does not occur in any *.py file, and with
--missing the messages of the compiler that the document does not mention. Ends with status 1
when a documented message is not found: a message counts as found when a case of tests/cases
expects it word for word, when the fixed parts of a text of the sources occur in it, or when it
is a text of the sources with other values in the places of the values.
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
            if not re.search(r'error|warn|msg|print', name, re.I):
                continue
            for a in [b for a in args for b in ([a.body, a.orelse] if isinstance(a, ast.IfExp) else [a])]:
                s = ''.join(str(v.value) if isinstance(v, ast.Constant) else '\0' for v in a.values) if isinstance(a, ast.JoinedStr) else a.value if isinstance(a, ast.Constant) and isinstance(a.value, str) else None
                if s and len(s) > 8 and ' ' in s:
                    texts[re.sub(r'^.*?\b(?:error|warning): ', '', s)] = f"{os.path.basename(f)}:{node.lineno}"
documented = re.findall(r'^(?:error|warning): (.*)$', doc, re.M)


def matches(doc_msg, source):
    """All longer fixed parts of the source text occur in the documented message and make up
    a good part of it."""
    parts = [p.strip().lower() for p in re.split('\0', re.sub(r"'", '\0', source)) if len(p.strip()) > 3]
    return bool(parts) and all(p in doc_msg.lower() for p in parts) and sum(map(len, parts)) > 0.3 * len(doc_msg)


# The same text with other values in the places of the values (at least 10 fixed characters).
def fits(doc_msg, source):
    """The documented message is the source text with values in the places of its \\0."""
    fixed = source.replace('\0', '')
    if len(fixed) < 10:
        return False
    return re.fullmatch('.*'.join(map(re.escape, source.split('\0'))), doc_msg) is not None


expected = set()
for case_file in glob.glob(ROOT + '/tests/cases/*.zap'):
    for line in open(case_file, encoding='utf-8'):
        hit = re.match(r';; (?:error|warning)(?: \d+:\d+:)? (.*)$', line.rstrip('\n'))
        if hit:
            expected.add(hit.group(1))
not_found = [m for m in documented
             if m not in expected and not any(matches(m, s) or fits(m, s) for s in texts)]
for m in not_found:
    print('NOT IN THE COMPILER:', m)
if '--missing' in sys.argv:
    for s, where in sorted(texts.items(), key=lambda x: x[1]):
        if not any(matches(m, s) for m in documented):
            print(f"{where:28s} {s.replace(chr(0), '…')[:150]}")
if not_found:
    sys.exit(1)
