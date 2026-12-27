from south import *
ll=(-74.352,22.5395,-74.309,22.5605); b,w,h,s2,comp,water=base(ll); px=gb.R17*math.cos(math.radians(22.55)); ts=S.tone(S.luma(s2)); print(w,h,'water',water.mean().round(2))
p13,s13=place('pan/ack13.tif',b,w,h,ts,water,px); p08,s08=place('pan/ack08.tif',b,w,h,ts,water,px)
k=water&(p13>0)&(p08>0); t13,t08=[np.log(np.maximum(p,1)) for p in (p13,p08)]
A,B=[np.where(k,S.band(t,k,8,40,px),0) for t in (t13,t08)]; dx,dy,c,o=ncc(A,k,B,12,5); print('13 on 08 left over px',dx,dy,round(c,2),round(o,2)); t08=np.roll(t08,(-dy,-dx),(0,1)); k=k&np.roll(k,(-dy,-dx),(0,1))
P=dict(pre=1.5,hp=6.,rmin=.3,amp=1.)
f13,i=fuse(s2,t13,ts,k,px,**P); two=(t13+t08)/2; f2,i2=fuse(s2,two,ts,k,px,**P); print('trust',i['trust'][k].mean().round(2),'gain',np.median(i['g'][k]).round(2))
Bd={'5-10':(5,10),'10-20':(10,20),'20-40':(20,40)}; rb={n:S.band(t08,k,*v,px) for n,v in Bd.items()}
for nm,a in (('bicubic',ts),('composite today',S.tone(S.luma(comp))),('one date fused',S.tone(S.luma(f13)))):
    out={}
    for n,v in Bd.items():
        x=S.band(a,k,*v,px); q=[S.corr(x[r*h//2:(r+1)*h//2,c*w//4:(c+1)*w//4][z],rb[n][r*h//2:(r+1)*h//2,c*w//4:(c+1)*w//4][z]) for r in (0,1) for c in range(4) for z in [k[r*h//2:(r+1)*h//2,c*w//4:(c+1)*w//4]] if z.mean()>.3]; out[n]=(round(S.corr(x[k],rb[n][k]),2),round(min(q),2),round(max(q),2),len(q))
    print('%-16s against the pass 5 days earlier'%nm,out,flush=True)
bx=np.s_[h//2-350:h//2+350,w//2-350:w//2+350]
np.savez('tmp/ack.npz',s2=s2,comp=comp,f13=f13,f2=f2,k=k); C=np.concatenate([x[bx] for x in (s2,comp,f13,f2)],1); Image.fromarray(np.clip(C,0,255).astype(np.uint8)).save('tmp/ack.png')
