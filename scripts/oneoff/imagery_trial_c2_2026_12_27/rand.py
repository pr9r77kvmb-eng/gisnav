"""random clear spots of the southern scenes: does bottom detail arrive?"""
from south import *
import sys
from pathlib import Path
def one(a):
    n,(sc,lo,la)=a; lo,la=float(lo),float(la); b,w,h,s2,comp,water=base((lo-.014,la-.0036,lo+.014,la+.0036)); px=gb.R17*math.cos(math.radians(la)); ts=S.tone(S.luma(s2)); f=f'pan/r{n}.tif'
    sh=(-44/.92,48/.92); p=pan_on(f,b,w,h,sh); k=water&(p>0)
    A=np.where(k,S.band(np.log(np.maximum(p,1)),k,12,60,px),0); B=np.where(water,S.band(ts,water,12,60,px),0); dx,dy,c,o=ncc(A[::2,::2],k[::2,::2],B[::2,::2],25,8)
    if c>2*o: sh=(sh[0]+dx*2*gb.R17,sh[1]-dy*2*gb.R17); p=pan_on(f,b,w,h,sh); k=water&(p>0)
    t=np.log(np.maximum(p,1)); g,i=fuse_fast(s2,t,ts,k,px); T=i['trust']; T=np.pad(T,((0,h-T.shape[0]),(0,w-T.shape[1]))); cm=S.tone(S.luma(comp))
    r={nm:round(S.corr(S.band(t,k,l,u,px)[k],S.band(cm,k,l,u,px)[k]),2) for nm,(l,u) in {'10-20':(10,20),'20-40':(20,40)}.items()}
    Image.fromarray(np.vstack([view(t,k,np.s_[::4,::4]),view(ts,water,np.s_[::4,::4])])).save(f'tmp/r{n}.png')
    return f'{n} {sc} {lo} {la} covered {k.mean():.2f} match {c:.2f}/{o:.2f} share with new detail {(T[k]>.25).mean():.2f} S2 contrast {S.band(ts,water,20,60,px)[water].std():.4f} pan~Planet {r}'
if __name__=='__main__':
    from concurrent.futures import ProcessPoolExecutor
    L=[(i+1,l.split()) for i,l in enumerate(open('tmp/rand.txt').read().split('\n')) if l and Path(f'pan/r{i+1}.tif').exists()]
    with ProcessPoolExecutor(3) as ex:
        for r in ex.map(one,L): print(r,flush=True)
