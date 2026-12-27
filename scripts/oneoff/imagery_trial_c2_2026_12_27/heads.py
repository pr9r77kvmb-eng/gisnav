from south import *
z=np.load('tmp/ack.npz'); s=np.s_[300:1836,1000:2536]; px=gb.R17*math.cos(math.radians(22.55)); k=z['k'][s]
b,w,h,s2,comp,water=base((-74.352,22.5395,-74.309,22.5605))
p08=pan_on('pan/ack08.tif',b,w,h,(-26.4/.92,79.1/.92-1.2))[s]; r=S.tone(np.zeros(1)); t08=np.log(np.maximum(p08,1)); ts=S.tone(S.luma(z['s2'][s]))
g=np.std(S.band(ts,k,20,60,px)[k])/np.std(S.band(t08,k,20,60,px)[k]); R=2*S.curvature(t08*g,k,px)[0]; N=2*S.curvature(ts,k,px)[0]
for nm in ('s2','comp','f13'):
    rows=[v for v in S.patches(S.curvature(S.tone(S.luma(z[nm][s])),k,px),k,px,1,S.TAU)[0] if k[int(v[0]),int(v[1])]]
    def conf(D,off=0):
        n=0
        for a,c,d,q in rows:
            r=int(math.ceil(max(4,.5*d)/px)); a,c=int(a),(int(c)+off)%k.shape[1]; j=[i for i,e in enumerate(S.SIZES) if .7<=e/d<=1.42]; n+=D[np.s_[j,max(0,a-r):a+r+1,max(0,c-r):c+r+1]].max()>=S.INVENTED*q
        return round(n/max(len(rows),1),2)
    print(nm,'dark patches',len(rows),'seen 5 days earlier too',conf(R),'by chance (120 m off)',conf(R,120),'already in Sentinel-2',conf(N))
