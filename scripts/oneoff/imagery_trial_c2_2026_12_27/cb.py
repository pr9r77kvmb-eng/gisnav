"""Read rows of INPE strip files over a few kept-open connections (at most 3)."""
import http.client,json,struct,sys,time,zlib,urllib.parse
from concurrent.futures import ThreadPoolExecutor
import numpy as np
sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[1]))
import imagery_trial_c_2026_12_27 as P
import urllib.request, threading
_l=threading.local()
def rng(url,start,size):
    u=urllib.parse.urlsplit(url)
    for k in range(5):
        try:
            c=getattr(_l,'c',None)
            if c is None: c=_l.c=http.client.HTTPSConnection(u.netloc,timeout=60)
            c.request('GET',u.path,headers={'Range':f'bytes={start}-{start+size-1}'})
            r=c.getresponse(); d=r.read()
            if r.status==206 and len(d)==size: return d
        except Exception: pass
        _l.c=None; time.sleep(1+k)
    raise OSError(f'short read {start} {url}')
def href(scene,band):
    with urllib.request.urlopen(P.STAC.format(scene),timeout=60) as r: return json.load(r)['assets'][band]['href']
class Img:
    def __init__(s,scene,band):
        s.url=href(scene,band); s.e,s.tag,s.tags=P.open_tiff(s.url)
        s.W,s.H=s.tag(256)[0],s.tag(257)[0]; s.px=s.tag(33550)[0]; s.tie=s.tag(33922)
        s.x0,s.y0=s.tie[3],s.tie[4]; s.rps=s.tag(278)[0]; s.pred=317 in s.tags and s.tag(317)[0]==2
        k=s.tag(34735); s.epsg=[k[i+3] for i in range(4,len(k),4) if k[i]==3072][0]
        s.comp=s.tag(259)[0]; s.sf=s.tag(339)[0] if 339 in s.tags else 1; s.bits=s.tag(258)[0]
        s.off=np.array(s.tag(273)); s.size=np.array(s.tag(279))
    def decode(s,strips):
        """raw strips -> rows, through a small TIFF GDAL reads"""
        from osgeo import gdal
        gdal.UseExceptions()
        n=len(strips); E=s.e
        ent=[(256,4,1,s.W),(257,4,1,n),(258,3,1,s.bits),(259,3,1,s.comp),(262,3,1,1),(273,4,n,0),(277,3,1,1),(278,4,1,1),(279,4,n,0),(317,3,1,2 if s.pred else 1),(339,3,1,s.sf)]
        base=8; ifdlen=2+12*len(ent)+4; o1=base+ifdlen; o2=o1+4*n; d0=o2+4*n
        off=[];p=d0
        for b in strips: off.append(p); p+=len(b)
        ifd=struct.pack(E+'H',len(ent))
        for t,k,c,v in ent:
            if t==273: v=o1 if n>1 else off[0]
            if t==279: v=o2 if n>1 else len(strips[0])
            ifd+=struct.pack(E+'HHI',t,k,c)+(struct.pack(E+'HH',v,0) if k==3 else struct.pack(E+'I',v))
        blob=(b'II' if E=='<' else b'MM')+struct.pack(E+'HI',42,8)+ifd+struct.pack(E+'I',0)+struct.pack(E+f'{n}I',*off)+struct.pack(E+f'{n}I',*[len(b) for b in strips])+b''.join(strips)
        nm=f'/vsimem/{id(strips)}_{threading.get_ident()}.tif'; gdal.FileFromMemBuffer(nm,blob)
        ds=gdal.Open(nm); a=ds.ReadAsArray(); ds=None; gdal.Unlink(nm); return a.reshape(n,-1)
    def rows(s,rr,c0=0,c1=None,threads=3,group=None):
        """rows rr (list); neighbours are fetched together when the list is dense"""
        rr=list(rr); group=group or (64 if len(rr)>1 and rr[1]-rr[0]==1 else 1)
        def g(p):
            a=min(int(s.off[r]) for r in p); z=max(int(s.off[r]+s.size[r]) for r in p); b=rng(s.url,a,z-a)
            return s.decode([b[int(s.off[r])-a:int(s.off[r]+s.size[r])-a] for r in p])[:,c0:c1].copy()
        with ThreadPoolExecutor(threads) as ex: q=list(ex.map(g,[rr[i:i+group] for i in range(0,len(rr),group)]))
        return np.array([v for p in q for v in p])
