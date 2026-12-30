#!/usr/bin/env python3
"""Do the examples in the documentation work?

Every ```zap block of the *.md files is compiled (65C02 and 6502 -O1) and assembled; ```zap-syntax
blocks (forms with placeholders) are not.  Blocks that are only a part of a program are completed: statements are put into main(), undefined
names get a declaration that fits their use.  Every `zapc` / `compiler.py` command line is
checked for unknown options and every "file.zap" example block that mentions ERROR must be
rejected.  Local links must lead to an existing file and heading.
usage: check_docs.py [-v] [file.md ...]      -v prints the completed source of failing blocks
"""
import concurrent.futures as cf, glob, os, re, subprocess, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OPTIONS = {'-6502': 0, '-O1': 0, '--module': 0, '--version': 0, '--keep-globals': 0, '-o': 1, '-D': 1, '-I': 1, '-cfg': 1, '-ZPSTART': 1, '-SEGZ': 1, '-SEGB': 1, '-SEGC': 1}
TOP = re.compile(r'^\s*(proc|func|struct|union|enum|constructor)\b', re.I)
OPEN = re.compile(r'^\s*(proc|func|struct|union|enum|constructor|if|while|for|switch|asm)\b', re.I)
DECL = re.compile(r'^\s*((const|static|volatile|port)\s+)*(byte|word|long|[A-Z][A-Za-z0-9_]*)\s*\^*\s*[A-Za-z_]\w*\s*(\[|=|@|;|,|#|$)', re.I)
STMT = re.compile(r'^\s*(return|break|continue|if|while|for|repeat|switch|until|else|end)\b', re.I)
# A comment that says that its code is wrong: it begins with such a word, or it contains ERROR, error:, ❌ or ✗ ("read-only field
# (write is a compile error)" describes a correct declaration)
BAD = re.compile(r'^;\s*(?i:error|invalid|wrong|not allowed|illegal|not supported|rejected|forbidden|fails?)\b|\bERROR\b|(?i:error):|❌|✗')


def split(src):
    """(top-level parts, declarations, statements) of a fragment."""
    top, decl, stm, depth, cur, instm = [], [], [], 0, None, 0
    for ln in src.split('\n'):
        code = re.sub(r'(;|//).*', '', ln)
        if cur is not None:
            cur.append(ln)
            if OPEN.match(code):
                depth += 1
            if re.match(r'^\s*end\b', code, re.I):
                depth -= 1
                if depth == 0:
                    top.append('\n'.join(cur))
                    cur = None
        elif not instm and TOP.match(code):
            cur, depth = [ln], 1
        elif not instm and code.strip().startswith('.'):
            top.append(ln)
        elif not instm and DECL.match(code) and not STMT.match(code):
            decl.append(ln)
        else:
            stm.append(ln)
            if re.match(r'^\s*(if|while|for|switch|asm|repeat)\b', code, re.I):
                instm += 1
            elif re.match(r'^\s*(end|until)\b', code, re.I):
                instm = max(0, instm - 1)
    if cur is not None:
        top.append('\n'.join(cur))
    return top, decl, stm


def compile_src(src, flags):
    """Error text or None; compiles and assembles."""
    with tempfile.TemporaryDirectory() as d:
        z = os.path.join(d, 'doc.zap')
        open(z, 'w').write(src)
        r = subprocess.run(['python3', os.path.join(ROOT, 'compiler.py'), '-I', os.path.join(ROOT, 'lib'), '-I', ROOT, '-D', 'ATARI', *flags, z, '-o', z + '.s'],
                           capture_output=True, text=True, cwd=ROOT)
        if r.returncode:
            m = re.search(r'doc\.zap:(\d+:\d+: error: .*)', r.stdout + r.stderr) or re.search(r'(error: .*)', r.stdout + r.stderr)
            return m.group(1) if m else (r.stdout + r.stderr)[-200:]
        if '--module' in flags:
            return None         # a module has no main(), it cannot be assembled alone
        cpu = '6502' if '-6502' in flags else '65c02'
        r = subprocess.run(['ca65', '-I', os.path.join(ROOT, 'lib'), '-t', 'none', '--cpu', cpu, z + '.s', '-o', z + '.o'], capture_output=True, text=True)
        return 'CA65: ' + r.stderr.strip().split('\n')[0].split(': ', 1)[-1] if r.returncode else None


KNOWN = {}      # (file, struct name) -> [(line, definition)]: structs defined in the blocks of a file


def struct_for(name, src, where=None):
    """The last definition before the block, else a struct with every field that it accesses."""
    for line, text in reversed(KNOWN.get((where[0], name.upper()), []) if where else []):
        if line < where[1]:
            need = [x for x in re.findall(r'^\s*([A-Z]\w*)\s+\w+', text, re.M) if (where[0], x.upper()) in KNOWN and x.upper() != name.upper()]
            return '\n'.join([struct_for(x, src, where) for x in dict.fromkeys(need)] + [text])
    fields = []
    for f, arrow in re.findall(r'[\w\])^]\s*\.\s*([A-Za-z_]\w*)(\s*\^)?', re.sub(r';.*', '', src)):
        if f.lower() not in [x[0].lower() for x in fields]:
            fields.append((f, arrow))
    return f"struct {name}\n" + '\n'.join(f"byte {'^' if a else ''}{f}" for f, a in fields or [('x', ''), ('y', '')]) + "\nend"


def guess(name, src):
    """Declaration for an undefined name according to its use."""
    n = re.escape(name)
    src = re.sub(r';.*', '', src)
    if re.search(rf'\b{n}\s*(\[[^\]]*\]\s*)?\^?\s*\.\s*[A-Za-z]', src, re.I):
        arr, ptr = re.search(rf'\b{n}\s*\[', src, re.I), re.search(rf'\b{n}\s*\^', src, re.I)
        return struct_for('DOC_' + name, src) + f"\nDOC_{name} {'^' if ptr else ''}{name}{'[20]' if arr else ''}"
    if re.search(rf'\b{n}\s*\[', src, re.I):
        dims = re.findall(rf'\b{n}\s*((?:\[[^\]]*\])+)', src, re.I)
        k = max(x.count('[') for x in dims)
        return f"byte {name}{'[20]' * k}"
    if re.search(rf'\b{n}\s*\^|@{n}\b.*\^', src, re.I) and re.search(rf'\b{n}\s*\^', src, re.I):
        return f"byte ^{name}"
    return f"byte {name}"


def attempts(src):
    """Ways to complete the block."""
    top, decl, stm = split(src)
    if re.search(r'^\s*proc\s+main\b|^\s*\.module\b', src, re.I | re.M):
        yield src
        return
    yield src + '\nproc main()\nend\n'
    body = '\n'.join(stm)
    yield '\n'.join(top + decl) + '\nproc main()\n' + body + '\nend\n'
    yield '\n'.join(top) + '\nproc main()\n' + '\n'.join(decl) + '\n' + body + '\nend\n'
    yield '\n'.join(top + decl) + '\nfunc word docf()\n' + body + '\nreturn 0\nend\nproc main()\nword docx = docf()\nend\n'
    yield src


def unique_structs(text):
    """The completed declarations without a second definition of the same struct."""
    seen = set()

    def first(m):
        """The definition, or nothing when the struct was defined before."""
        name = m.group(1).upper()
        if name in seen:
            return ''
        seen.add(name)
        return m.group(0)
    return re.sub(r'(?ms)^[ \t]*(?:port\s+)?(?:struct|union)\s+(\w+)\b.*?^[ \t]*end\b[^\n]*\n?', first, text)


def check(block):
    """(status, message, source)."""
    src = block[2]
    results = []
    plain = None        # first error of the unchanged block
    for s in attempts(src):
        extra = []
        for _ in range(25):
            full = unique_structs('\n'.join(extra) + ('\n' if extra else '')) + s
            if re.search(r'^\s*\.module', s, re.I | re.M):
                full = s
            err = compile_src(full, ['--module'] if re.search(r'^\s*\.module', s, re.I | re.M) else [])
            if err is None:
                err = compile_src(full, ['-6502', '-O1'] + (['--module'] if re.search(r'^\s*\.module', s, re.I | re.M) else []))
                if err is None:
                    return 'ok', plain, full, bool(extra)
                err = '6502: ' + err
            plain = plain or err
            m = re.search(r"Undefined variable '(\w+)'", err)
            p = re.search(r"Undefined (?:procedure|function) '(\w+)'", err)
            t = re.search(r"Unknown type '(\w+)'|unknown struct type '(\w+)'", err, re.I)
            dup = re.match(r"(\d+):\d+: error: (?:Variable '(\w+)' already defined|Duplicate local '(\w+)')", err)
            if dup and not err.startswith('6502'):
                # alternatives in one block: only the first declaration is used
                name, seen, lines = dup.group(2) or dup.group(3), 0, s.split('\n')
                for k, ln in enumerate(lines):
                    if DECL.match(re.sub(r';.*', '', ln)) and re.search(rf'\b{name}\b\s*([=\[@#;,]|$)', ln, re.I):
                        seen += 1
                        if seen == 2:
                            lines[k] = ';' + ln
                if seen > 1:
                    s = '\n'.join(lines)
                    continue
            new = None
            # a struct type that is declared elsewhere in the document is not known to the parser
            unknown = [x for x in re.findall(r'^\s*(?:const\s+)?([A-Z]\w*)\s+\^?\s*[A-Za-z_]\w*\s*(?:[=\[@,;]|$)', s, re.M)
                       + re.findall(r'\bfunc\s+([A-Z]\w*)\s+\w+\s*\(', s, re.I) + re.findall(r'[(,]\s*([A-Z]\w*)\s*\^?\s*[a-z]\w*\s*(?=[,)=])', s)
                       if x.upper() not in ('BYTE', 'WORD', 'LONG', 'IF', 'WHILE', 'RETURN', 'ENUM', 'STRUCT', 'UNION', 'PROC', 'FUNC', 'CONST', 'CASE')
                       and not re.search(rf'\b(struct|union)\s+{x}\b', full, re.I)]
            if unknown and re.search(r'Expected', err) and struct_for(unknown[0], s, block) not in extra:
                new = struct_for(unknown[0], s, block)
            elif t:
                new = struct_for(t.group(1) or t.group(2), s, block)
            elif m:
                new = guess(m.group(1), s)
            elif p:
                call = re.search(rf'\b{p.group(1)}\s*\(([^()]*(?:\([^()]*\))?[^()]*)\)', s, re.I)
                args = [a for a in call.group(1).split(',') if a.strip()] if call else []
                params = ', '.join(f'word zp{i}' for i in range(len(args)))
                kind = re.search(rf"^\s*([A-Z]\w*)\s+\w+\s*=\s*(?i:{p.group(1)})\s*\(", s, re.M)        # Point p = make_point(1, 2)
                if kind and kind.group(1).upper() not in ('BYTE', 'WORD', 'LONG'):
                    new = f"func {kind.group(1)} {p.group(1)}({params})\n{kind.group(1)} docs\nreturn docs\nend"
                else:
                    new = f"func byte {p.group(1)}({params})\nreturn 1\nend"
            if new is None or new in extra:
                break
            extra.append(new)
        results.append((err, full))
    if any('File not found' in r[0] for r in results):
        return 'file', results[0][0], full, False       # includes a file that exists only in the text
    err, full = min(results, key=lambda r: ('Expected' in r[0], r[0]))
    return 'fail', err, full, False


def check_comment(job):
    """`; statement   ; ERROR: ...`: the line without the first `;` must be rejected."""
    path, line, src, k = job
    lines = src.split('\n')
    lines[k] = re.sub(r'^(\s*);\s?', r'\1', lines[k])
    st = check((path, line, '\n'.join(lines)))
    return path, line + k, lines[k].strip(), st[0], st[1]


def commented_errors(block):
    """Jobs for check_comment."""
    path, line, src = block
    return [(path, line, src, k) for k, ln in enumerate(src.split('\n')) if re.match(r'^\s*;\s*[^;]*\w[^;]*;.*(ERROR|❌|not allowed|invalid)', ln, re.I)]


def blocks(path):
    """(path, line, source) of the ```zap blocks."""
    out, cur, start = [], None, 0
    for i, ln in enumerate(open(path, encoding='utf-8').read().split('\n'), 1):
        if cur is None and re.match(r'^\s*```\s*zap\s*$', ln, re.I):       # not ```zap-syntax
            cur, start = [], i + 1
        elif cur is not None and re.match(r'^\s*```', ln):
            out.append((path, start, '\n'.join(cur)))
            cur = None
        elif cur is not None:
            cur.append(ln)
    return out


def command_lines(path):
    """Problems of the compiler command lines in a file."""
    out = []
    for i, ln in enumerate(open(path, encoding='utf-8').read().split('\n'), 1):
        for m in re.finditer(r'(?:\bzapc|compiler\.py)((?:\s+[^\s`|>&#;]+)+)', ln):
            args, k = m.group(1).split(), 0
            while k < len(args):
                a = args[k].rstrip('.,)')
                if a.startswith('-') and a.split('=')[0] not in OPTIONS:
                    out.append((i, f"unknown option {a}: {ln.strip()[:100]}"))
                k += 1 + OPTIONS.get(a.split('=')[0], 0)
    return out


def anchors(path):
    """Ids of the headings of a Markdown file, as kramdown's GFM parser (the website) makes them."""
    ids, count, inb = set(), {}, False
    for ln in open(path, encoding='utf-8').read().split('\n'):
        if re.match(r'^\s*```', ln):
            inb = not inb
        m = None if inb else re.match(r'^(#{1,6})\s+(.*?)\s*#*\s*$', ln)
        if m:
            t = re.sub(r'[ \t]', '-', re.sub(r'[^\w\- \t\ufe0f]', '', m.group(2).lower()))
            count[t] = count.get(t, 0) + 1
            ids.add(t if count[t] == 1 else f'{t}-{count[t] - 1}')
    return ids


def broken_links(path):
    """(line, link) of the local links of a file whose file or heading does not exist."""
    out, inb = [], False
    for i, ln in enumerate(open(path, encoding='utf-8').read().split('\n'), 1):
        if re.match(r'^\s*```', ln):
            inb = not inb
            continue
        for target in [] if inb else re.findall(r'\]\(([^)\s]+)\)', re.sub(r'`[^`]*`', '', ln)):
            if re.match(r'[a-z]+:', target):
                continue                        # https:, mailto:
            file, _, anchor = target.partition('#')
            dest = os.path.normpath(os.path.join(os.path.dirname(path), file)) if file else path
            if dest.endswith('.html') and not os.path.exists(dest):
                dest = dest[:-5] + '.md'        # a link to a page of the website
            if not os.path.exists(dest) or (anchor and dest.endswith('.md') and anchor not in anchors(dest)):
                out.append((i, target))
    return out


def liquid_tags(path):
    """(line, text) of what the website (Jekyll) takes for its own tags: {{ and {% outside of {% raw %} … {% endraw %}.  One that is not closed
    stops the build of all pages."""
    out, raw = [], False
    for i, ln in enumerate(open(path, encoding='utf-8').read().split('\n'), 1):
        for tag in re.findall(r'\{%-?\s*(?:end)?raw\s*-?%\}|\{\{.*|\{%.*', ln):
            if re.fullmatch(r'\{%-?\s*(?:end)?raw\s*-?%\}', tag):
                raw = 'endraw' not in tag
            elif not raw:
                out.append((i, tag[:40]))
    return out


def main():
    files = [a for a in sys.argv[1:] if not a.startswith('-')] or sorted(
        glob.glob(ROOT + '/*.md') + glob.glob(ROOT + '/docs/*.md') + glob.glob(ROOT + '/lib/*.md') + glob.glob(ROOT + '/IDE_Integration/*/*.md') + glob.glob(ROOT + '/examples/**/*.md', recursive=True))
    files = [f for f in files if os.path.basename(f) not in ('PROGRESS.md', 'ToDo.md', 'CHANGELOG.md')]
    todo = [b for f in files for b in blocks(f) if '│' not in b[2]]       # │ = cursor position
    for path, line, src in todo:
        for m in re.finditer(r'^[ \t]*(?:port\s+)?(?:struct|union)\s+(\w+).*?^[ \t]*end\b', src, re.M | re.S | re.I):
            KNOWN.setdefault((path, m.group(1).upper()), []).append((line, m.group(0)))
    with cf.ThreadPoolExecutor(os.cpu_count()) as ex:
        res = list(ex.map(check, todo))
    count = {'ok': 0, 'includes a fictitious file': 0, 'completed': 0, 'rejected as documented': 0, 'FAIL': 0, 'ACCEPTED although documented as error': 0}
    for (path, line, src), (st, err, full, extra) in zip(todo, res):
        rel = os.path.relpath(path, ROOT)
        # code (not a comment) with a remark that it is wrong
        bad = any(BAD.search(c) for c in re.findall(r'^[^;\n]*[^\s;][^;\n]*(;.*)', src, re.M))
        if st == 'ok':
            count['completed' if extra else 'ok'] += 1
            if bad and err:
                count['rejected as documented'] += 1
                print(f"rejected {rel}:{line}: {err[:140]}")
            elif bad:
                count['ACCEPTED although documented as error'] += 1
                print(f"ACCEPTED {rel}:{line}: {'; '.join(re.findall(r';.*', src))[:150]}")
        elif st == 'file':
            count['includes a fictitious file'] += 1
        elif bad:
            count['rejected as documented'] += 1
            print(f"rejected {rel}:{line}: {err[:140]}")
        else:
            count['FAIL'] += 1
            print(f"FAIL     {rel}:{line}: {err[:140]}")
            if '-v' in sys.argv:
                print('\n'.join('      | ' + x for x in full.split('\n')))
    with cf.ThreadPoolExecutor(os.cpu_count()) as ex:
        commented = list(ex.map(check_comment, [j for b in todo for j in commented_errors(b)]))
    for path, line, text, st, err in commented:
        print(f"{'rejected ' if st != 'ok' or err else 'ACCEPTED '}{os.path.relpath(path, ROOT)}:{line}: {text[:90]}  => {(err or '')[:90]}")
    problems = count['FAIL']
    for f in files:
        for line, msg in command_lines(f):
            print(f"COMMAND  {os.path.relpath(f, ROOT)}:{line}: {msg}")
            problems += 1
        for line, link in broken_links(f):
            print(f"LINK     {os.path.relpath(f, ROOT)}:{line}: no such file or heading: {link}")
            problems += 1
        for line, tag in liquid_tags(f) if os.path.basename(os.path.dirname(os.path.abspath(f))) == 'docs' else []:
            print(f"LIQUID   {os.path.relpath(f, ROOT)}:{line}: a tag for the website, write '{{ {{' or use a raw block: {tag}")
            problems += 1
    print(len(todo), 'blocks:', count)
    if problems:
        sys.exit(1)


if __name__ == '__main__':
    main()
