#!/usr/bin/env python3
"""Predict dactinomycin/tamoxifen pair outcomes from cell features."""
import os
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['OMP_NUM_THREADS']='1'
import sys,json
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge


def main(indir,outfile):
 p=Path(indir)
 task=json.loads((p/'task.json').read_text())
 train=json.loads((p/'training.json').read_text())
 cells=pd.DataFrame(json.loads((p/'cells.json').read_text())).set_index('cellosaurus_ac')
 rows=pd.DataFrame(train['pair_training_outcomes']).set_index('cellosaurus_ac')
 ids=[i for i in rows.index if i in cells.index]
 target=[x['cellosaurus_ac'] for x in task['targets']]
 it=cells.index.get_indexer(ids); iv=cells.index.get_indexer(target)
 y=rows.loc[ids,['synergy','killing']].to_numpy(dtype=float)
 features=[x for x in cells.columns if x.startswith('expr_')]
 x=cells[features].apply(pd.to_numeric,errors='coerce').to_numpy(dtype=float)
 imp=SimpleImputer(strategy='median'); xx=imp.fit_transform(x[it]); zz=imp.transform(x[iv]);
 lin=pd.get_dummies(cells['lineage'].fillna('missing')).to_numpy(dtype=float)
 blood=cells['lineage'].isin(['Lymphoid','Myeloid']).to_numpy(dtype=float)[:,None]
 def matrices(scale, lw, bw):
  mean=xx.mean(axis=0); sd=xx.std(axis=0); sd[sd<0.1]=1
  div={'raw':np.ones_like(sd),'half':np.sqrt(sd),'std':sd}[scale]
  norm=np.sqrt(np.mean(np.sum(((xx-mean)/div)**2,axis=1)))
  if not np.isfinite(norm) or norm==0: norm=1.
  zall=(imp.transform(x)-mean)/div/norm
  return np.hstack([zall,lin*lw,blood*bw])
 # Ensemble regularization strengths: moderate tissue pooling for synergy,
 # stronger tissue and hematologic effects for killing.
 m1=matrices('raw',2,2); m2=matrices('raw',1,2); m3=matrices('std',2,2); m4=matrices('half',1,2)
 p1=Ridge(alpha=10).fit(m1[it],y).predict(m1[iv]); p2=Ridge(alpha=1).fit(m2[it],y).predict(m2[iv]);
 p3=Ridge(alpha=1).fit(m3[it],y).predict(m3[iv]); p4=Ridge(alpha=1).fit(m4[it],y).predict(m4[iv]);
 pred=np.column_stack([0.65*p1[:,0]+0.35*p2[:,0],0.6*p3[:,1]+0.4*p4[:,1]])
 # Proxy other-pair CSS for the two drugs using expression and lineage;
 # train the pair regression only on lines with known pair and summaries.
 a=pd.DataFrame(train['drug_a_other_pairs_by_line']); b=pd.DataFrame(train['drug_b_other_pairs_by_line'])
 if len(a) and len(b):
  a=a.set_index('cellosaurus_ac');b=b.set_index('cellosaurus_ac')
  aux=a[['killing']].rename(columns={'killing':'a'}).join(b[['killing']].rename(columns={'killing':'b'}),how='inner').dropna()
  aux=aux.loc[aux.index.intersection(cells.index)]; common=[i for i in ids if i in aux.index]
  if len(aux)>=8 and len(common)>=8:
   m=matrices('std',1,1); ia=cells.index.get_indexer(aux.index); ic=cells.index.get_indexer(common)
   predicted_aux=Ridge(alpha=1).fit(m[ia],aux[['a','b']].to_numpy()).predict(m[iv])
   transfer=Ridge(alpha=1).fit(aux.loc[common,['a','b']].to_numpy(),rows.loc[common,['synergy']].to_numpy()).predict(predicted_aux).reshape(-1)
   pred[:,0]=0.7*pred[:,0]+0.3*transfer
 result={ac:{'synergy':float(v[0]),'killing':float(v[1])} for ac,v in zip(target,pred)}
 Path(outfile).write_text(json.dumps(result,allow_nan=False))
if __name__=='__main__': main(sys.argv[1],sys.argv[2])
