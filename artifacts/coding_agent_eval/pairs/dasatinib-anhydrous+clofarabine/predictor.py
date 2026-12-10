#!/usr/bin/env python3
import os, sys, json
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['OMP_NUM_THREADS']='1'
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import Ridge
from sklearn.ensemble import ExtraTreesRegressor

def main(input_dir,output_file):
 d=Path(input_dir)
 spec=json.loads((d/'task.json').read_text())
 train=json.loads((d/'training.json').read_text())
 cells=pd.DataFrame(json.loads((d/'cells.json').read_text())).set_index('cellosaurus_ac')
 rows=pd.DataFrame(train['pair_training_outcomes']).set_index('cellosaurus_ac')
 ids=list(rows.index); targets=[r['cellosaurus_ac'] for r in spec['targets']]
 y=rows[['synergy','killing']].to_numpy(dtype=float)
 summaries=[]
 for group in ['drug_a_other_pairs_by_line','drug_b_other_pairs_by_line']:
  q=pd.DataFrame(train[group]).set_index('cellosaurus_ac')
  summaries.append(q[['synergy','killing']].rename(columns=lambda x:group[5]+'_'+x))
 S=pd.concat(summaries,axis=1).reindex(ids).to_numpy(dtype=float)
 def transform(prefix):
  cols=[c for c in cells if c.startswith(prefix) and c not in ['cn_source'] and not c.startswith('cn_missing')]
  X=cells.reindex(ids)[cols].to_numpy(dtype=float); T=cells.reindex(targets)[cols].to_numpy(dtype=float)
  imp=SimpleImputer(strategy='median'); X=imp.fit_transform(X); T=imp.transform(T)
  scale=StandardScaler(); return scale.fit_transform(X),scale.transform(T)
 xc,tc=transform('cn_'); xe,te=transform('expr_'); xm,tm=transform('mut_')
 def proxy(x,t,cols,alpha,outcome):
  z=S[:,cols]; valid=np.isfinite(z).all(axis=1)
  if valid.sum()<5:
   return np.full(len(targets),np.median(y[:,outcome]))
  p=Ridge(alpha=alpha).fit(x[valid],z[valid]).predict(t).reshape(len(targets),-1)
  return Ridge(alpha=100).fit(z[valid],y[valid,outcome]).predict(p)
 # Robust mutation-tree prediction; shrink to copy-number-derived clofarabine proxy.
 ys=np.maximum(y[:,0],-7)
 sy=ExtraTreesRegressor(n_estimators=300,min_samples_leaf=5,max_features=0.5,n_jobs=1,random_state=1).fit(xm,ys).predict(tm)
 sy=.75*sy+.25*proxy(xc,tc,[3],100,0)
 # CSS proxy, using drug-response summaries from training lines only.
 kill=.75*proxy(xc,tc,[3],100,1)+.25*proxy(xe,te,[1,3],1000,1)
 # Mean-to-median shift improves MAE for skewed CSS.
 kill+=np.median(y[:,1])-np.mean(y[:,1])
 # A small pooled hematologic correction, because antileukemic agents are
 # often more active in these cancers; shrink heavily with few such lines.
 blood=rows['lineage'].isin(['Myeloid','Lymphoid']).to_numpy()
 if blood.sum()>=2 and (~blood).sum()>=3:
  delta=0.4*(np.median(y[blood,1])-np.median(y[~blood,1]))
  target_blood=np.array([t['lineage'] in ('Myeloid','Lymphoid') for t in spec['targets']])
  kill+=delta*(target_blood-blood.mean())
 out={ac:{'synergy':float(a),'killing':float(b)} for ac,a,b in zip(targets,sy,kill)}
 Path(output_file).write_text(json.dumps(out,allow_nan=False))
if __name__=='__main__':main(sys.argv[1],sys.argv[2])
