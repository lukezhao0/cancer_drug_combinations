#!/usr/bin/env python3
import os
os.environ['OPENBLAS_NUM_THREADS']='1';os.environ['OMP_NUM_THREADS']='1'
import json,sys
from pathlib import Path
import numpy as np,pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import Ridge
from sklearn.cross_decomposition import PLSRegression

def main(inputdir,output):
 p=Path(inputdir); spec=json.loads((p/'task.json').read_text()); data=json.loads((p/'training.json').read_text()); cells=pd.DataFrame(json.loads((p/'cells.json').read_text())).set_index('cellosaurus_ac')
 tr=pd.DataFrame(data['pair_training_outcomes']).set_index('cellosaurus_ac'); ids=list(tr.index); target=[r['cellosaurus_ac'] for r in spec['targets']]
 cols=[c for c in cells if c.startswith('expr_')]; A=cells.reindex(ids)[cols].to_numpy(dtype=float); B=cells.reindex(target)[cols].to_numpy(dtype=float)
 imp=SimpleImputer(strategy='median',keep_empty_features=True); A=imp.fit_transform(A);B=imp.transform(B)
 var=A.std(axis=0); scale=StandardScaler(); A=scale.fit_transform(A);B=scale.transform(B); good=var>0.25; A=A[:,good];B=B[:,good]
 # One-hot lineage features, match categories in training
 levels=sorted(set(tr.lineage)); lt=np.array([[float(s==z) for z in levels] for s in tr.lineage]);lv=np.array([[float(row.get('lineage')==z) for z in levels] for row in spec['targets']])
 def direct(y,k,alpha,lineage=0):
  cov=np.abs((A-A.mean(0)).T@(y-y.mean()))/(np.linalg.norm(A-A.mean(0),axis=0)+1e-8); ix=np.argsort(cov)[-min(k,A.shape[1]):]
  return Ridge(alpha=alpha).fit(np.column_stack([A[:,ix],lineage*lt]),y).predict(np.column_stack([B[:,ix],lineage*lv]))
 def transfer(y,table,key,k,alpha):
  z=pd.DataFrame(data[table]).set_index('cellosaurus_ac').reindex(ids)[key].to_numpy(dtype=float); valid=np.isfinite(z)
  if valid.sum()<5:return np.full(len(target),np.mean(y))
  x=A[valid]; yy=y[valid];z=z[valid]
  cov=np.abs((x-x.mean(0)).T@(z-z.mean()))/(np.linalg.norm(x-x.mean(0),axis=0)+1e-8);ix=np.argsort(cov)[-min(k,x.shape[1]):]
  zp=Ridge(alpha=alpha).fit(x[:,ix],z).predict(B[:,ix]); slope=np.cov(z,yy)[0,1]/np.var(z) if np.var(z)>1e-8 else 0
  return yy.mean()+slope*(zp-z.mean())
 y=tr.synergy.to_numpy(dtype=float)
 syn=(0.30*transfer(y,'drug_a_other_pairs_by_line','synergy',300,100)+0.20*transfer(y,'drug_a_other_pairs_by_line','synergy',10000,100)+0.25*direct(y,300,100,3)+0.25*direct(y,10000,1000,0))
 y=np.minimum(tr.killing.to_numpy(dtype=float),15)
 kill=(0.60*transfer(y,'drug_b_other_pairs_by_line','killing',10000,100)+0.20*direct(y,10000,1000,0)+0.20*PLSRegression(n_components=2,scale=False).fit(A,y).predict(B).ravel())
 kill = y.mean() + 0.5*(kill-y.mean()) + 0.5*(np.median(tr.killing.to_numpy(dtype=float))-y.mean())
 out={ac:{'synergy':float(s),'killing':float(k)} for ac,s,k in zip(target,syn,kill)}
 Path(output).write_text(json.dumps(out,allow_nan=False))
if __name__=='__main__':main(sys.argv[1],sys.argv[2])
