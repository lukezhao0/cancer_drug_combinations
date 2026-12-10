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
from sklearn.ensemble import ExtraTreesRegressor
from sklearn.decomposition import PCA

def main(indir,outfile):
    p=Path(indir)
    task=json.loads((p/'task.json').read_text())
    data=json.loads((p/'training.json').read_text())
    train=pd.DataFrame(data['pair_training_outcomes']).sort_values('cellosaurus_ac').reset_index(drop=True)
    targets=task['targets']
    cells=pd.DataFrame(json.loads((p/'cells.json').read_text())).set_index('cellosaurus_ac')
    ids=train.cellosaurus_ac.tolist()+[t['cellosaurus_ac'] for t in targets]
    c=cells.reindex(ids)
    n=len(train)
    lin=[k for k in cells.columns if k.startswith('lineage_')]
    expr=[k for k in cells.columns if k.startswith('expr_')]
    def numerical(cols):
        a=c[cols].apply(pd.to_numeric,errors='coerce').to_numpy(dtype=float)
        imp=SimpleImputer(strategy='median').fit(a[:n])
        return imp.transform(a[:n]),imp.transform(a[n:])
    l,lt=numerical(lin)
    x,xt=numerical(expr)
    sy=np.clip(train.synergy.to_numpy(dtype=float),-6,6)
    ki=np.clip(train.killing.to_numpy(dtype=float),-6,6)
    lineage=Ridge(alpha=1).fit(l,sy).predict(lt)
    forest=ExtraTreesRegressor(n_estimators=250,min_samples_leaf=5,max_features=0.5,random_state=42,n_jobs=1).fit(x,sy).predict(xt)
    sp=.75*lineage+.25*forest
    # Unsupervised expression PCs and expression nearest neighbors; both fitted only on train.
    pca=PCA(n_components=min(5,n-1,x.shape[1]),svd_solver='full').fit(x)
    pc=Ridge(alpha=100).fit(pca.transform(x),ki).predict(pca.transform(xt))
    dist=np.mean((xt[:,None,:]-x[None,:,:])**2,axis=2)
    ix=np.argsort(dist,axis=1)[:,:min(10,n)]
    near=ki[ix].mean(axis=1)
    kp=.7*pc+.3*near
    result={t['cellosaurus_ac']:{'synergy':float(s),'killing':float(k)} for t,s,k in zip(targets,sp,kp)}
    Path(outfile).write_text(json.dumps(result,allow_nan=False,indent=2))
if __name__=='__main__': main(sys.argv[1],sys.argv[2])
