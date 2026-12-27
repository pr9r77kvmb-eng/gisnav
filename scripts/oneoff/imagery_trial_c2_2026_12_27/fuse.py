"""Sentinel-2 colour with the fine detail of one CBERS-4A 2 m picture (0036's way), on the trial's z17 grid."""
import sys,json,numpy as np,rasterio
sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[1]))
import imagery_trial_score_2026_12_27 as S
from scipy.ndimage import gaussian_filter as G,maximum_filter,binary_opening,map_coordinates
import gb
def lmean(a,w,s): return G(np.where(w,a,0).astype(np.float32),s)/np.maximum(G(w.astype(np.float32),s),1e-3)
def register(strip,b,w,h,lum,ok_fn,px,rounds=2):
    """smooth local shift of pan on to Sentinel-2 (metres 3857 east, north) from windows of about 1.6 km"""
    raise NotImplementedError
def fields(pan,nir,lum,water,px,cl_hi=1.35):
    """tone pictures, usable mask (no cloud, no shadow), gain and trust of the pan's 20-60 m waves against Sentinel-2's"""
    base=np.percentile(nir[water&(nir>0)],20) if (water&(nir>0)).any() else 50.
    n=G(nir,4/px); cloud=(n>70)&water
    cloud=binary_opening(cloud,iterations=2)
    use=water&(pan>0)&~(maximum_filter(cloud,2*int(15/px)+1))
    dark=np.percentile(pan[use],0.5) if use.any() else 0
    tp=np.log(np.maximum(pan-0.0*dark,1)); ts=S.tone(lum)
    return tp,ts,use,cloud
def fuse(rgb,tp,ts,use,px,pre=1.5,hp=6.,q=45.,cap=4.,amp=1.0,rmin=0.3,noise=None):
    lo,hi=(20,60)
    A=S.band(tp,use,lo,hi,px); B=S.band(ts,use,lo,hi,px); A=np.where(use,A,0); B=np.where(use,B,0)
    va,vb,vab=(lmean(z,use,q/px) for z in (A*A,B*B,A*B))
    r=vab/np.sqrt(np.maximum(va*vb,1e-12)); g=np.sqrt(np.maximum(vb,0)/np.maximum(va,1e-9))      # contrast of S2 over pan at like size
    g=np.clip(g,0,cap); trust=np.clip((r-rmin)/0.3,0,1)*np.clip(G(use.astype(np.float32),10/px)*2-1,0,1)
    f=S.fill(tp,use); D=G(f,pre/px)-G(f,hp/px)
    if noise: # Wiener: keep the share of the local power that is above the grain
        v=lmean(D*D,use,25/px); D=D*np.clip(1-noise**2/np.maximum(v,1e-9),0,1)
    ratio=np.clip(np.exp(amp*g*trust*D),0.6,1.8)
    L=S.luma(rgb)+10; out=np.clip(((rgb+10)*ratio[...,None])-10,0,255)
    return out,dict(r=r,g=g,trust=trust,D=D)

def fuse_fast(rgb,tp,ts,use,px,pre=1.5,hp=6.,q=45.,cap=4.,amp=1.0,rmin=0.3):
    """fuse() with the 20-60 m statistics worked out on every 4th pixel after averaging"""
    h,w=use.shape; H,W4=h//4,w//4; av=lambda a:a[:H*4,:W4*4].reshape(H,4,W4,4).mean((1,3))
    n=av(use.astype(np.float32)); u=n>.5; P=4*px; A=np.where(u,av(np.where(use,tp,0))/np.maximum(n,.01),0); B=np.where(u,av(np.where(use,ts,0))/np.maximum(n,.01),0)
    a,b=(np.where(u,S.band(z,u,20,60,P),0) for z in (A,B)); va,vb,vab=(lmean(z,u,q/P) for z in (a*a,b*b,a*b))
    r=vab/np.sqrt(np.maximum(va*vb,1e-12)); g=np.clip(np.sqrt(np.maximum(vb,0)/np.maximum(va,1e-9)),0,cap)
    trust=np.clip((r-rmin)/0.3,0,1)*np.clip(G(u.astype(np.float32),10/P)*2-1,0,1)
    from scipy.ndimage import zoom
    up=lambda z:zoom(z.astype(np.float32),4,order=1,grid_mode=True,mode='nearest'); K=up(g*trust); lo=up(lmean(A,u,15/P))
    f=np.where(use,tp,lo).astype(np.float32); D=G(f,pre/px,truncate=3)-G(f,hp/px,truncate=3)
    ratio=np.clip(np.exp(amp*K*D),0.6,1.8); return np.clip((rgb+10)*ratio[...,None]-10,0,255),dict(r=r,g=up(g),trust=up(trust),D=D)
