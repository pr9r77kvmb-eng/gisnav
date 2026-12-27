import sys,time,numpy as np
from fuse import *
from pathlib import Path
strip=gb.Strip(model='tmp/gbwest.npz'); R={}
for sid in ('gb-s-heads','gb-s-reef'):
    s=S.Site(Path(gb.T+'open/'+sid)); w,h,b=s.w,s.h,s.bounds; lum=S.luma(s.today)
    m=48; R[sid]=(s,lum)
    # shift against Sentinel-2 on water, 20-60 m waves, then against truth only to REPORT
    best=(64.5,14.3)
    for it in range(2):
        pan=strip.read('pan',b,w,h,shift=best); nir=strip.read('nir',b,w,h); tp,ts,use,cloud=fields(pan,nir,lum,s.water,s.px)
        from reg2 import ncc
        A=S.band(tp,use,12,60,s.px); B=S.band(ts,s.water,12,60,s.px); A=np.where(use,A,0)
        dx,dy,p,q=ncc(A[::2,::2],use[::2,::2],np.where(s.water,B,0)[::2,::2],20,8); best=(best[0]+dx*2*gb.R17,best[1]-dy*2*gb.R17); print(sid,it,'shift px',dx*2,dy*2,round(p,2),round(q,2),best)
    C=S.band(s.truth,s.water,5,30,s.px); A=np.where(use&s.clear,S.band(tp,use,5,30,s.px),0); print('  against the truth (report only)',ncc(A,use&s.clear,C,14,6))
    print('  use',use.sum()/s.water.sum(),'cloud',cloud.sum()/s.water.sum(), 'clear&use',(use&s.clear).sum()/s.clear.sum())
    k=use&s.clear
    for nm,(lo,hi) in S.BANDS.items():
        a=S.band(tp,use,lo,hi,s.px)[k]; c=S.band(s.truth,s.water,lo,hi,s.px)[k]; e=S.band(ts,s.water,lo,hi,s.px)[k]; print('   ',nm,'m: CBERS-truth r %.2f  S2-truth %.2f'%(S.corr(a,c),S.corr(e,c)))
    np.savez(f'tmp/{sid}.npz',pan=pan,nir=nir,shift=best)
