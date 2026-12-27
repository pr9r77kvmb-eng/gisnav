import numpy as np,rasterio
from PIL import Image,ImageDraw,ImageFont
from fuse import S
import gb
from pathlib import Path
F=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',20)
def sheet(ims,lab,out,sc=1.0,title=None):
    # one stretch for all, from the first
    l,h=np.percentile(ims[0].reshape(-1,3),[1,99]); t=[Image.fromarray(np.clip((i-l)/(h-l)*235+10,0,255).astype(np.uint8)) for i in ims]
    w,H=t[0].size; C=Image.new('RGB',(len(t)*(w+6)-6,H+30),(255,255,255)); d=ImageDraw.Draw(C)
    for n,(i,x) in enumerate(zip(t,lab)): C.paste(i,(n*(w+6),30)); d.text((n*(w+6)+4,3),x,fill=(0,0,0),font=F)
    C.save(out,quality=90); print(out,C.size)
R='/data/runner/reports/gisnav-sr/'
def crop(f,b,w,h):
    a,_=S.read_on(f,b,w,h); return a
if __name__=='__main__':
    p='/data/gisnav/data/work/bahamas/sr-trial/deliver/C/cbers-2020/D1.tif'; T=np.load('tmp/trust_D1.npy'); a=gb.areas['D1']['bounds_3857']; n=600; q=n//4; best=None
    from scipy.ndimage import uniform_filter
    L=S.luma(np.moveaxis(rasterio.open(p).read(),0,-1)[::4,::4]); act=uniform_filter(np.abs(L-S.gaussian_filter(L,2))*(T>.5),q); m=q//2+4; act[:m]=0;act[-m:]=0;act[:,:m]=0;act[:,-m:]=0
    def spot(i,j,name):
        x,y=j*4-n//2,i*4-n//2; r=gb.R17; b=(a[0]+x*r,a[3]-(y+n)*r,a[0]+(x+n)*r,a[3]-y*r); print(name,x,y)
        sheet([crop(gb.T+'inputs/D1/s2-z15.tif',b,n,n),crop(gb.T+'inputs/D1/composite-mosaic-only-z15.tif',b,n,n),crop(p,b,n,n)],['Sentinel-2 (today, z14)','with Planet 2020 (today, z15)','with CBERS-4A 2020, 2 m'],R+name)
    for k in (1,2):
        i,j=np.unravel_index(act.argmax(),act.shape); spot(i,j,f'C-D1-{k}.jpg'); act[max(0,i-300):i+300,max(0,j-300):j+300]=0
    s=S.Site(Path(gb.T+'open/gb-s-reef')); c=np.s_[560:1160,380:980]; t=np.moveaxis(rasterio.open(s.dir/'truth.tif').read(),0,-1).astype(np.float32)
    sheet([s.today[c],s.picture(s.dir/'composite.tif')[c],s.picture(gb.T+'deliver/C/cbers-2020/O5.tif')[c],(t[c]-t[c].mean((0,1)))/t[c].std()*s.today[c].std()+s.today[c].mean((0,1))],['Sentinel-2 (today, z14)','with Planet 2020 (today, z15)','with CBERS-4A 2020, 2 m','sharp truth (NOAA 2019)'],R+'C-gb-s-reef.jpg')
    z=np.load('tmp/ack.npz'); h,w=z['k'].shape; c=np.s_[h//2-300:h//2+300,w//2-300:w//2+300]
    sheet([z[k][c] for k in ('s2','comp','f13','f2')],['Sentinel-2 (today, z14)','with Planet 2020 (today, z15)','with CBERS-4A, 2025-03-13','with CBERS-4A, two dates'],R+'C-acklins.jpg')
