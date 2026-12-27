import numpy as np,rasterio,sys
from scipy.ndimage import gaussian_filter,maximum_filter
with rasterio.open('pan/gb_nir.tif') as d: a=d.read(1).astype(np.float32); tr=d.transform
b=np.load('tmp/refnir.npy'); px=8.
def ncc(A,okA,B,m,ex=6):
    """best shift of A onto B, plain masked correlation of high-passed pictures, +-m px"""
    n=(A.shape[0]+m,A.shape[1]+m); F=np.fft.rfft2; 
    f=np.where(okA,A,0); c=np.fft.irfft2(F(B,n)*np.conj(F(f,n)),n); e=np.fft.irfft2(F(B*B,n)*np.conj(F(okA.astype(np.float32),n)),n)
    c=c/np.sqrt(np.maximum(e,1e-3*e.max())*(f**2).sum()); c=np.roll(c,(m,m),(0,1))[:2*m+1,:2*m+1]
    iy,ix=np.unravel_index(c.argmax(),c.shape); o=c.copy(); o[max(0,iy-ex):iy+ex+1,max(0,ix-ex):ix+ex+1]=-1
    return ix-m,iy-m,float(c[iy,ix]),float(o.max())
if __name__=='__main__':
  pass
if 0:
  q=4; H,W=[v//q*q for v in a.shape]; dn=lambda z:z[:H,:W].reshape(H//q,q,W//q,q).mean((1,3))
  A,B=dn(a),dn(b); cl=(A>420)|(A<=0); ok=~(maximum_filter(cl,5))
  la=np.log(np.clip(A,40,420)); lb=np.log(np.clip(B,100,4000))
  fl=float(np.median(la[ok])); la=np.where(ok,la,fl)
  hp=lambda z:z-gaussian_filter(z,25)
  print('coarse (px of 32 m)',ncc(hp(la),ok,hp(lb),90))
  dx,dy,_,_=ncc(hp(la),ok,hp(lb),90)
  np.save('tmp/coarse.npy',[dx*32,dy*32])
