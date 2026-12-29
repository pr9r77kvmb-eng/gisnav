"""Every date of the five squares: cloud and glint over their water, from a 320 m overview -> dates5.json, parts.pkl."""
import json,os,time,numpy as np,concurrent.futures as cf,rasterio,shapely,geopandas as gpd
from rasterio.features import rasterize
from shapely.geometry import shape
from gisnav.imagery import s2,bahamas as B
W=os.environ['W']; T5=['17QNG','17RPL','17RPJ','17RPK','18QTK']
p=s2.plan(cache_only=True,job=B.S2_JOB); mask=B.masks(cache_only=True)['s2']
sq={c:s2.median_square(c,B.S2_JOB) for c in sorted(p['tiles'])}
parts=s2.owned_parts(mask,{c:(v[0],v[1]) for c,v in sq.items()})
import pickle; pickle.dump({c:parts[c] for c in parts},open(W+'/parts.pkl','wb'))
J=s2.Job(region='bahamas',name='-1259',since='2024-01-01T00:00:00Z',max_cloud=25.0)
F=32
def scan(c):
    its=[i for i in s2.search(list(parts[c].bounds),'2026-12-28T00:00:00Z',J) if i['grid']==c]
    epsg,box,tr,w,h=sq[c]; n=w//F
    m=rasterize([gpd.GeoSeries([parts[c]],crs=4326).to_crs(epsg).iloc[0]],out_shape=(n,n),transform=rasterio.transform.from_bounds(*box.bounds,n,n),fill=0).astype(bool)
    def one(i):
        for k in range(3):
            try:
                with rasterio.Env(**s2.GDAL_ENV):
                    with s2._open(i['tci']) as d: t=d.read(out_shape=(3,n,n))
                    with s2._open(i['scl']) as d: s=d.read(1,out_shape=(n,n))
                v=t[:,m]; q=s[m]; data=v.max(0)>0; ok=data&~np.isin(q,s2.CLOUD_SCL)
                return {**{k:i[k] for k in('id','date','cloud','tci','scl')},'nodata':float(1-data.mean()),'bad':float((data&~ok).mean()),'red10':float(np.percentile(v[0][ok],10)) if ok.sum()>50 else 255.,'red50':float(np.median(v[0][ok])) if ok.sum()>50 else 255.}
            except Exception as e: err=e; time.sleep(4)
        return {'id':i['id'],'err':str(err)}
    with cf.ThreadPoolExecutor(6) as ex: return c,list(ex.map(one,its))
with cf.ThreadPoolExecutor(3) as ex: r=dict(ex.map(scan,T5))
json.dump(r,open(W+'/dates5.json','w'))
for c,v in r.items():
    v=[q for q in v if 'err' not in q]; used={s['id'] for s in p['tiles'][c]['scenes']}
    print(c,len(v),'used now:',[(q['date'],q['red10'],round(q['bad'],3),round(q['nodata'],2)) for q in v if q['id'] in used])
    g=sorted([q for q in v if q['bad']<0.10 and q['red10']<=14],key=lambda q:q['bad'])
    print('   good:',len(g),[(q['date'],q['red10'],q['red50'],round(q['bad'],3),round(q['nodata'],2)) for q in g[:30]])
