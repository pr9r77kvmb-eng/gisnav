import cb,time,sys,numpy as np
s=sys.argv[1]
t=time.time(); i=cb.Img(s,'BAND4'); print(i.W,i.H,i.px,i.x0,i.y0,i.epsg,i.comp,i.sf,i.bits,round(i.size.sum()/1e6),'MB',time.time()-t)
t=time.time(); a=i.rows(range(0,i.H,40),threads=2); print(a.shape,i.size[::40].sum()/1e6,'MB',time.time()-t,flush=True)
np.savez('tmp/nir'+s+'.npz',a=a[:,::40],x0=i.x0,y0=i.y0,px=i.px*40,epsg=i.epsg)
