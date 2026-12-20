M=main_
for n,s in [
 ('step 0 literal, 9 passes + break', M('byte i\nfor i=5 to 9 step 0\nr[0]+=1\nif r[0]==9\nbreak\nend\nend')),
 ('step 0 variable, 9 passes + break', M('byte i\nbyte s=0\nfor i=5 to 9 step s\nr[0]+=1\nif r[0]==9\nbreak\nend\nend')),
 ('r[0]+=1 alone in fixed array', M('r[0]=0\nr[0]+=1')),
 ('r[0]==9 test', M('byte i\nr[0]=0\nwhile 1\nr[0]+=1\nif r[0]==9\nbreak\nend\nend')),
 ('shift count word 256 var', M('word s=256\nword a=255\nrw[0]=a>>s\nrw[1]=a<<s')),
 ('shift count word 256 const', M('word a=255\nrw[0]=a>>256\nrw[1]=a<<256')),
 ('1d partial init', M('r[0]=1\nr[1]=z[2]','byte z[3]={1,2}')),
 ('2d partial init', M('r[0]=z[0][0]\nr[1]=z[0][1]\nr[2]=z[1][0]\nr[3]=z[1][1]','byte z[2][2]={{1,2},{3}}')),
 ('2d too many', M('r[0]=1','byte z[2][2]={{1,2,3},{4}}')),
 ('2d flat', M('r[0]=z[1][0]','byte z[2][2]={1,2,3,4}')),
 ('enum E.A in member', M('r[0]=E.B','enum E\nA=1\nB=E.A+2\nend')),
 ('literal 2^32 const', M('rl[0]=C','const long C=4294967296')),
 ('literal 2^32 in if', M('long a=0\nif a==4294967296\nr[0]=1\nend')),
 ('literal 2^32 init', M('rl[0]=a','long a=$123456789')),
 ('case > 32 bit', M('long a=0\nswitch a\ncase 4294967296\nr[0]=1\nend')),
 ('byte := 256 element/field/arg', M('r[0]=300')),
 ('byte cmp 256', M('byte a=0\nif a==256\nr[0]=1\nend\nif a<256\nr[1]=1\nend')),
]:
    print(f'{n:34}', ' | '.join(run(s,v)[:105] for v in ('','-6502 -O1')))
