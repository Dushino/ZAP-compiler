import os
M=main_; P=SP+'/probe/'
def w(n,s): open(P+n,'w').write(s)
w('m1.zaplib','.module "M1"\nbyte mv=5\nfunc byte mf()\nreturn mv+1\nend\n')
w('m2.zaplib','.module "M2"\n.include "m1.zaplib"\nfunc byte mg()\nreturn mf()+1\nend\n')
w('c1.zaplib','.module "C1"\n.include "c2.zaplib"\nbyte cv=1\n')
w('c2.zaplib','.module "C2"\n.include "c1.zaplib"\nbyte cw=2\n')
w('cons.zaplib','.module "CONS"\nbyte k\nconstructor()\nk=9\nend\n')
w('nomod.zaplib','byte nv=3\n')
w('err.zaplib','.module "E"\nbyte q=1\nproc p()\nzz=1\nend\n')
w('empty.zaplib','')
C=[
('include','06',M('r[0]=mf()','.include "m1.zaplib"'),()),
('include twice','06',M('r[0]=mf()','.include "m1.zaplib"\n.include "m1.zaplib"'),()),
('diamond','07 06',M('r[0]=mg()\nr[1]=mf()','.include "m2.zaplib"\n.include "m1.zaplib"'),()),
('cycle','01 02',M('r[0]=cv\nr[1]=cw','.include "c1.zaplib"'),()),
('no .module','ERR/03',M('r[0]=nv','.include "nomod.zaplib"'),()),
('empty module','?',M('r[0]=1','.include "empty.zaplib"'),()),
('error position in module','err.zaplib:4',M('p()','.include "err.zaplib"'),()),
('include a directory','ERR',M('r[0]=1','.include "."'),()),
('include itself','ERR',M('r[0]=1','.include "t.zap"'),()),
('include in inactive block','01',M('r[0]=1','.ifdef NO\n.include "none.zaplib"\n.endif'),()),
('include below code','06',M('r[0]=mf()')+'.include "m1.zaplib"\n',()),
('-D X','01',M('.ifdef X\nr[0]=1\n.endif'),('-D','X')),
('-D X=5','ERR',M('r[0]=1'),('-D','X=5')),
('-D 5','ERR',M('r[0]=1'),('-D','5')),
('-ZPSTART 256','ERR',M('r[0]=1'),('-ZPSTART','256')),
('-ZPSTART 0xF0','ERR ZP',M('r[0]=1'),('-ZPSTART','0xF0')),
('-cfg missing','ERR',M('r[0]=1'),('-cfg','/nonexist')),
('-I missing','ERR/WARN',M('r[0]=1'),('-I','/nonexist')),
('asm simple','07',M('asm\nlda #7\nsta _R\nend'),()),
('asm uses local','08',M('byte a=8\nasm\nlda _MAIN$A\nsta _R\nend\nr[1]=a'),()),
('asm with "end" in comment','07',M('asm\nlda #7 ; the end\nsta _R\nend'),()),
('asm label END','?',M('asm\njmp end1\nend1: lda #7\nsta _R\nend'),()),
('asm local label @','07',M('asm\nldx #7\n@l: inc _R\ndex\nbne @l\nend'),()),
('asm ca65 error','ca65 error',M('asm\nfoo #7\nend'),()),
('asm proc with params','0C',M('p(12)','proc p(byte a) #asm\nsta _R\nrts\nend'),()),
('include missing in asm','07',M('asm\n.include "none.inc"\nend'),()),
('recursion','WARN',M('p(3)','proc p(byte a)\nif a\nr[0]+=1\np(a-1)\nend\nend'),()),
('mutual recursion','WARN',M('p(3)','proc p(byte a)\nif a\nq(a)\nend\nend\nproc q(byte a)\nr[0]+=1\np(a-1)\nend'),()),
('main with param','ERR','proc main(byte a)\nend\n',()),
('main as func','ERR','func byte main()\nreturn 1\nend\n',()),
('call main','ERR',M('main()'),()),
('two mains','ERR',M('r[0]=1')+M('r[0]=2').split('\n',4)[4],()),
('deep parens 60','01',M('r[0]='+'('*60+'1'+')'*60),()),
('deep parens 400','01/ERR',M('r[0]='+'('*400+'1'+')'*400),()),
('chain of 600 +','58',M('byte a=1\nr[0]='+'+'.join(['a']*600)),()),
('nested if 60','01',M('if 1\n'*60+'r[0]=1\n'+'end\n'*60),()),
('nested loops 12','?',M('byte i\n'+'while 1\n'*12+'r[0]+=1\n'+'break\nend\n'*12),()),
('300 locals','?',M(''.join(f'word v{i}={i}\n' for i in range(150))+'rw[0]='+'+'.join(f'v{i}' for i in range(150))),()),
('800 statements','20',M('byte a=0\n'+'a+=1\n'*800+'r[0]=a'),()),
]
for n,want,s,f in C:
    a=run(s,flags=f); b=run(s,'-6502 -O1',flags=f)
    print(f'{n:26} want {want:12} {a[:150]}' + ('' if a==b else f'   <<< -6502 -O1: {b[:110]}'))
