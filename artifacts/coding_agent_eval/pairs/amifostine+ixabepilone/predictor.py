#!/usr/bin/env python3
import json, sys
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import Ridge
from sklearn.ensemble import ExtraTreesRegressor
from sklearn.cross_decomposition import PLSRegression

def main(input_dir, output):
 p=Path(input_dir)
 spec=json.loads((p/'task.json').read_text())
 data=json.loads((p/'training.json').read_text())
 cells=pd.DataFrame(json.loads((p/'cells.json').read_text())).set_index('cellosaurus_ac')
 rows=pd.DataFrame(data['pair_training_outcomes']).set_index('cellosaurus_ac').sort_index()
 for a in ['a','b']:
  summary=pd.DataFrame(data[f'drug_{a}_other_pairs_by_line']).set_index('cellosaurus_ac').add_prefix(a+'_')
  rows=rows.join(summary)
 ids=[r['cellosaurus_ac'] for r in spec['targets']]
 cols=[x for x in cells.columns if x.startswith('expr_')]
 X=cells.reindex(rows.index)[cols].to_numpy(dtype=float); T=cells.reindex(ids)[cols].to_numpy(dtype=float)
 impute=SimpleImputer(strategy='median'); X=impute.fit_transform(X); T=impute.transform(T)
 scale=StandardScaler(); X=scale.fit_transform(X); T=scale.transform(T)
 X=np.clip(X,-4,4); T=np.clip(T,-4,4)
 lin=rows['lineage'].to_numpy(); targetlin=np.array([r['lineage'] for r in spec['targets']]); L=(lin[:,None]==lin[None,:]).astype(float); LT=(targetlin[:,None]==lin[None,:]).astype(float)
 # Heavily regularized nonlinear estimator to reduce noise in synergy labels.
 model=ExtraTreesRegressor(n_estimators=800,min_samples_leaf=8,max_features=1.0,random_state=42,n_jobs=1)
 model.fit(X,rows['synergy'].to_numpy()); synergy=model.predict(T)
 # Train on the component of killing explained by the ixabepilone-other-pair average.
 # The response summaries are unavailable for the requested targets.
 y=rows['killing'].to_numpy(); z=rows[['b_killing']].to_numpy();
 if not np.isfinite(z).all():
  z=SimpleImputer(strategy='median').fit_transform(z)
 proxy=Ridge(alpha=100).fit(z,y).predict(z)
 score=np.abs(X.T@(proxy-proxy.mean()))/np.maximum(np.sqrt((X**2).sum(axis=0)),1e-10)
 order=np.argsort(score)[::-1]
 pred=[]
 for k in [100,200,500,1000]:
  ix=order[:k]; k=len(ix); K=X[:,ix]@X[:,ix].T/k; KT=T[:,ix]@X[:,ix].T/k
  for alpha in [1.,3.]:
   pred.append(proxy.mean()+(KT+3*LT)@np.linalg.solve(K+3*L+alpha*np.eye(len(X)),proxy-proxy.mean()))
 pls=PLSRegression(n_components=3,scale=False); pls.fit(X,proxy); pred.append(pls.predict(T).ravel())
 killing=np.mean(pred,axis=0)
 result={a:{'synergy':float(s),'killing':float(k)} for a,s,k in zip(ids,synergy,killing)}
 Path(output).write_text(json.dumps(result,allow_nan=False))
if __name__=='__main__':
 main(sys.argv[1],sys.argv[2])
