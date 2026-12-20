import os, subprocess, sys
SP=os.path.dirname(os.path.abspath(__file__)); B=SP+'/base'; sys.path.insert(0,'/home/dusan/src/6502_cmd_line_simulator'); sys.dont_write_bytecode=True
import simulator, io, contextlib
os.chdir(B)
def run(src, v='', raw=None, n=8, flags=()):
    p=SP+'/probe/t'; open(p+'.zap','wb').write(raw if raw is not None else src.encode('utf-8'))
    r=subprocess.run([sys.executable,'compiler.py',*v.split(),*flags,p+'.zap','-o',p+'.s'],capture_output=True,text=True)
    if r.returncode: return 'ERR '+(r.stderr+r.stdout).strip().replace(p+'.zap:','')[:170]
    cpu='6502' if '-6502' in v else '65c02'; w=(' WARN '+r.stderr.strip().replace(p+'.zap:','')[:110]) if r.stderr.strip() else ''
    for c in (['ca65','-I','lib','-t','none','--cpu',cpu,'-g',p+'.s','-o',p+'.o'],['ca65','-I','lib','-t','none','--cpu',cpu,'lib/atari/exehdr.s','-o',p+'h.o'],['ld65','-C','cfg/my_atari.cfg',p+'h.o',p+'.o','-o',p+'.com']):
        q=subprocess.run(c,capture_output=True,text=True)
        if q.returncode: return 'TOOL '+c[0]+' '+q.stderr.strip()[-170:]
    with contextlib.redirect_stdout(io.StringIO()):
        m=simulator.Memory(); s=simulator.load_atari_executable(p+'.com',m); c=simulator.CPU(m,cpu.upper()); c.reset(s); c.run(200000)
    if c.error: return 'SIM '+c.halt_reason
    return ' '.join('%02X'%m.read(40000+i) for i in range(n))+w
def main_(body,decl=''): return f'byte r[16] @40000\nword rw[8] @40000\nlong rl[4] @40000\n{decl}\nproc main()\n{body}\nend\n'
if __name__=='__main__':
    exec(open(sys.argv[1]).read())
