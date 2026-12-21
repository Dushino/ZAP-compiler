#!/usr/bin/env python3
"""Every directive in every form: upper and lower case, tabs, comments behind it, in comments, strings, procedures and
ASM blocks, wrong use, and as the name of an enum member or a field.  The programs run in the simulator and leave one
byte; wrong use must give the expected message.  Also checks that the colouring rules of the VS Code extension and of the
website know the same directives and leave members alone.
usage: check_directives.py [filter]      (part of a case name; all: ~10 s)
"""
import concurrent.futures as cf, json, os, re, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'combo'))
from combo import ROOT, run

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'out')
RESULT = 0x9C40
DIRECTIVES = ('define', 'undef', 'ifdef', 'ifndef', 'else', 'endif', 'module', 'include', 'incbin', 'error', 'warning', 'info')
RES = f'byte r @{RESULT}\n'
MAIN = RES + 'proc main()\n    r = A\nend\n'
ONE = 'const byte A = 1\n'
WHICH = '.ifdef X\nconst byte A = 1\n.else\nconst byte A = 2\n.endif\n' + MAIN         # 1: X is defined, 2: not
CASES = {}      # name: (source, value or message, options)


def add(name, source, want, options=''):
    """One program; want: value of r or a part of the error message."""
    CASES[name] = (source, want, options)


def forms(directive, symbol):
    """Spellings that mean the same."""
    return {'plain': f'{directive} {symbol}', 'upper case': f'{directive.upper()} {symbol}', 'mixed case': f'{directive.title()} {symbol.lower()}',
            'indented': f'    {directive} {symbol}', 'tabs': f'\t{directive}\t{symbol}\t', 'spaces': f'{directive}   {symbol}  ',
            'comment': f'{directive} {symbol}   ; note', 'comment without a space': f'{directive} {symbol};note',
            'block comment': f'{directive} {symbol} /* note */', 'block comment in front': f'/* note */ {directive} {symbol}',
            'block comment in between': f'{directive} /* ; */ {symbol}/**/', 'comment over lines': f'{directive} {symbol} /* a\n.define X\n.undef X\n.endif b */',
            'end of a comment in front': f'/* a\n.endif\n b */ {directive} {symbol}', 'between two comments': f'/* a\n b */ {directive} {symbol} /* c\n d */'}


def conditionals():
    """.define, .undef, .ifdef, .ifndef, .else, .endif"""
    for form, line in forms('.define', 'X').items():
        add(f'.define, {form}', f'{line}\n{WHICH}', 1)
    for form, line in forms('.undef', 'X').items():
        add(f'.undef, {form}', f'.define X\n{line}\n{WHICH}', 2)
    for name, value in (('.ifdef', 1), ('.ifndef', 2)):
        for form, line in forms(name, 'X').items():
            rest = f'{line}\nconst byte A = 1\n.else\nconst byte A = 2\n.endif\n{MAIN}'
            add(f'{name}, {form}, defined', '.define X\n' + rest, value)
            add(f'{name}, {form}, not defined', rest, 3 - value)
    for form in forms('.else', ''):
        lines = [forms(d, '')[form] for d in ('.else', '.endif')]
        add(f'.else and .endif, {form}', '.ifdef X\nconst byte A = 1\n{}\nconst byte A = 2\n{}\n'.format(*lines) + MAIN, 2)
        add(f'.else and .endif, {form}, defined', '.define X\n.ifdef X\nconst byte A = 1\n{}\nconst byte A = 2\n{}\n'.format(*lines) + MAIN, 1)
    add('.undef of an unknown symbol', '.undef Y\n' + WHICH, 2)
    add('.define after .undef', '.define X\n.undef X\n.define X\n' + WHICH, 1)
    add('nested', '.ifdef X\n.ifndef Y\nconst byte A = 1\n.else\nconst byte A = 3\n.endif\n.else\nconst byte A = 2\n.endif\n' + MAIN, 2)
    add('-D', WHICH, 1, '-D X')
    add('CRLF', ('.define X\n' + WHICH).replace('\n', '\r\n'), 1)
    add('inactive .define', '.ifdef Y\n.define X 5\n.endif\n' + WHICH, 2)
    for line in ('.error "no"', '.include "missing.zap"', '.incbin "missing.bin"', '.module "m"', '.undef', '.foo'):
        add(f'inactive {line}', f'.ifdef Y\n{line}\n.endif\n{ONE}{MAIN}', 1)
    add('in a procedure', '.define X\n' + RES + 'proc main()\n.ifdef X\n    r = 1\n.else\n    r = 2\n.endif\nend\n', 1)
    add('in an enum and a struct', '.define X\nenum E\n.ifdef X\n    P = 4\n.else\n    P = 5\n.endif\nend\nstruct S\n    byte a\n.ifdef X\n    byte b\n'
        '.endif\nend\n' + RES + 'proc main()\n    r = E.P * 16 + sizeof(S)\nend\n', 0x42)


def asm_blocks():
    """Directives in and around ASM blocks."""
    asm = RES + 'proc main()\n    asm\n{}        sta _R\n    end\nend\n'
    add('asm: .ifdef', '.define X\n' + asm.format('.ifdef X\n        lda #1\n.else ; not\n        lda #2\n.endif\n'), 1)
    add('asm: .define', asm.format('.define X\n.ifdef X\n        lda #1\n.else\n        lda #2\n.endif\n'), 1)
    add('asm: .define with a value is a macro of ca65', asm.format('        .define VALUE 7\n        lda #VALUE\n'), 7)
    add('asm: .if of ca65', asm.format('        .if 1 > 2\n        lda #1\n        .elseif 2 > 1\n        lda #2\n        .else\n        lda #3\n        .endif\n'), 2)
    add('asm: .incbin', asm.format('        lda data\n        jmp over\ndata:   .incbin "data.bin"\nover:\n'), 5)
    add('asm: .include', asm.format('        .include "lda.inc"\n'), 3)
    add('asm: no block comments', asm.format('        lda #1      ; /*\n.ifdef X\n        lda #2\n.endif\n'), 1)
    add('asm: no block comments, #asm', RES + 'proc main() #asm ; /*\n        lda #1\n.ifdef X\n        lda #2\n.endif\n        sta _R\n        rts\nend\n', 1)
    add('asm: block comment behind it', asm.format('        lda #1\n') + '/*\n.error "no"\n.else\n*/\n', 1)
    add('asm: one branch has the block', '.ifdef X\nproc f() #asm\n        lda #9\nend\n.else\nproc f()\n/*\n.endif\n*/\nend\n.endif\n' + ONE + MAIN, 1)
    add('asm: both branches start it', '.ifdef X\nproc main() #asm\n.else\nproc main() #asm #keep\n.endif\n        lda #4\n        sta _R\n        rts\nend\n' + RES, 4)
    add('asm: start only in the other branch', RES + 'proc main()\n.ifdef X\n    asm\n.endif\n/*\n.error "no"\n.endif\n*/\n    r = 6\nend\n', 6)


def files():
    """.include, .module, .incbin"""
    for name, form in {'plain': '.include "seven.zap"', 'upper case': '.INCLUDE "seven.zap"', 'indented': '    .include "seven.zap"', 'tab': '.include\t"seven.zap"',
                       'no space': '.include"seven.zap"', 'comment': '.include "seven.zap" ; "x"', 'comment without a space': '.include "seven.zap";x',
                       'block comments': '/* "x" */ .include "seven.zap" /* a\n.include "missing.zap" */'}.items():
        add(f'.include, {name}', f'{form}\n{MAIN}', 7)
    add('.include in a procedure', RES + 'proc main()\n    .include "seven.zap"\n    r = A\nend\n', "Unknown directive '.INCLUDE'")
    add('.module', '.include "mod.zap"\n' + MAIN, 8)
    for name, form in {'plain': '.incbin "data.bin"', 'upper case': '.INCBIN "data.bin"', 'comment': '.incbin "data.bin" ; note'}.items():
        # the bytes are part of the program, behind the routine in front of them
        add(f'.incbin, {name}', RES + f'proc f() #asm #keep\n        lda _F+4\n        rts\nend\n{form}\nproc main()\n    asm\n        jsr _F\n        sta _R\n    end\nend\n', 5)


def messages():
    """.error, .warning, .info and wrong use of the others."""
    for name in ('warning', 'info'):
        for line in (f'.{name} "a; b"', f'.{name.upper()}\t"a" ; note', f'    .{name}"a"'):
            add(f'{line!r}', f'{line}\n{ONE}{MAIN}', 1)
            add(f'{line!r} in a procedure', ONE + MAIN.replace('    r', f'    {line}\n    r'), 1)
    for line in ('.error "a; b"', '.ERROR\t"a; b" ; note', '    .error "a; b" /* note */'):
        add(f'{line!r}', f'{line}\n{ONE}{MAIN}', 'error: a; b')
        add(f'{line!r} in a procedure', ONE + MAIN.replace('    r', f'    {line}\n    r'), 'error: a; b')
    tail = ONE + MAIN
    for source, message in {
            '.define X\n.define X': "Symbol 'X' already defined", '.define': 'Missing symbol in .define', '.define ; X': 'Missing symbol in .define',
            '.undef': 'Missing symbol in .undef', '.undef /* X */': 'Missing symbol in .undef', '.ifdef\n.endif': 'Missing symbol in .ifdef',
            '.ifndef ; X\n.endif': 'Missing symbol in .ifndef', '.define X 5': 'Unexpected text behind .define X', '.undef X Y': 'Unexpected text behind .undef X',
            '.ifdef X Y\n.endif': 'Unexpected text behind .ifdef X', '.ifndef X Y\n.endif': 'Unexpected text behind .ifndef X',
            '.else': 'Unexpected .else without', '.endif': 'Unexpected .endif without', '.ifdef X': 'Unclosed .ifdef/.ifndef',
            '.ifdef X\n.else\n.else\n.endif': 'Second .else for the conditional in line 1', '.ifndef X\n.else\n.else\n.endif': 'Second .else for the conditional in line 1',
            '.ifdef X\n.else Y\n.endif': 'Unexpected text behind .else', '.ifdef X\n.endif X': 'Unexpected text behind .endif',
            '.ifdef X\n.elseif Y\n.endif': "Unknown directive '.ELSEIF'", '.ifndef X\n.elseif Y\n.endif': "Unknown directive '.ELSEIF'", '.elseif Y': "Unknown directive '.ELSEIF'",
            '.ifdef X\n/* a\n.endif': 'Missing */ at EOF', '.foo': "Unknown directive '.FOO'", '.if 1\n.endif': "Unknown directive '.IF'", '.': "Expected identifier after '.'",
            '.include seven.zap': 'Invalid .include directive', '.include "missing.zap"': 'File not found', '.include "seven.zap" "b"': 'Unexpected text behind .include "seven.zap"',
            '.module m': 'Invalid .module directive', '.module "m" n': 'Unexpected text behind .module "m"', '.incbin data.bin': 'Expected string after .incbin',
            '.incbin "missing.bin"': 'File not found', '.error': 'Expected string after .error', '.warning': 'Expected string after .warning', '.info 5': 'Expected string after .info'}.items():
        add(f'{source!r}', f'{source}\n{tail}', message)
    add('.incbin in a procedure', ONE + MAIN.replace('    r', '    .incbin "data.bin"\n    r'), "Unknown directive '.INCBIN'")


def text_and_members():
    """Directives in comments and strings; members with their names."""
    for d in DIRECTIVES:
        line = f'.{d} "missing"' if d in ('module', 'include', 'incbin', 'error', 'warning', 'info') else f'.{d}' if d in ('else', 'endif') else f'.{d} X'
        add(f'{line} in a line comment', f'; {line}\n{WHICH}', 2)
        add(f'{line} in a block comment', f'/*\n{line}\n*/\n{WHICH}', 2)
        add(f'{line} in a block comment, defined', f'.define X\n/* ;\n  {line}\n*/{WHICH}', 1)
        if d == 'else':             # a keyword
            continue
        add(f'{d} as an enum member', f'enum E\n    {d} = 7\nend\n{RES}proc main()\n    switch E.{d}\n        case E.{d}\n            r = E.{d}\n    end\nend\n', 7)
        add(f'{d} as a field', f'struct S\n    byte q\n    byte {d}\nend\nS v\nS a[3]\nS ^p\n{RES}func S ^f()\n    return @v\nend\nproc main()\n    p = @a[1]\n    v.{d} = 1\n'
            f'    a[1].{d} = 2\n    p^.{d} += 1\n    f()^.{d} += 3\n    r = v.{d} * 16 + a[1].{d}\nend\n', 0x43)
        add(f'{d} as a named field of a union', f'union U\n    byte q\n    word {d}\nend\nU v = {{\n    .{d} = 7\n}}\n{RES}proc main()\n    v = {{\n.{d}= v.{d} + 1}}\n    r = v.q\nend\n', 8)
    add('in a string', RES + 'byte s[] = "/* .ifdef X"\nproc main()\n    r = s[3]\nend\n/*\n.else\n*/\n', ord('.'))
    add('quotes in character literals', RES + "const byte Q = '\"'\n/*\n.else\n*/\nconst byte P = '\\''\n/*\n.else\n*/\nconst byte C = ';' /*\n.else\n*/\nproc main()\n    r = Q + P + C\nend\n", 34 + 39 + 59)
    add('/* behind a line comment', f'; /*\n.define X\n{WHICH}', 1)


def check(item):
    """Compile and run one program; returns a failure or None."""
    number, (name, (source, want, options)) = item
    folder = os.path.join(OUT, str(number))
    os.makedirs(folder, exist_ok=True)
    texts = {'main.zap': source, 'seven.zap': 'const byte A = 7\n', 'mod.zap': '/* a */ .Module "mod" ; note\nconst byte A = 8\n', 'lda.inc': '        lda #3\n',
             'data.bin': '\5', 'main.json': f'{{"max_cycles": 100000, "verbose": false, "dump_memory": ["0x{RESULT:04X}-0x{RESULT:04X}"]}}'}
    for file, text in texts.items():
        with open(os.path.join(folder, file), 'w', newline='', encoding='latin1') as fh:
            fh.write(text)
    for variant in ('', '-O1'):
        got = run(os.path.join(folder, 'main'), f'{variant} {options}')
        got = got.get(RESULT) if isinstance(got, dict) else got
        if not (got == want if isinstance(want, int) or isinstance(got, int) else want in got):
            return f'{name} [{variant or "def"}]: {got}, expected {want}'
    return None


def colours():
    """The rules for directives in the extension and on the website."""
    with open(os.path.join(ROOT, 'IDE_Integration/dushino.zap-language/syntaxes/zap.tmLanguage.json'), encoding='utf-8') as fh:
        extension = json.load(fh)['repository']['preprocessor']['patterns'][0]['match']
    with open(os.path.join(ROOT, 'docs/assets/prism/prism-zap.js'), encoding='utf-8') as fh:
        website = re.search(r"'zap-preprocessor': \{\s*pattern: /(.*)/i,", fh.read())[1]
    fails = []
    for where, rule in (('VS Code', re.compile(extension)), ('website', re.compile(website, re.IGNORECASE))):
        for d in DIRECTIVES:
            for text, want in ((f'.{d}', True), (f'    .{d.upper()} x', True), (f'\t.{d.title()}', True), (f'.{d}x', False), (f'E.{d}', False), (f'a[1].{d}', False),
                               (f'p^.{d}', False), (f'f().{d}', False), (f'    .{d} = 5', False), (f'{{.{d}=5}}', False), (f'x = E.{d.upper()}', False)):
                if bool(rule.search(text)) != want:
                    fails.append(f'{where}: {text!r} is {"not " if want else ""}coloured as a directive')
    return fails


def main():
    """All cases, in parallel."""
    for group in (conditionals, asm_blocks, files, messages, text_and_members):
        group()
    only = sys.argv[1] if len(sys.argv) > 1 else ''
    cases = [c for c in CASES.items() if only in c[0]]
    with cf.ThreadPoolExecutor(os.cpu_count()) as ex:
        fails = [f for f in ex.map(check, enumerate(cases)) if f] + colours()
    for f in fails:
        print('FAIL', f)
    print(f'{len(cases)} programs in 2 variants, colours of {len(DIRECTIVES)} directives, {len(fails)} failures')
    sys.exit(bool(fails))


if __name__ == '__main__':
    main()
