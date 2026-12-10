#!/usr/bin/env python3
import os
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['OMP_NUM_THREADS']='1'
os.environ['MKL_NUM_THREADS']='1'
import sys,json
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge

def main(indir,outfile):
 p=Path(indir); spec=json.loads((p/'task.json').read_text()); training=json.loads((p/'training.json').read_text()); cells=pd.DataFrame(json.loads((p/'cells.json').read_text())).set_index('cellosaurus_ac')
 rows=pd.DataFrame(training['pair_training_outcomes']).set_index('cellosaurus_ac'); ids=sorted(rows.index); targets=[t['cellosaurus_ac'] for t in spec['targets']]; y=rows.loc[ids,['synergy','killing']].values.astype(float)
 allids=ids+targets
 cncols=[k for k in cells.columns if k.startswith('cn_') and k not in ('cn_source',) and not k.startswith('cn_missing_')]; exprcols=[k for k in cells.columns if k.startswith('expr_')]
 def matrix(cols,scale):
  data=cells.reindex(allids)[cols].apply(pd.to_numeric,errors='coerce').values.astype(float); tr=data[:len(ids)]; te=data[len(ids):]; imputer=SimpleImputer(strategy='median',keep_empty_features=True); tr=imputer.fit_transform(tr);te=imputer.transform(te); mean=tr.mean(axis=0); tr-=mean;te-=mean
  if scale:
   sd=tr.std(axis=0);sd[sd<1e-5]=1;tr/=sd;te/=sd
  return tr,te
 cn,cnt=matrix(cncols,True); e,et=matrix(exprcols,False)
 # One-hot lineage; unseen lineages receive all-zero encoding.
 lin=cells.reindex(allids)['lineage'].fillna('Unknown').values; types=sorted(set(lin[:len(ids)])); l=np.array([[float(a==b) for b in types] for a in lin]); x=np.c_[cn,2*l[:len(ids)]]; xt=np.c_[cnt,2*l[len(ids):]]
 pcn=Ridge(alpha=60).fit(x,y).predict(xt)
 pexpr=Ridge(alpha=100).fit(e,y).predict(et)
 # Predict other-pair drug summaries from expression, then map these to the
 # pair's outcomes; summary rows for held-out targets are never assumed.
 a=pd.DataFrame(training['drug_a_other_pairs_by_line']).set_index('cellosaurus_ac');b=pd.DataFrame(training['drug_b_other_pairs_by_line']).set_index('cellosaurus_ac'); z=a.reindex(ids)[['synergy','killing']].values;z=np.c_[z,b.reindex(ids)[['synergy','killing']].values]; z=SimpleImputer(strategy='median',keep_empty_features=True).fit_transform(z)
 zhat=Ridge(alpha=100).fit(e,z).predict(et); paux=Ridge(alpha=30).fit(z,y).predict(zhat)
 synergy=.8*pcn[:,0]+.2*paux[:,0]
 killing=.4*pcn[:,1]+.5*pexpr[:,1]+.1*paux[:,1]
 pred={ac:{'synergy':float(s),'killing':float(k)} for ac,s,k in zip(targets,synergy,killing)}
 Path(outfile).write_text(json.dumps(pred,allow_nan=False))
if __name__=='__main__': main(sys.argv[1],sys.argv[2])
