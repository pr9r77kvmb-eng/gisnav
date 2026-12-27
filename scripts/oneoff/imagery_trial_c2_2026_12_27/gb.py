"""The 2020-11-19 strip (scene 255_080) on our grid."""
import json,numpy as np,rasterio
from pyproj import Transformer
from scipy.ndimage import map_coordinates,gaussian_filter
T='/data/gisnav/data/work/bahamas/sr-trial/'; W=T+'work-C/'
R17=1.194328566955879
def basis(r,c,deg):
    r=(r-1100)/4500; c=(c-4500)/4500
    return np.stack([np.ones_like(r),r,c]+([r*r,r*c,c*c] if deg==2 else []),-1)
class Strip:
    def __init__(s,nir='pan/gb_nir.tif',pan='pan/gb_pan.tif',model='tmp/gbmodel.npz'):
        m=np.load(W+model); s.sol,s.deg=m['sol'],int(m['deg'])
        with rasterio.open(W+nir) as d: s.nir=d.read(1).astype(np.float32); s.nt=d.transform; s.crs=d.crs
        try:
            with rasterio.open(W+pan) as d: s.pan=d.read(1).astype(np.float32); s.pt=d.transform
        except Exception: s.pan=None
        s.t=Transformer.from_crs(3857,s.crs,always_xy=True)
    def coords(s,b,w,h,shift=(0,0)):
        """file coordinates (UTM as filed, moved) of the grid's pixel centres; shift = metres 3857 the picture is moved east, north"""
        # smooth: work out on a coarse mesh and interpolate
        n=33; X=np.linspace(b[0],b[2],n)-shift[0]; Y=np.linspace(b[3],b[1],n)-shift[1]
        gx,gy=np.meshgrid(X,Y); ux,uy=s.t.transform(gx,gy)
        c=(ux-s.nt.c)/8-0.5; r=(s.nt.f-uy)/8-0.5
        A=basis(r,c,s.deg)@s.sol; fx=s.nt.c+(A[...,1]+0.5)*8; fy=s.nt.f-(A[...,0]+0.5)*8
        i,j=np.mgrid[0:h,0:w].astype(np.float32); p=[(i+.5)/h*(n-1),(j+.5)/w*(n-1)]
        return map_coordinates(fx,p,order=1,mode='nearest'),map_coordinates(fy,p,order=1,mode='nearest')
    def read(s,which,b,w,h,shift=(0,0),order=1,sm=0):
        a,t=(s.pan,s.pt) if which=='pan' else (s.nir,s.nt)
        fx,fy=s.coords(b,w,h,shift); c=(fx-t.c)/t.a-0.5; r=(t.f-fy)/t.a-0.5
        r0,r1,c0,c1=max(0,int(r.min())-20),min(a.shape[0],int(r.max())+20),max(0,int(c.min())-20),min(a.shape[1],int(c.max())+20)
        z=a[r0:r1,c0:c1]; z=gaussian_filter(z,sm) if sm else z
        return map_coordinates(z,[r-r0,c-c0],order=order,mode='constant',cval=0)
areas={}
_a=json.load(open(T+'areas.json')); _a=_a if isinstance(_a,list) else _a.get('areas',_a)
for v in (_a if isinstance(_a,list) else [dict(id=k,**x) for k,x in _a.items()]): areas[v['id']]=v
