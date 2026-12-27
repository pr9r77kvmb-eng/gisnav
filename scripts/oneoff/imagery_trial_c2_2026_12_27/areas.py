import sys,json,time,numpy as np,rasterio
from make import *
from rasterio.transform import from_bounds
k=sys.argv[1]; OUT=Path(gb.T+'deliver/C/cbers-2020'); OUT.mkdir(parents=True,exist_ok=True); a=gb.areas[k]; b=a['bounds_3857']; pr=dict(driver='GTiff',crs='EPSG:3857',count=3,dtype='uint8',tiled=True,compress='deflate',predictor=2,photometric='RGB')
src=gb.T+f'inputs/{k}/s2-z15.tif'; t0=time.time()
if k not in ('D1','O4','O5'):
    with rasterio.open(src) as d: v=d.read((1,2,3)); al=d.read(4)
    with rasterio.open(OUT/f'{k}.tif','w',width=v.shape[2],height=v.shape[1],transform=from_bounds(*b,v.shape[2],v.shape[1]),**pr) as d: d.write(v); d.update_tags(source='today: Sentinel-2 only, no new picture here')
    print(k,'today, alpha0',(al==0).mean().round(3)); sys.exit()
w,h=a['size_z17_px']; rgb,_=S.read_on(src,b,w,h); px=gb.R17*COS
with rasterio.open(gb.T+f'inputs/{k}/water-z15.tif') as d: water=zoom((d.read(1)>127).astype(np.float32),4,order=1)>.5
st=gb.Strip(model='tmp/gbmodel.npz' if k=='D1' else 'tmp/gbwest.npz'); log=[]
o,use,i,cl,sha=make(st,b,w,h,rgb,water,px,log=log); o=np.rint(np.clip(o,0,255)).astype(np.uint8)
with rasterio.open(OUT/f'{k}.tif','w',width=w,height=h,transform=from_bounds(*b,w,h),**pr) as d: d.write(np.moveaxis(o,-1,0)); d.update_tags(source='Sentinel-2 colour, detail CBERS-4A WPM 2020-11-19 scene 255_080 (INPE, CC BY 4.0)')
T=i['trust']*use; np.save(f'tmp/trust_{k}.npy',T[::4,::4].astype(np.float32))
r=dict(area=k,register=log,water_km2=round(water.sum()*px*px/1e6,1),share_clear=round(float(use.sum()/water.sum()),3),share_cloud=round(float((cl&water).sum()/water.sum()),3),share_with_new_detail=round(float((T>.25).sum()/water.sum()),3),mean_trust=round(float(T[water].mean()),3),gain=round(float(np.median(i['g'][T>.25])),2),seconds=round(time.time()-t0)); json.dump(r,open(f'out/{k}.json','w')); print(r)
