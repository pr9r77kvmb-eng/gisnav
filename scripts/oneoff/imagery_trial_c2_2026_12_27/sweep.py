import sys,itertools,json,numpy as np
from fuse import *
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
SET={'pre1.5 hp6':dict(pre=1.5,hp=6),'pre2.5 hp6':dict(pre=2.5,hp=6),'pre2.5 hp10':dict(pre=2.5,hp=10),'pre2.5 hp10 wiener':dict(pre=2.5,hp=10,noise=1),'pre1.5 hp6 r.5':dict(pre=1.5,hp=6,rmin=.5),'pre2.5 hp10 amp.6':dict(pre=2.5,hp=10,amp=.6)}
def tot(r,k,kind='dark'): return sum(c[k] for c in r['patches'][kind].values())
def job(k):
    s=S.Site(Path(gb.T+'open/'+k)); z=np.load(f'tmp/{k}.npz'); lum=S.luma(s.today); tp,ts,use,cloud=fields(z['pan'],z['nir'],lum,s.water,s.px)
    out={'bicubic':s.score(s.today),'composite':s.score(s.picture(s.dir/'composite.tif'))}; info={}
    f=S.fill(tp,use)
    for n,p in SET.items():
        p=dict(p); 
        if p.get('noise'): # grain: where the bottom is deepest = lowest 10 % of band power
            D=G(f,p['pre']/s.px)-G(f,p['hp']/s.px); v=lmean(D*D,use,25/s.px); p['noise']=float(np.sqrt(np.percentile(v[use],5)))
        a,i=fuse(s.today,tp,ts,use,s.px,**p); out[n]=s.score(np.rint(a)); info[n]=(round(float((i['trust']*use)[s.clear].mean()),2),round(float(np.median(i['g'][use])),2))
    return k,out,info
if __name__=='__main__':
    with ProcessPoolExecutor(2) as ex: R=list(ex.map(job,('gb-s-heads','gb-s-reef')))
    for k,o,i in R:
        print(k)
        for n,r in o.items(): print('  %-20s found %4d of %d inv %3d made %3d | pale %d/%d inv %d made %d | r5-10 %.3f r10-20 %.3f r5-20 %.3f | colour %s seams %d trust,gain %s'%(n,tot(r,'found'),tot(r,'real'),tot(r,'invented'),tot(r,'made up'),tot(r,'found','pale'),tot(r,'real','pale'),tot(r,'invented','pale'),tot(r,'made up','pale'),r['detail']['5-10']['r'],r['detail']['10-20']['r'],r['detail']['5-20']['r'],list(r['colour'].values()),r['seams'],i.get(n)))
