import numpy as np,rasterio,json
from scipy.ndimage import gaussian_filter,maximum_filter,map_coordinates
from reg2 import ncc
a=rasterio.open('pan/gb_nir.tif').read(1).astype(np.float32); b=np.load('tmp/refnir.npy')
la=np.log(np.clip(a,40,420)); bad=maximum_filter((a>420)|(a<=0),15); lb=np.log(np.clip(b,100,4000))
# model: A pixel (row,col) = poly(B row,col)
def basis(r,c,deg):
    r=(np.asarray(r,float)-1100)/4500; c=(np.asarray(c,float)-4500)/4500
    return np.stack([np.ones_like(r),r,c]+([r*r,r*c,c*c] if deg==2 else []),-1)
Bp=np.array([[288,2808],[1656,7572]],float); Ap=np.array([[270,2832],[1320,7518]],float)
z=(Ap[1,1]-Ap[0,1]+1j*(Ap[1,0]-Ap[0,0]))/(Bp[1,1]-Bp[0,1]+1j*(Bp[1,0]-Bp[0,0]))
f0=lambda r,c:((z*((c-Bp[0,1])+1j*(r-Bp[0,0]))).imag+Ap[0,0],(z*((c-Bp[0,1])+1j*(r-Bp[0,0]))).real+Ap[0,1])
model=f0; H,W=b.shape
for it,(n,m,deg) in enumerate(((768,110,1),(512,60,1),(384,20,2),(256,10,2))):
    pts=[]
    for r in range(-0,H-n+1,n//2):
        for c in range(0,W-n+1,n//2):
            t=lb[r:r+n,c:c+n]
            if t.std()<0.25: continue
            rr,cc=np.mgrid[r+m:r+n-m,c+m:c+n-m].astype(float) if n>2*m+100 else np.mgrid[r+m//2:r+n-m//2,c+m//2:c+n-m//2].astype(float)
            pr,pc=model(rr,cc); A=map_coordinates(la,[pr,pc],order=1,mode='constant'); k=map_coordinates(bad.astype(np.float32),[pr,pc],order=1,mode='constant',cval=1)<0.01
            if k.mean()<0.35 or A[k].std()<0.2: continue
            r0,c0=int(rr[0,0]),int(cc[0,0]); h,w=A.shape
            R=np.zeros((h+2*m,w+2*m),np.float32)+np.float32(np.median(t)); s=np.s_[max(0,r0-m):min(H,r0+h+m),max(0,c0-m):min(W,c0+w+m)]
            R[s[0].start-r0+m:s[0].stop-r0+m,s[1].start-c0+m:s[1].stop-c0+m]=lb[s]
            # place A in the centre of R
            Z=np.zeros_like(R); K=np.zeros(R.shape,bool); Z[m:m+h,m:m+w]=np.where(k,A-A[k].mean(),0); K[m:m+h,m:m+w]=k
            dx,dy,p,q=ncc(Z,K,R-R.mean(),m,(45,25,8,5)[it])
            th=(0.3,0.35,0.45,0.45)[it]
            pass
            if p>th and p-q>0.03 and max(abs(dx),abs(dy))<m-1:
                # B place = where A sits + (dx,dy)
                pr,pc=model(r0+h/2,c0+w/2); pts.append((r0+h/2+dy,c0+w/2+dx,pr,pc,p,dx,dy))
    P=np.array(pts); print('round',it,'points',len(P))
    if len(P)<4: break
    ok=np.ones(len(P),bool)
    for _ in range(8):
        X=basis(P[:,0],P[:,1],deg if ok.sum()>14 else 1); sol=np.linalg.lstsq(X[ok],P[ok][:,2:4],rcond=None)[0]; e=np.hypot(*(X@sol-P[:,2:4]).T); ok=e<max(2.0,2.5*np.median(e[ok]))
    dg=deg if X.shape[1]==6 else 1
    print('  used',ok.sum(),'residual px8m median',np.median(e[ok]).round(2),'p90',np.percentile(e[ok],90).round(2))
    model=(lambda S,g:(lambda r,c:tuple(np.moveaxis(basis(r,c,g)@S,-1,0))))(sol,dg)
np.savez('tmp/gbmodel.npz',sol=sol,deg=dg,pts=P[ok]); print(sol.round(2).tolist())
