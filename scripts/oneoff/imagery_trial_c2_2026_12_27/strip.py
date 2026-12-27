"""affine from true UTM18 to filed UTM18 for the whole 2020 strip, fitted to the coast; GB model gives the start"""
import numpy as np,rasterio,json
from scipy.ndimage import gaussian_filter,map_coordinates,minimum_filter
from scipy.optimize import minimize
import gb
d=np.load('tmp/place.npz'); mos,land=d['mos'],d['land']; R=320.; Y0=3060000.
m=np.load('tmp/gbmodel.npz')
nt=rasterio.open('pan/gb_nir.tif').transform
P=m['pts']  # B row,col, A row,col (8 m, frame of gb_nir, moved by -120300,+21100)
tx=nt.c+(P[:,1]+.5)*8; ty=nt.f-(P[:,0]+.5)*8; fx=nt.c+(P[:,3]+.5)*8+120300; fy=nt.f-(P[:,2]+.5)*8-21100
X=np.stack([np.ones_like(tx),(tx-2e5)/1e5,(ty-29e5)/1e5],-1); s=np.linalg.lstsq(X,np.stack([fx,fy],-1),rcond=None)[0]
print('GB start',s.round(0).tolist())
H,W=1300,1700; yy,xx=np.mgrid[0:H,0:W]; ex=(xx+.5-400)*R; ny=Y0-(yy+.5)*R
L=np.zeros((H,W),np.float32); L[:,400:]=land
def warp(s):
    x=(s[0,0]+s[1,0]*(ex-2e5)/1e5+s[2,0]*(ny-29e5)/1e5)/R-.5; y=(Y0-(s[0,1]+s[1,1]*(ex-2e5)/1e5+s[2,1]*(ny-29e5)/1e5))/R-.5
    return map_coordinates(mos,[y,x],order=0,mode='constant')
sel=(ny>2650000)
def corr(s,sig):
    a=warp(s); ok=(a>0)&(a<420)&sel
    f=np.where(ok,(a>140)*1.,0); w=gaussian_filter(ok.astype(np.float32),sig)+1e-3
    u=gaussian_filter(f.astype(np.float32),sig)/w; v=gaussian_filter(np.where(ok,L,0),sig)/w; k=ok&(gaussian_filter(L,20)>0.02)
    return np.corrcoef(u[k],v[k])[0,1]
print('corr at GB fit',corr(s,1),'south only below 26N')
best=s
for sig,st in ((6,(3000,3000)),(2,(1000,1000)),(1,(400,400))):
    # only the terms the GB window cannot fix: how x and y move with northing
    f=lambda p:-corr(best+np.array([[0,0],[0,0],[p[0]*st[0],p[1]*st[1]]]),sig)
    r=minimize(f,[0,0],method='Nelder-Mead',options=dict(maxiter=50,initial_simplex=[[0,0],[1,0],[0,1]])); best=best+np.array([[0,0],[0,0],[r.x[0]*st[0],r.x[1]*st[1]]]); print(sig,-r.fun,(best-s)[2].round())
np.save('tmp/strip.npy',best); a=warp(best); np.save('tmp/stripmap.npy',a)
from PIL import Image
from scipy.ndimage import binary_erosion
im=np.repeat(np.clip(a/450*255,0,255)[...,None],3,-1); e=(L>0)&~binary_erosion(L>0); im[e]=(255,40,40); Image.fromarray(im.astype(np.uint8)).crop((300,700,800,1250)).resize((1000,1100)).save('tmp/strip.png')
