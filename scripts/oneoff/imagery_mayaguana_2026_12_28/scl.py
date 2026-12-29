"""Local cloud share per date over the Mayaguana water, from SCL blocks."""
import json,os,sys,numpy as np,concurrent.futures as cf,rasterio
from rasterio.windows import Window
from rasterio.features import rasterize
import geopandas as gpd
from gisnav.imagery import s2,bahamas as B
import shapely
W=os.environ['W']; items=[i for i in json.load(open(W+'/scenes.json')) if i['date']>='2024-01-01' and i['cloud']<30]
mask=B.masks(cache_only=True)['s2'].intersection(shapely.box(-73.20,22.20,-72.60,22.52))
win={}
def prep(g):
    it=next(i for i in items if i['grid']==g)
    with rasterio.Env(**s2.GDAL_ENV), s2._open(it['scl']) as d:
        ge=gpd.GeoSeries([mask],crs=4326).to_crs(it['epsg']).iloc[0].intersection(shapely.box(*d.bounds))
        b=ge.bounds; r0,c0=d.index(b[0],b[3]); r1,c1=d.index(b[2],b[1])
        r0,c0=max(0,r0),max(0,c0); w=Window(c0,r0,min(d.width,c1+1)-c0,min(d.height,r1+1)-r0)
        m=rasterize([ge],out_shape=(int(w.height),int(w.width)),transform=d.window_transform(w),fill=0,default_value=1).astype(bool)
        return w,m
for g in ('18QXK','18QYK'): win[g]=prep(g); print(g,win[g][0],win[g][1].sum())
def one(i):
    w,m=win[i['grid']]
    for k in range(3):
        try:
            with rasterio.Env(**s2.GDAL_ENV), s2._open(i['scl']) as d: a=d.read(1,window=w)
            v=a[m]; return {'id':i['id'],'grid':i['grid'],'date':i['date'],'nodata':float((v==0).mean()),'bad':float(np.isin(v,s2.CLOUD_SCL).mean()),'scene':i['cloud']}
        except Exception as e: err=e; import time; time.sleep(5)
    return {'id':i['id'],'grid':i['grid'],'date':i['date'],'err':str(err)}
with cf.ThreadPoolExecutor(12) as ex: r=list(ex.map(one,items))
json.dump(r,open(W+'/scl.json','w'))
by={}
for q in r:
    if 'err' in q: print(q); continue
    by.setdefault(q['date'],{})[q['grid']]=q['bad']
for d,v in sorted(by.items(),key=lambda kv:sum(kv[1].values()) if len(kv[1])==2 else 9)[:50]: print(d,{k:round(x,3) for k,x in v.items()})
