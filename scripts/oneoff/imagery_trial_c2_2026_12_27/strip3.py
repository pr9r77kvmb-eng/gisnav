from south import *
import sys
n,lo,la,e0,n0=sys.argv[1],*map(float,sys.argv[2:6]); b,w,h,s2,comp,water=base((lo-.018,la-.008,lo+.018,la+.008)); px=gb.R17*math.cos(math.radians(la)); ts=S.tone(S.luma(s2)); f=f'pan/{n}.tif'; c=math.cos(math.radians(la))
sh=(e0/c,n0/c)
for q,(l,u),m in ((8,(60,400),70),(4,(40,200),30)):
    p=pan_on(f,b,w,h,sh); U=(water&(p>0)&(p<np.percentile(p[p>0],97)))[::q,::q]; A=np.where(U,S.band(np.log(np.maximum(S.gaussian_filter(p,q/2),1))[::q,::q],U,l,u,px*q),0); B=S.band(S.gaussian_filter(ts,q/2)[::q,::q],water[::q,::q],l,u,px*q)
    dx,dy,r,o=ncc(A,U,B,m,12); sh=(sh[0]+dx*q*gb.R17,sh[1]-dy*q*gb.R17); print(n,'step',q,'shift',dx*q,dy*q,'match',round(r,2),round(o,2))
p,sh=place(f,b,w,h,ts,water,px,m=20,start=sh); k=water&(p>0); t=np.log(np.maximum(p,1)); cm=S.tone(S.luma(comp))
g,i=fuse_fast(s2,t,ts,k,px); T=i['trust']; T=np.pad(T,((0,h-T.shape[0]),(0,w-T.shape[1]))); print('share with new detail',(T[k]>.25).mean().round(2))
for nm,(l,u) in {'5-10':(5,10),'10-20':(10,20),'20-40':(20,40)}.items(): x=S.band(t,k,l,u,px)[k]; print(nm,'pan vs Planet composite',round(S.corr(x,S.band(cm,k,l,u,px)[k]),2),'vs S2',round(S.corr(x,S.band(ts,k,l,u,px)[k]),2))
Image.fromarray(np.vstack([view(t,k,np.s_[::3,::3]),view(ts,water,np.s_[::3,::3])])).save(f'tmp/{n}-ov.png')
