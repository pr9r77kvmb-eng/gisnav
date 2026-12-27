import numpy as np,rasterio,glob,sys
from rasterio.warp import reproject,Resampling
sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[3]/'src'))
from gisnav.imagery import orbview3 as O
f=sys.argv[1]; n=int(sys.argv[2]) if len(sys.argv)>2 else 256
with rasterio.open(f) as d: a=d.read(1).astype(np.float32); tr,crs=d.transform,d.crs
px=tr.a
ref=np.zeros_like(a)
for g in sorted(glob.glob('/data/gisnav/data/work/bahamas/sdb/refl10/*.tif'))+sorted(glob.glob('/data/gisnav/data/work/bahamas/sdb/refl/*.tif')):
    if '.tmp' in g: continue
    with rasterio.open(g) as d:
        z=np.zeros_like(a)
        try: reproject(rasterio.band(d,4),z,dst_transform=tr,dst_crs=crs,resampling=Resampling.cubic,src_nodata=0,dst_nodata=0)
        except Exception as e: continue
    ref=np.where(ref>0,ref,z)
print('ref',(ref>0).mean())
np.save('tmp/refnir.npy',ref)
# coarse: whole image at 32 m
q=max(1,round(32/px)); H,W=a.shape[0]//q*q,a.shape[1]//q*q
dn=lambda z:z[:H,:W].reshape(H//q,q,W//q,q).mean((1,3))
A,B=dn(a),dn(ref); cloud=A>np.percentile(A[A>0],97)
from scipy.ndimage import gaussian_filter
A=np.minimum(A,450); B=np.minimum(B,3500)
def hp(z): return z-gaussian_filter(z,20)
dx,dy,pk=O.phase_shift(hp(A),hp(B)); print('coarse shift m',dx*32*q*px/32/q if 0 else dx*q*px,dy*q*px,pk)
