import json,io,urllib.request,numpy as np,geopandas as gpd
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from PIL import Image
from rasterio.features import rasterize
from rasterio.transform import from_bounds
from scipy.ndimage import map_coordinates,maximum_filter
from pmtiles.reader import MmapSource,all_tiles
from pyproj import Transformer
from shapely.geometry import shape
W0,S0,E0,N0=-80.75,20.8,-72.6,27.6; D=.0025; w,h=int(round((E0-W0)/D)),int(round((N0-S0)/D)); t=from_bounds(W0,S0,E0,N0,w,h)
lat=N0-(np.arange(h)+.5)*D; lon=W0+(np.arange(w)+.5)*D; km2=(D*111.2)**2*np.cos(np.radians(lat))[:,None]*np.ones((1,w))
g=gpd.read_file('/data/gisnav/data/work/bahamas/mask/mask.gpkg',layer='shallow').to_crs(4326)
bank=rasterize(g.geometry,(h,w),transform=t).astype(bool)
print('bank km2',round(km2[bank].sum()))
# sharp today: z17 tiles of the NOAA and OrbView-3 layers, 1 m
def tiles(n):
    m=np.zeros((h,w),bool)
    with open(f'/data/gisnav/packs/bahamas/tiles/imagery-{n}.pmtiles','rb') as f:
        q=np.array([(x,y) for (z,x,y),_ in all_tiles(MmapSource(f)) if z==17])
    s=np.zeros((2**17//64,)*2) if 0 else None
    L=q[:,0]/2**17*360-180; n17=360/2**17
    la=lambda y:np.degrees(np.arctan(np.sinh(np.pi*(1-2*y/2**17))))
    X=(lon+180)/360*2**17; Y=(1-np.arcsinh(np.tan(np.radians(lat)))/np.pi)/2*2**17
    S=set(map(tuple,q.tolist())); xi=X.astype(int); yi=Y.astype(int); K={}
    for x,y in S: K.setdefault(y,set()).add(x)
    for r,y in enumerate(yi):
        if y in K: m[r]=np.isin(xi,list(K[y]))
    return m
sharp=tiles('noaa')|tiles('orbview3'); print('sharp on bank km2',round(km2[bank&sharp].sum()))
R={'Abaco and Grand Bahama':(-79.4,25.95,-76.7,27.6),'Berry Islands':(-78.3,25.3,-77.55,25.95),'Andros':(-79.3,23.6,-77.55,25.3),'Eleuthera':(-77.0,24.55,-75.9,25.8),'Exumas':(-77.2,23.3,-75.5,24.55),'Cay Sal':(-80.7,23.3,-79.3,24.2),'The south':(-76.6,20.8,-72.6,23.3)}
reg=np.full((h,w),7,np.uint8); LO,LA=np.meshgrid(lon,lat); done=np.zeros((h,w),bool)
for i,b in enumerate(R.values()):
    k=(LO>b[0])&(LO<b[2])&(LA>b[1])&(LA<b[3])&~done; reg[k]=i; done|=k
F=json.load(open(str(__import__('pathlib').Path(__file__).resolve().parents[3])+'/docs/research/data/2026-12-27-imagery-trial-C-footprints.geojson'))['features']
items={x['id']:x for x in json.load(open('tmp/wpm_wide.json'))}
src={}; per={}
import time,os
def thumb(i):
    p=f'tmp/th_{i}.png'
    for k in range(3):
        if os.path.exists(p): break
        time.sleep(4+12*k)
        try:
            u=[v['href'] for k,v in items[i]['assets'].items() if 'thumb' in k.lower()][0]
            d=urllib.request.urlopen(u,timeout=60).read(); open(p,'wb').write(d)
        except Exception as e: print(i,e,flush=True)
    return i,np.asarray(Image.open(p).convert('RGB')).astype(int)
ids=[f['properties']['id'] for f in F if f['properties']['source_key']=='CBERS-4A WPM']
th=dict(map(thumb,ids))
from scipy.ndimage import percentile_filter
def clear_of(a,thr):
    a=a.astype(np.float32); v=a>0; q=4; H,W=a.shape[0]//q*q,a.shape[1]//q*q; c=np.where(v,a,1e4)[:H,:W].reshape(H//q,q,W//q,q).min((1,3))
    b=np.kron(percentile_filter(c,20,size=9),np.ones((q,q))); b=np.pad(b,((0,a.shape[0]-H),(0,a.shape[1]-W)),mode='edge'); b=np.minimum(b,np.percentile(a[v],20)+25)
    return v,v&(maximum_filter(np.where(v&(a>b+thr),1.,0),3)<.5),float(np.median(b[v]))
THR=float(__import__('sys').argv[1]) if len(__import__('sys').argv)>1 else 25.
XX,YY=Transformer.from_crs(4326,32618,always_xy=True).transform(LO,LA)
def onnir(i):
    z=np.load('tmp/nir'+i[13:29]+'.npz'); v,c,b=clear_of(z['a'],THR); print(i,'level',b)
    rc=[(z['y0']-YY)/z['px']-.5,(XX-z['x0'])/z['px']-.5]; f=map_coordinates(v.astype(np.float32),rc,order=0,mode='constant')>.5; return f,f&~(map_coordinates(c.astype(np.float32),rc,order=0,mode='constant')>.5)
def onthumb(i):
    b=items[i]['bbox']; a=th[i]; H,W=a.shape[:2]
    c=(LO-b[0])/(b[2]-b[0])*W; r=(b[3]-LA)/(b[3]-b[1])*H; k=(c>=0)&(c<W)&(r>=0)&(r<H)
    v=np.zeros((h,w),int); v[k]=a.min(2)[r[k].astype(int),c[k].astype(int)]; f=np.zeros((h,w),bool); f[k]=a.max(2)[r[k].astype(int),c[k].astype(int)]>0
    return f,f&(v>90)
geo={f['properties']['id']:rasterize([shape(f['geometry'])],(h,w),transform=t).astype(bool) for f in F if f['properties']['verdict'].startswith('try') or f['properties']['source_key']=='CBERS-4A WPM'}
cnt=np.zeros((h,w),np.uint8)
for f in F:
    p=f['properties']; i=p['id']
    if p['source_key']=='CBERS-4A WPM':
        fo,cl=onnir(i) if p['verdict'].startswith('try') else onthumb(i); ok=(fo if p['verdict'].startswith('try') else geo[i])&~cl; per[i]=(p['verdict'],round(km2[geo[i]&bank].sum()),round(km2[ok&bank].sum()))
        if p['verdict'].startswith('try'): src['CBERS-4A south']=src.get('CBERS-4A south',False)|ok; cnt+=ok
    elif p['verdict'].startswith('try'):
        k='Maxar Mayaguana' if 'Maxar' in p['source_key'] else 'NASA 1150 mm'; src[k]=src.get(k,False)|geo[i]
s=np.load('tmp/strip.npy'); mos=np.load('tmp/place.npz')['mos']
x,y=Transformer.from_crs(4326,32618,always_xy=True).transform(LO,LA)
fx=s[0,0]+s[1,0]*(x-2e5)/1e5+s[2,0]*(y-29e5)/1e5; fy=s[0,1]+s[1,1]*(x-2e5)/1e5+s[2,1]*(y-29e5)/1e5
rc=[(3060000-fy)/320-.5,fx/320-.5]
_v,_c,_b=clear_of(mos,THR); print('strip level',_b); hi=(~_c).astype(np.float32)
v=map_coordinates(mos,rc,order=0,mode='constant'); c=map_coordinates(hi,rc,order=0,mode='constant')
src['CBERS-4A 2020, misfiled']=(v>0)&(c<.5); src['_2020 footprint']=v>0
per['2020 strip']=('new',round(km2[(v>0)&bank].sum()),round(km2[src['CBERS-4A 2020, misfiled']&bank].sum()))
for k,q in per.items(): print(k,*q)
blur=bank&~sharp; names=list(R)+['Everywhere else']; ks=[k for k in src if k[0]!='_']; allu=np.zeros((h,w),bool)
for k in ks: allu|=src[k]
out={}
for i,n in enumerate(names+['All banks']):
    k=(reg==i) if i<8 else np.ones((h,w),bool); B=km2[bank&k].sum(); L=km2[blur&k].sum()
    out[n]=dict(bank=round(B),sharp=round(100*(1-L/B),1),**{q:round(100*km2[blur&k&src[q]].sum()/L,1) for q in ks},all=round(100*km2[blur&k&allu].sum()/L,1),twodates=round(100*km2[blur&k&(cnt>1)].sum()/L,1),strip_foot=round(100*km2[blur&k&src['_2020 footprint']].sum()/L,1)); print(n,out[n])
json.dump(dict(regions=out,scenes=per),open(f'out/coverage-{THR:.0f}.json','w'),indent=1)
np.savez_compressed(f'tmp/cover-{THR:.0f}.npz',bank=bank,sharp=sharp,cnt=cnt,**{k.replace(' ','_'):v for k,v in src.items()})
