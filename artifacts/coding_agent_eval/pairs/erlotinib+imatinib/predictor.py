#!/usr/bin/env python3
import os
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['OMP_NUM_THREADS']='1'
import sys,json
import numpy as np
import pandas as pd
from sklearn.ensemble import ExtraTreesRegressor

def feature_matrix(c,ids,cols):
 return c.reindex(ids)[cols].apply(pd.to_numeric,errors='coerce').to_numpy(float)

def prep(a,b,standard=False):
 med=np.nanmedian(a,axis=0);med=np.nan_to_num(med)
 a=np.where(np.isfinite(a),a,med);b=np.where(np.isfinite(b),b,med)
 avg=a.mean(axis=0); a=a-avg; b=b-avg
 if standard:
  sd=a.std(axis=0); sd=np.where(sd<0.25,1,sd);a=a/sd;b=b/sd
 return a,b

def kernel_pred(a,b,y,alpha):
 K=a@a.T; L=b@a.T; norm=np.mean(np.diag(K))
 if norm<1e-10:return np.full(len(b),np.mean(y))
 K=K/norm;L=L/norm
 return np.mean(y)+L@np.linalg.solve(K+alpha*np.eye(len(y)),y-np.mean(y))

def predict(indir,outfile):
 from pathlib import Path
 inp=Path(indir)
 spec=json.loads((inp/'task.json').read_text());data=json.loads((inp/'training.json').read_text());c=pd.DataFrame(json.loads((inp/'cells.json').read_text())).set_index('cellosaurus_ac');y=pd.DataFrame(data['pair_training_outcomes']).set_index('cellosaurus_ac').sort_index();tr=y.index.tolist();te=[t['cellosaurus_ac'] for t in spec['targets']]
 expr=[col for col in c if col.startswith('expr_')];mut=[col for col in c if col.startswith('mut_')];cn=[col for col in c if col.startswith('cn_') and col!='cn_source'];
 raw={k:(feature_matrix(c,tr,cols),feature_matrix(c,te,cols)) for k,cols in [('expr',expr),('mut',mut),('cn',cn)]}
 er,et=prep(*raw['expr']);es,est=prep(*raw['expr'],standard=True);ms,mst=prep(*raw['mut'],standard=True);cs,cst=prep(*raw['cn'],standard=True)
 ys=y.synergy.to_numpy(float);yk=np.minimum(y.killing.to_numpy(float),20)
 ps1=kernel_pred(er,et,ys,.1); ps2=kernel_pred(cs,cst,ys,10)
 ps=ys.mean()+.5*(.8*(ps1-ys.mean())+.2*(ps2-ys.mean()))
 # Transfer signal from imatinib's other-pair summaries, predicting those
 # summaries using molecular profiles, never using target outcomes.
 other=pd.DataFrame(data['drug_b_other_pairs_by_line']).set_index('cellosaurus_ac').reindex(tr)
 for label,weight in [('killing',.5),('synergy',.5)]:
  z=pd.to_numeric(other[label],errors='coerce').to_numpy(float); mask=np.isfinite(z)
  if mask.sum()>8:
   ztr=z[mask]; aa=es[mask]; aa=aa-aa.mean(axis=0); bb=est-es[mask].mean(axis=0)
   zpred=kernel_pred(aa,bb,ztr,1)
   coeff=np.cov(ztr,ys[mask])[0,1]/max(np.var(ztr,ddof=1),1e-8)
   ps+=weight*coeff*(zpred-ztr.mean())
 pk1=kernel_pred(es,est,yk,1);pk2=kernel_pred(ms,mst,yk,1)
 # Supervised gene selection is performed on training data only.
 cor=np.abs(es.T@(yk-yk.mean()))/np.maximum(np.sqrt(np.sum(es*es,axis=0)),1e-8);ix=np.argsort(cor)[-250:];pk3=kernel_pred(es[:,ix],est[:,ix],yk,1)
 aa=np.concatenate([es,ms,cs],axis=1);bb=np.concatenate([est,mst,cst],axis=1)
 model=ExtraTreesRegressor(n_estimators=300,min_samples_leaf=2,max_features=.3,n_jobs=1,random_state=12).fit(aa,yk);pk4=model.predict(bb)
 pk=.3*pk1+.2*pk2+.25*pk3+.25*pk4
 result={ac:{'synergy':float(s),'killing':float(k)} for ac,s,k in zip(te,ps,pk)}
 with open(outfile,'w') as f:json.dump(result,f,allow_nan=False)
if __name__=='__main__':predict(sys.argv[1],sys.argv[2])
