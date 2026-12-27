"""coverage as a map layer: classes on a 0.0025 degree grid (GeoTIFF) and as simplified shapes (GeoJSON)"""
import numpy as np,rasterio,json,geopandas as gpd
from rasterio.transform import from_bounds
from rasterio.features import shapes
from scipy.ndimage import median_filter
from shapely.geometry import shape
from shapely.ops import unary_union
z=np.load('tmp/cover-25.npz'); b=z['bank']; f=z['_2020_footprint']; L=np.zeros(b.shape,np.uint8); L[b]=1; L[b&f]=2; L[b&z['CBERS-4A_2020,_misfiled']]=3; L[b&z['CBERS-4A_south']]=4; L[b&(z['cnt']>1)]=5; L[b&(z['Maxar_Mayaguana']|z['NASA_1150_mm'])]=6; L[b&z['sharp']]=7
N={1:'bank to 18 m, no free sharper picture',2:'CBERS-4A 2020-11-19, cloud',3:'CBERS-4A 2020-11-19, clear',4:'CBERS-4A 2024-2025, clear, one date',5:'CBERS-4A 2025, clear, two dates',6:'Maxar 2025 (Mayaguana) or NASA 1150 mm 2015 (Acklins)',7:'sharp in the pack today (NOAA, OrbView-3)'}
t=from_bounds(-80.75,20.8,-72.6,27.6,b.shape[1],b.shape[0]); O='/data/gisnav/data/work/bahamas/sr-trial/deliver/C/'
with rasterio.open(O+'coverage.tif','w',driver='GTiff',width=b.shape[1],height=b.shape[0],count=1,dtype='uint8',crs=4326,transform=t,nodata=0,compress='deflate') as d: d.write(L,1); d.update_tags(**{f'class_{k}':v for k,v in N.items()})
M=median_filter(L,5); fe=[]
for k in range(2,8):
    g=[shape(s) for s,v in shapes((M==k).astype(np.uint8),mask=M==k,transform=t)]; g=[x for x in g if x.area>(1.5e-4 if k<7 else 3e-5)]; u=unary_union(g).simplify(.006 if k<7 else .003)
    fe.append(dict(cls=k,name=N[k],geometry=u))
gdf=gpd.GeoDataFrame(fe,crs=4326)
gdf['geometry']=gdf.geometry.make_valid(); 
gdf.to_file(str(__import__('pathlib').Path(__file__).resolve().parents[3])+'/docs/research/data/2026-12-27-imagery-trial-C-coverage.geojson',driver='GeoJSON',COORDINATE_PRECISION=3)
