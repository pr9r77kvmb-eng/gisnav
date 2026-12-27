"""Southern scenes: fused layer of one date against the other date it was not made from; pictures."""
import sys,math,json,numpy as np,rasterio
sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[1]))
from fuse import *
from reg2 import ncc
import imagery_trial_prep_2026_12_27 as PR
from rasterio.warp import transform_bounds,reproject,Resampling
from rasterio.transform import from_bounds
from scipy.ndimage import zoom
from PIL import Image
def base(ll):
    n=2**15*256; X=lambda l:(l+180)/360*n; Y=lambda p:(1-math.asinh(math.tan(math.radians(p)))/math.pi)/2*n
    x0,x1,y0,y1=int(X(ll[0])),int(X(ll[2])),int(Y(ll[3])),int(Y(ll[1])); w,h=(x1-x0)//4*4,(y1-y0)//4*4
    bl={(i,j):PR.block_job((i,j)) for i in range(x0//1024,(x0+w-1)//1024+1) for j in range(y0//1024,(y0+h-1)//1024+1)}
    o=[np.zeros((h,w,3),np.uint8),np.zeros((h,w,3),np.uint8),np.zeros((h,w),np.uint8)]
    for (i,j),r in bl.items():
        ax,ay=i*1024-x0,j*1024-y0; s=np.s_[max(0,ay):min(h,ay+1024),max(0,ax):min(w,ax+1024)]; t=np.s_[s[0].start-ay:s[0].stop-ay,s[1].start-ax:s[1].stop-ax]
        o[0][s]=r[2][t][...,:3]; o[1][s]=r[3][t][...,:3]; o[2][s]=r[4][t]
    b=PR.bounds15(x0,y0,w,h); up=lambda a:np.stack([np.clip(zoom(a[...,c].astype(np.float32),4,order=3,mode='nearest'),0,255) for c in range(3)],-1)
    return b,w*4,h*4,up(o[0]),up(o[1]),zoom((o[2]>127).astype(np.float32),4,order=1)>.5
def pan_on(f,b,w,h,sh=(0,0)):
    z=np.zeros((h,w),np.float32)
    with rasterio.open(f) as d: reproject(d.read(1).astype(np.float32),z,src_transform=d.transform,src_crs=d.crs,src_nodata=0,dst_transform=from_bounds(b[0]-sh[0],b[1]-sh[1],b[2]-sh[0],b[3]-sh[1],w,h),dst_crs=3857,dst_nodata=0,resampling=Resampling.bilinear)
    return z
def place(f,b,w,h,ref,water,px,m=60,start=(0,0)):
    sh=start
    for it in range(3):
        p=pan_on(f,b,w,h,sh); use=water&(p>0); A=np.where(use,S.band(np.log(np.maximum(p,1)),use,12,60,px),0); B=np.where(water,S.band(ref,water,12,60,px),0)
        dx,dy,c,o=ncc(A[::2,::2],use[::2,::2],B[::2,::2],m if it==0 else 12,8); sh=(sh[0]+dx*2*gb.R17,sh[1]-dy*2*gb.R17)
    print(f,'moved east, north m (ground)',round(sh[0]*.92,1),round(sh[1]*.92,1),'match',round(c,2),'next',round(o,2)); return pan_on(f,b,w,h,sh),sh
def rs(a,ref,k,px): return {n:round(S.corr(S.band(a,k,lo,hi,px)[k],S.band(ref,k,lo,hi,px)[k]),3) for n,(lo,hi) in {'5-10':(5,10),'10-20':(10,20),'20-40':(20,40)}.items()}
def view(v,ok,box,sc=1):
    v=S.fill(v,ok)[box]; l,h=np.percentile(v,[1,99]); return np.repeat(np.clip((v-l)/(h-l)*255,0,255).astype(np.uint8)[...,None],3,-1)
def patch(a,ref,k,px):
    ca,cr=S.curvature(S.tone(S.luma(a)),k,px),S.curvature(ref,k,px)
    rows=[v for v in S.patches(ca,k,px,1,S.TAU)[0]]; return rows,2*cr[0]
