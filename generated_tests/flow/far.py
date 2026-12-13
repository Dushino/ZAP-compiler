#!/usr/bin/env python3
"""Every kind of condition with a body longer than the range of a branch (IF, WHILE, REPEAT,
BREAK / CONTINUE), and every kind of FOR loop, must assemble: a direct branch to an unknown distance is an error of codegen."""
import concurrent.futures as cf, os, subprocess, tempfile
ROOT=os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
W=tempfile.mkdtemp()
ops=['==','!=','<','>','<=','>=']
L=['w','aw[i]','g','ab[i]','l','al[i]','p','fw()','fl()','fb()','(w + g)','(g + 1)','st.w0','p^','pw^','aw[w]','n8','LOW(w)','(l & 1)']
R=['0','w','g','l','5','300','fb()','fw()','ab[i]']
conds=[f'{a} {o} {b}' for a in L for o in ops for b in R]+L+['!'+x for x in L]+['w == 0 && g == 0','w == 0 || g == 0','!(w == 0 && l < 5)','sa == sb','sa != sb','!(w == 0)']
conds=[c for c in conds if not (c.startswith('p ') and c.split()[-1] not in('0',))]
b="\n".join(f"        g = g * 3 + {i}" for i in range(16))
src="byte big[900]\nstruct S\n byte b0\n word w0\nend\nword w\nword v\nword aw[4]\nbyte ab[4]\nlong al[4]\nlong l\nlong m\nbyte g\nbyte n8\nbyte i\nbyte ^p = @ab\nword ^pw = @aw\nS st\nS sa\nS sb\nfunc word fw()\n    return w\nend\nfunc byte fb()\n    return g\nend\nfunc long fl()\n    return l\nend\nproc main()\n"
def one(a):
    n,(c,kind)=a
    t=src+{'if':f"    if {c}\n{b}\n    else\n{b}\n    end\n",'while':f"    while {c}\n{b}\n    end\n",'until':f"    repeat\n{b}\n    until {c}\n",'ex':f"    while g < 9\n        if {c}\n            break\n        end\n{b}\n        if {c}\n            continue\n        end\n{b}\n    end\n",'for':f"    for {c}\n        big[w] = g\n{b}\n        big[w + 3] = g\n    end\n"}[kind]+"end\n"
    f=f'{W}/c{n}'; open(f+'.zap','w').write(t); out=[]
    for fl,cpu in (('','65c02'),('-6502 -O1','6502')):
        r=subprocess.run(f"python3 compiler.py {fl} {f}.zap -o {f}.s && ca65 -t none --cpu {cpu} {f}.s -o {f}.o",shell=True,cwd=ROOT,capture_output=True,text=True)
        if r.returncode: out.append((c,kind,fl,(r.stdout+r.stderr).strip().splitlines()[-1][-110:]))
    return out
fors=['w = 0 to 512','w = 0 to 300','w = 0 to v','w = 0 to n8','w = v to 0 step -1','w = v to 300','w = 0 to 200','w = 5 to 700 step 3',
 'w = 600 to 10 step -7','w = 0 to v step n8','w = 0 to v step g','w = 0 to fw()','n8 = 0 to 200','n8 = 0 to g','n8 = 200 to 0 step -1','l = 0 to 70000','w = 0 to 800 step 300']
jobs=[(c,k) for c in conds for k in ('if','while','until','ex')]+[(c,'for') for c in fors]
with cf.ThreadPoolExecutor(os.cpu_count()) as ex: res=[y for x in ex.map(one,enumerate(jobs)) for y in x]
print(len(jobs),'programs,',len(res),'failures'); seen=set()
for r in res:
    k=r[3][-40:]
    if k not in seen or 'Range' in r[3]:
        seen.add(k); print(r)
raise SystemExit(bool(res))
