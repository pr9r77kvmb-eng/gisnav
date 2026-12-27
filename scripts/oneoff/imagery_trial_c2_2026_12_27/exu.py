from south import *
ll=(-76.40,23.94,-76.345,23.961); b,w,h,s2,comp,water=base(ll); px=gb.R17*math.cos(math.radians(23.95)); ts=S.tone(S.luma(s2)); print(w,h,'water',water.mean().round(2),flush=True)
p,sh=place('pan/exu.tif',b,w,h,ts,water,px); k=water&(p>0); t=np.log(np.maximum(p,1))
f,i=fuse(s2,t,ts,k,px,pre=1.5,hp=6.,rmin=.3,amp=1.); print('trust',i['trust'][k].mean().round(2),'share with detail',(i['trust'][k]>.25).mean().round(2),'gain',np.median(i['g'][k]).round(2))
cm=S.tone(S.luma(comp))
for n,(lo,hi) in {'10-20':(10,20),'20-40':(20,40)}.items(): x=S.band(t,k,lo,hi,px)[k]; print(n,'pan against composite (Planet)',round(S.corr(x,S.band(cm,k,lo,hi,px)[k]),2),'against S2',round(S.corr(x,S.band(ts,k,lo,hi,px)[k]),2))
Image.fromarray(np.clip(np.concatenate([x[::4,::4] for x in (s2,np.repeat(view(p,p>0,np.s_[:,:])[...,:1],3,-1),f)],0),0,255).astype(np.uint8)).save('tmp/exu_ov.png'); np.savez('tmp/exu.npz',s2=s2.astype(np.uint8),comp=comp.astype(np.uint8),f=f.astype(np.uint8),p=p,trust=i['trust'][::8,::8])
