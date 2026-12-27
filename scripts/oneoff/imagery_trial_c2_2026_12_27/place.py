import numpy as np, geopandas as gpd
from rasterio import features
from rasterio.transform import from_origin
from PIL import Image
from scipy.ndimage import gaussian_filter
R=320.; x0,y0=0.,3060000.; W,H=1300,1300          # utm18, 320 m
mos=np.zeros((H,W),np.float32)
for s in ('083','082','081','080','079'):
    d=np.load(f'tmp/nir20201119_255_{s}.npz'); a=d['a']
    c=int(round((d['x0']-x0)/R)); r=int(round((y0-d['y0'])/R))
    rr,cc=np.nonzero(a>0); ok=(rr+r<H)&(cc+c<W); mos[rr[ok]+r,cc[ok]+c]=a[rr[ok],cc[ok]]
v=mos[mos>0]; print(np.percentile(v,[5,25,50,75,90,95,99]))
g=gpd.read_file('/vsizip//data/gisnav/data/raw/osm-land-polygons/land-polygons-split-4326.zip/land-polygons-split-4326/land_polygons.shp',bbox=(-81,22,-75,28)).to_crs(32618)
land=features.rasterize(g.geometry,(H,W),transform=from_origin(x0,y0,R,R)).astype(np.float32)
np.savez('tmp/place.npz',mos=mos,land=land)
ok=mos>0
im=np.clip(mos/np.percentile(v,90)*200,0,255)
Image.fromarray(np.stack([im,land*140,im],-1).astype(np.uint8)).save('tmp/place.png')
def best(name,feat,ok):
    # normalised correlation of feat (inside ok) with land over all shifts
    n=(2048,2048); F=lambda z:np.fft.rfft2(z,n)
    f=np.where(ok,feat-feat[ok].mean(),0); L=F(land); L2=F(land**2)
    num=np.fft.irfft2(L*np.conj(F(f)),n); m=np.fft.irfft2(L*np.conj(F(ok.astype(float))),n); m2=np.fft.irfft2(L2*np.conj(F(ok.astype(float))),n)
    N=ok.sum(); var=m2-m*m/N; c=num/np.sqrt(np.maximum(var,0.01*N)*(f**2).sum())
    k=np.argsort(c.ravel())[::-1]; out=[]
    for q in k[:20000]:
        i,j=divmod(int(q),n[1]); i=i-n[0] if i>n[0]//2 else i; j=j-n[1] if j>n[1]//2 else j
        if abs(i)>700 or abs(j)>700 or any(abs(i-a)+abs(j-b)<15 for _,a,b in out): continue
        out.append((round(float(c.ravel()[q]),3),i,j))
        if len(out)==4: break
    print(name,[(c,'E km',round(j*R/1000,1),'N km',round(-i*R/1000,1)) for c,i,j in out])
lo,hi=np.percentile(v,[60,85])
from scipy.ndimage import median_filter
t=median_filter(mos,5); 
for lo,hi in ((40,150),(80,250),(120,300),(150,400)): best(f'{lo}-{hi}',((t>lo)&(t<hi)).astype(np.float32),ok)
