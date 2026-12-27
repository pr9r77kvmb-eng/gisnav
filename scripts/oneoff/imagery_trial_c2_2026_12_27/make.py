"""One area or site: today's picture with CBERS-4A 2020-11-19 detail. make.py runs the sites (score) or the areas."""
import sys,json,numpy as np,rasterio
from pathlib import Path
from scipy.ndimage import zoom,uniform_filter
from fuse import *
from reg2 import ncc
def nccs(A,U,B,m,ex):
    n=(A.shape[0]+m,A.shape[1]+m); F=np.fft.rfft2; f=np.where(U,A,0); c=np.fft.irfft2(F(B,n)*np.conj(F(f,n)),n); e=np.fft.irfft2(F(B*B,n)*np.conj(F(U.astype(np.float32),n)),n)
    c=c/np.sqrt(np.maximum(e,1e-3*e.max())*(f**2).sum()); c=np.roll(c,(m,m),(0,1))[:2*m+1,:2*m+1]; iy,ix=np.unravel_index(c.argmax(),c.shape); p=float(c[iy,ix]); o=c.copy(); o[max(0,iy-ex):iy+ex+1,max(0,ix-ex):ix+ex+1]=-1
    if not(0<iy<2*m and 0<ix<2*m): return 0,0,0,1
    v=lambda a,b,d:0.5*(a-d)/(a-2*b+d) if a-2*b+d else 0
    return ix-m+v(c[iy,ix-1],p,c[iy,ix+1]),iy-m+v(c[iy-1,ix],p,c[iy+1,ix]),p,float(o.max())
REF=np.load('tmp/refnir.npy')
SETTING=dict(pre=1.5,hp=6.,rmin=.3,amp=1.0); START=(64.5,14.3)
def s2nir(st,b,w,h):
    x=np.linspace(b[0],b[2],w//4+1)[:-1]+(b[2]-b[0])/(w//4)/2; y=np.linspace(b[3],b[1],h//4+1)[:-1]-(b[3]-b[1])/(h//4)/2
    gx,gy=np.meshgrid(x,y); ux,uy=st.t.transform(gx,gy); v=map_coordinates(REF,[(st.nt.f-uy)/8-.5,(ux-st.nt.c)/8-.5],order=1,mode='constant')
    return zoom(v,4,order=1)[:h,:w]
def clouds(nir,ref,water,px):
    """what is brighter in the infrared than Sentinel-2's median allows, and its shadow side"""
    n=G(nir,4/px); r=G(ref,4/px); ok=water&(nir>0)&(ref>0)
    # clear water nearby (20th percentile within about 1.6 km), not of the whole picture
    q=32; H,W=n.shape[0]//q,n.shape[1]//q; e=np.where(ok,n-np.maximum(r-60,0)*0.11,np.nan)[:H*q:4,:W*q:4].reshape(H,8,W,8).transpose(0,2,1,3).reshape(H,W,64); m=int(800/px/q); L=np.zeros((H,W),np.float32)
    al=e[np.isfinite(e)]; fb=np.percentile(al,20) if al.size else 50.
    for i in range(H):
        for j in range(W):
            v=e[max(0,i-m):i+m+1,max(0,j-m):j+m+1]; v=v[np.isfinite(v)]; L[i,j]=np.percentile(v,20) if v.size>200 else fb
    L=np.minimum(L,fb+14); base=zoom(L,q,order=1,grid_mode=True,mode='nearest'); base=np.pad(base,((0,n.shape[0]-H*q),(0,n.shape[1]-W*q)),mode='edge')
    lim=base+14+np.maximum(r-60,0)*0.11
    return binary_opening((n>lim)&(nir>0),iterations=2)
def make(st,b,w,h,rgb,water,px,plane=None,log=None):
    lum=S.luma(rgb); ts=S.tone(lum); nir=st.read('nir',b,w,h); cl=clouds(nir,s2nir(st,b,w,h),water,px); near=G(maximum_filter(cl[::4,::4],int(2*25/px/4)+1).astype(np.float32),1)
    near=zoom(near,4,order=1)[:h,:w]>.3
    def tone(sh):
        pan=st.read('pan',b,w,h,shift=sh); use=water&(pan>0)&~near; return np.log(np.maximum(pan,1)),use
    tp,use=tone(START)
    # shadows: the picture's 100 m brightness against Sentinel-2's, far below what the place as a whole shows
    for _ in range(3):
        q=2; A=np.where(use,S.band(tp,use,12,60,px),0)[::q,::q]; B=np.where(water,S.band(ts,water,12,60,px),0)[::q,::q]; U=use[::q,::q]
        n=min(512,A.shape[0],A.shape[1]); P=[]
        for r in range(0,A.shape[0]-n+1,max(n//2,1)):
            for c in range(0,A.shape[1]-n+1,max(n//2,1)):
                s=np.s_[r:r+n,c:c+n]
                if U[s].mean()<.2: continue
                dx,dy,p,o=nccs(A[s],U[s],B[s],14,6)
                if p>.25 and p>2*o: P.append((1,(c+n/2)*q/1000,(r+n/2)*q/1000,dx*q*gb.R17,-dy*q*gb.R17))
        P=np.array(P)
        if not len(P): return None
        X=np.c_[P[:,:3],P[:,1]**2,P[:,1]*P[:,2],P[:,2]**2] if len(P)>40 else P[:,:3] if len(P)>7 else P[:,:1]; sol=np.linalg.lstsq(X,P[:,3:],rcond=None)[0]; e=np.hypot(*(X@sol-P[:,3:]).T); k=e<=max(3,2.5*np.median(e)); sol=np.linalg.lstsq(X[k],P[k][:,3:],rcond=None)[0]; e=np.hypot(*(X[k]@sol-P[k][:,3:]).T)
        if log is not None: log.append(dict(windows=len(P),used=int(k.sum()),shift_mean=np.round(P[k][:,3:].mean(0),1).tolist(),residual_m=round(float(np.median(e))*.895,2)))
        # one read with the shift varying: work in 8 x 8 cells
        off=globals().setdefault('_o',{}); 
        base=off.get('sh',np.zeros((6,2))) if _ else np.zeros((6,2)); full=np.zeros((6,2)); full[:sol.shape[0]]=sol; full=full+base; off['sh']=full
        f=lambda ii,jj:tuple(START[m]+full[0,m]+full[1,m]*jj/1000+full[2,m]*ii/1000+full[3,m]*jj*jj/1e6+full[4,m]*jj*ii/1e6+full[5,m]*ii*ii/1e6 for m in (0,1))
        i,j=np.mgrid[0:h,0:w].astype(np.float32); se,sn=f(i,j)
        fx,fy=st.coords(b,w,h); ux0,uy0=st.t.transform((b[0]+b[2])/2,(b[1]+b[3])/2); ue=st.t.transform((b[0]+b[2])/2+1000,(b[1]+b[3])/2); un=st.t.transform((b[0]+b[2])/2,(b[1]+b[3])/2+1000); J=[(ue[0]-ux0)/1000,(ue[1]-uy0)/1000,(un[0]-ux0)/1000,(un[1]-uy0)/1000]; c=(fx-se*J[0]-sn*J[2]-st.pt.c)/2-.5; r=(st.pt.f-(fy-se*J[1]-sn*J[3]))/2-.5
        pan=map_coordinates(st.pan,[r,c],order=1,mode='constant'); use=water&(pan>0)&~near; tp=np.log(np.maximum(pan,1))
    # shadow: darker than the bottom seen by Sentinel-2 explains, against the kilometre round it (on every 8th pixel)
    P8=8*px; u=use[::8,::8]; t,z=G(np.where(use,tp,0).astype(np.float32),4)[::8,::8]/np.maximum(G(use.astype(np.float32),4)[::8,::8],.01),G(ts,4)[::8,::8]; t=np.where(u,t,0); z=np.where(u,z,0)
    k=500/P8; mt,mz=lmean(t,u,k),lmean(z,u,k); slope=np.clip((lmean(t*z,u,k)-mt*mz)/np.maximum(lmean(z*z,u,k)-mz*mz,1e-4),0,1.2)
    d=t-mt-slope*(z-mz); sd=np.sqrt(np.maximum(lmean(d*d,u,k),0)); sha=u&(G(np.where(u,d,0).astype(np.float32),15/P8)<-np.maximum(.12,1.5*sd)); sha=zoom(maximum_filter(sha,3).astype(np.float32),8,order=1,grid_mode=True,mode='nearest')
    sha=np.pad(sha,((0,max(0,h-sha.shape[0])),(0,max(0,w-sha.shape[1]))),mode='edge')[:h,:w]>.4; use=use&~sha
    a,i=fuse_fast(rgb,tp,ts,use,px,**SETTING)
    return a,use,i,cl,sha
COS=.894
if __name__=='__main__':
    st=gb.Strip(model='tmp/gbwest.npz'); from concurrent.futures import ThreadPoolExecutor
    def tot(r,k,kind='dark'): return sum(c[k] for c in r['patches'][kind].values())
    for k in ('gb-s-heads','gb-s-reef'):
        s=S.Site(Path(gb.T+'open/'+k)); log=[]; a,use,i,cl,sha=make(st,s.bounds,s.w,s.h,s.today,s.water,s.px,log=log); r=s.score(np.rint(a)); C=S.band(s.truth,s.water,5,30,s.px)
        print(k,log,'use',round(use.sum()/s.water.sum(),2),'cloud',round((cl&s.water).sum()/s.water.sum(),2),'shadow',round(sha.sum()/s.water.sum(),2),'found',tot(r,'found'),'inv',tot(r,'invented'),'made',tot(r,'made up'),'pale',tot(r,'found','pale'),tot(r,'invented','pale'),tot(r,'made up','pale'),'r',r['detail']['5-20']['r'],r['colour'],r['seams'],flush=True)
