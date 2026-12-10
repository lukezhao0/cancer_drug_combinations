#!/usr/bin/env python3
import os
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['OMP_NUM_THREADS']='1'
import json,sys
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.stats import rankdata
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.metrics.pairwise import euclidean_distances

def main(folder,out):
    folder=Path(folder)
    spec=json.loads((folder/'task.json').read_text())
    dat=json.loads((folder/'training.json').read_text())
    cells=pd.DataFrame(json.loads((folder/'cells.json').read_text())).set_index('cellosaurus_ac')
    train=pd.DataFrame(dat['pair_training_outcomes']).set_index('cellosaurus_ac')
    ids=train.index.tolist(); tids=[x['cellosaurus_ac'] for x in spec['targets']]
    xcols=[c for c in cells.columns if c.startswith('expr_')]
    x=cells.loc[ids,xcols].apply(pd.to_numeric,errors='coerce').to_numpy(dtype=float)
    xt=cells.loc[tids,xcols].apply(pd.to_numeric,errors='coerce').to_numpy(dtype=float)
    im=SimpleImputer().fit(x);x=im.transform(x);xt=im.transform(xt)
    sc=StandardScaler().fit(x);z=np.clip(sc.transform(x),-4,4);zt=np.clip(sc.transform(xt),-4,4)
    lines=cells.loc[ids,'lineage'].to_numpy(dtype=object);lt=cells.loc[tids,'lineage'].to_numpy(dtype=object)
    L=(lines[:,None]==lines[None,:]).astype(float);Lv=(lt[:,None]==lines[None,:]).astype(float)
    def summary(key,col):
        df=pd.DataFrame(dat.get(key,[]))
        if not len(df):return np.zeros(len(ids))
        vals=pd.to_numeric(df.set_index('cellosaurus_ac').reindex(ids)[col],errors='coerce').to_numpy(dtype=float)
        return np.where(np.isfinite(vals),vals,np.nanmedian(vals) if np.any(np.isfinite(vals)) else 0.)
    sa=summary('drug_a_other_pairs_by_line','synergy')
    ka=summary('drug_a_other_pairs_by_line','killing')
    kb=summary('drug_b_other_pairs_by_line','killing')
    def rbf(y,selector,n,bw,reg):
        corr=np.abs(z.T@(selector-selector.mean()))/np.sqrt((z*z).sum(axis=0)+1e-5)
        idx=np.argsort(corr)[-n:];a=z[:,idx];b=zt[:,idx];dim=len(idx)
        K=np.exp(-bw*euclidean_distances(a,a,squared=True)/dim)
        Kv=np.exp(-bw*euclidean_distances(b,a,squared=True)/dim)
        return y.mean()+Kv@np.linalg.solve(K+reg*np.eye(len(y)),y-y.mean())
    sy=train.synergy.to_numpy(dtype=float); ky=train.killing.to_numpy(dtype=float)
    ps1=rbf(sy,rankdata(sy)+rankdata(sa),30,.25,1)
    ps2=rbf(sy,sa,100,.25,1)
    sel=np.abs(z.T@(sy-sy.mean()))/np.sqrt((z*z).sum(axis=0)+1e-5);idx=np.argsort(sel)[-100:]
    a=z[:,idx];b=zt[:,idx]
    K=a@a.T/len(idx); Kv=b@a.T/len(idx)
    ps3=sy.mean()+(Kv+.5*Lv)@np.linalg.solve(K+.5*L+3*np.eye(len(sy)),sy-sy.mean())
    ps=.6*ps1+.2*ps2+.2*ps3
    pk1=rbf(ky,ky,100,1,.1)
    pk2=rbf(ky,ky,30,.25,1)
    pk3=rbf(ky,rankdata(ky)+rankdata((ka+kb)/2),100,1,.1)
    pk=.4*pk1+.3*pk2+.3*pk3
    res={ac:{'synergy':float(s),'killing':float(k)} for ac,s,k in zip(tids,ps,pk)}
    Path(out).write_text(json.dumps(res,allow_nan=False))
if __name__=='__main__':main(sys.argv[1],sys.argv[2])
