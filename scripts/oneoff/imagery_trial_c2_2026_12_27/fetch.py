"""fetch SCENE BAND lon0 lat0 lon1 lat1 dE dN out [rows start stop]: whole-swath-cut window to GeoTIFF at its filed place moved by (-dE,-dN) m"""
import sys,time,cb,numpy as np,rasterio
from rasterio.transform import from_origin
from pyproj import Transformer
def main(sc,band,l0,b0,l1,b1,dE,dN,out,threads=3):
    i=cb.Img(sc,band); t=Transformer.from_crs(4326,i.epsg,always_xy=True)
    P=[t.transform(x,y) for x in (l0,l1) for y in (b0,b1)]
    xs=[p[0]+dE for p in P]; ys=[p[1]+dN for p in P]
    c0=max(0,int((min(xs)-i.x0)/i.px)); c1=min(i.W,int((max(xs)-i.x0)/i.px)+1); r0=max(0,int((i.y0-max(ys))/i.px)); r1=min(i.H,int((i.y0-min(ys))/i.px)+1)
    mb=i.size[r0:r1].sum()/1e6; print(out,'rows',r0,r1,'cols',c0,c1,round(mb),'MB',flush=True); t0=time.time()
    a=i.rows(range(r0,r1),c0,c1,threads,group=64 if i.px<4 else 200)
    with rasterio.open(out,'w',driver='GTiff',height=a.shape[0],width=a.shape[1],count=1,dtype='int16',crs=i.epsg,transform=from_origin(i.x0+c0*i.px-dE,i.y0-r0*i.px-dN,i.px,i.px),nodata=0,compress='deflate',predictor=2,tiled=True) as d: d.write(a,1); d.update_tags(url=i.url,moved_m=f'{-dE},{-dN}')
    print(out,a.shape,round(time.time()-t0),'s',round(mb/(time.time()-t0),2),'MB/s nodata',round(float((a==0).mean()),3),flush=True)
if __name__=='__main__':
    a=sys.argv; main(a[1],a[2],*map(float,a[3:9]),a[9])
