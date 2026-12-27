import numpy as np,json,matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt, matplotlib.patches as mp
from matplotlib.colors import ListedColormap
z=np.load('tmp/cover-25.npz'); E=(-80.75,-72.6,20.8,27.6)
L=np.zeros(z['bank'].shape,np.uint8); b=z['bank']
f=z['_2020_footprint']; L[b]=1; L[b&f]=2; L[b&z['CBERS-4A_2020,_misfiled']]=3; L[b&z['CBERS-4A_south']]=4; L[b&(z['cnt']>1)]=5; L[b&(z['Maxar_Mayaguana']|z['NASA_1150_mm'])]=6; L[b&z['sharp']]=7
c=['#ffffff','#d9dde2','#f3cf9f','#e07b00','#3f86d6','#0b3d91','#b3207e','#117a3d']
n=['','bank up to 18 m deep, no free sharper picture found','2020 strip, under cloud','2020 strip, clear (filed 120 km off; found in part 2)','CBERS-4A 2024-2025, one date','CBERS-4A 2025, two dates','Maxar 0.8 m (Mayaguana), NASA 1150 mm (Acklins)','sharp in the map today (NOAA, OrbView-3)']
fig,ax=plt.subplots(figsize=(11,9.6),dpi=120); ax.imshow(L,cmap=ListedColormap(c),vmin=-.5,vmax=7.5,extent=E,interpolation='nearest',aspect=1/np.cos(np.radians(24.2)))
R={'Abaco and Grand Bahama':(-79.4,25.95,-76.7,27.6),'Berry Islands':(-78.3,25.3,-77.55,25.95),'Andros':(-79.3,23.6,-77.55,25.3),'Eleuthera':(-77.0,24.55,-75.9,25.8),'Exumas':(-77.2,23.3,-75.5,24.55),'Cay Sal':(-80.7,23.3,-79.3,24.2),'The south':(-76.6,20.8,-72.6,23.3)}
for k,(x0,y0,x1,y1) in R.items(): ax.add_patch(mp.Rectangle((x0,y0),x1-x0,y1-y0,fill=False,ec='#555',lw=.8)); ax.text(x0+.04,y1-.05,k,va='top',fontsize=8.5,color='#222')
import sys; sys.path.insert(0,'.')
for v in json.load(open('../areas.json')):
    q=v['bounds_lonlat']; ax.add_patch(mp.Rectangle((q[0],q[1]),q[2]-q[0],q[3]-q[1],fill=False,ec='red',lw=1)); ax.text(q[2]+.02,q[1],v['id'],fontsize=7,color='red')
ax.legend(handles=[mp.Patch(fc=c[i],ec='#999',label=n[i]) for i in range(1,8)]+[mp.Patch(fc='none',ec='red',label='trial areas')],loc='lower left',fontsize=8,framealpha=.95)
ax.set_title('Free real pictures of 3 m or finer over the blurry banks (cloud taken out)',fontsize=11); fig.tight_layout(); fig.savefig('/data/runner/reports/gisnav-sr/C-coverage.png')
