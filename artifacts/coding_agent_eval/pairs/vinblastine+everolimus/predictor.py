#!/usr/bin/env python3
import os
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['OMP_NUM_THREADS']='1'
import sys, json
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.ensemble import ExtraTreesRegressor

def main(inp,out):
 inp=Path(inp)
 def load(f): return json.loads((inp/f).read_text())
 spec=load('task.json'); data=load('training.json')
 cells=pd.DataFrame(load('cells.json')).set_index('cellosaurus_ac')
 pair=pd.DataFrame(data['pair_training_outcomes']).set_index('cellosaurus_ac').sort_index()
 target=pd.DataFrame(spec['targets']).set_index('cellosaurus_ac')
 expr=[c for c in cells.columns if c.startswith('expr_')]
 # Restrict learned transforms to outcome-providing training lines.
 aids=pd.DataFrame(data['drug_a_other_pairs_by_line']).set_index('cellosaurus_ac')
 common=aids.index.intersection(cells.index)
 allids=pair.index.union(common,sort=False)
 im=SimpleImputer(strategy='median')
 x=im.fit_transform(cells.loc[allids,expr].astype(float))
 xt=im.transform(cells.loc[target.index,expr].astype(float))
 X=pd.DataFrame(x,index=allids); xp=X.loc[pair.index].values
 y=pair[['synergy','killing']].to_numpy(dtype=float)
 # Predict the vinblastine other-pairs summary from molecular features. Its
 # other-drug mean is then calibrated to the pair using pair-training lines.
 a_ids=common[np.isfinite(aids.loc[common,'synergy'].astype(float))]
 aX=X.loc[a_ids].values; aY=aids.loc[a_ids,'synergy'].values.astype(float)
 mean=aX.mean(0)
 ridge=Ridge(alpha=10000).fit(aX-mean,aY)
 ar=ridge.predict(xt-mean)
 forest=ExtraTreesRegressor(n_estimators=400,min_samples_leaf=5,max_features=.1,random_state=3,n_jobs=1)
 forest.fit(aX,aY); af=forest.predict(xt)
 mapids=pair.index.intersection(aids.index); mapids=mapids[np.isfinite(aids.loc[mapids,'synergy'].astype(float))]
 model=Ridge(alpha=10).fit(aids.loc[mapids,['synergy']].values, pair.loc[mapids,'synergy'].values)
 shift=np.median(pair.loc[mapids,'synergy'].values-model.predict(aids.loc[mapids,['synergy']].values))
 syn1=model.predict(ar.reshape(-1,1))+shift
 syn2=model.predict(af.reshape(-1,1))+shift
 direct=ExtraTreesRegressor(n_estimators=400,min_samples_leaf=4,max_features=.1,random_state=3,n_jobs=1)
 direct.fit(xp,y)
 pr=direct.predict(xt)
 # Trim the influence of extreme pair outcomes on the baseline.
 med=np.median(y,axis=0); avg=np.mean(y,axis=0)
 ps=0.4*syn1+0.4*syn2+0.2*(pr[:,0]+0.5*(med[0]-avg[0]))
 prior=med[1]
 pl=[]
 for lineage in target.lineage:
  v=pair.loc[pair.lineage==lineage,'killing'].values.astype(float)
  pl.append((v.sum()+4*prior)/(len(v)+4))
 pk=.5*np.array(pl)+.5*(pr[:,1]+.5*(med[1]-avg[1]))
 ans={ac:{'synergy':float(s),'killing':float(k)} for ac,s,k in zip(target.index,ps,pk)}
 Path(out).write_text(json.dumps(ans,allow_nan=False))
if __name__=='__main__': main(sys.argv[1],sys.argv[2])
