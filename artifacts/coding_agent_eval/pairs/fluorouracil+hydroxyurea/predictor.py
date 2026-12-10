#!/usr/bin/env python3
import os
for var in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS','NUMEXPR_NUM_THREADS'): os.environ[var]='1'
import sys,json
import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.metrics.pairwise import euclidean_distances
from sklearn.linear_model import Ridge,ElasticNet
from sklearn.ensemble import ExtraTreesRegressor

def prepare(x,t,standardize=True):
    imp=SimpleImputer(strategy='median',keep_empty_features=True)
    a=imp.fit_transform(x); b=imp.transform(t)
    if standardize:
        sc=StandardScaler(); a=sc.fit_transform(a); b=sc.transform(b)
    return a,b

def main(inp,out):
    def load(n):
        with open(os.path.join(inp,n+'.json')) as f: return json.load(f)
    task=load('task'); train=load('training'); cells=pd.DataFrame(load('cells')).set_index('cellosaurus_ac')
    rows=pd.DataFrame(train['pair_training_outcomes']).set_index('cellosaurus_ac').sort_index()
    target=[t['cellosaurus_ac'] for t in task['targets']]
    X=cells.reindex(rows.index); T=cells.reindex(target)
    Y=rows[['synergy','killing']].to_numpy(dtype=float)
    summaries=pd.DataFrame(train['drug_a_other_pairs_by_line']).set_index('cellosaurus_ac').reindex(rows.index)
    # Summaries are available only on non-held-out lines. If absent, use the
    # direct pair response as a conservative substitute for that training row.
    A=summaries[['synergy','killing']].to_numpy(dtype=float).copy()
    for j in range(2):
        missing=~np.isfinite(A[:,j]); A[missing,j]=Y[missing,j]
    expr=[c for c in X.columns if c.startswith('expr_')]
    other=[c for c in X.columns if c.startswith(('cn_','mut_')) and c!='cn_source']
    ex,et=prepare(X[expr],T[expr]); raw,rawt=prepare(X[expr],T[expr],False)
    otherx,othert=prepare(X[other],T[other])
    # Two close transcriptional neighbors capture the very strong lineage and
    # drug-specific response pattern, combined with smoother global regression.
    d=euclidean_distances(et,ex); neighbors=np.argsort(d,axis=1)
    def knn(values,k): return values[neighbors[:,:min(k,len(rows))]].mean(axis=1)
    reg=Ridge(alpha=10).fit(raw,Y[:,0]).predict(rawt)
    syn_delta=(.4*(knn(A[:,0],2)-np.mean(A[:,0]))
               +.2*(knn(Y[:,0],2)-np.mean(Y[:,0]))
               +.2*(reg-np.mean(Y[:,0]))
               +.2*(knn(A[:,0],4)-np.mean(A[:,0])))
    syn=np.median(Y[:,0])+.7*syn_delta
    # CSS is less reliably predicted by expression; shrink an ensemble using
    # mutations/copy number and the fluorouracil response proxy toward median.
    dist=euclidean_distances(othert,otherx); nb=np.argsort(dist,axis=1)[:,:min(15,len(rows))]
    pknn=Y[:,1][nb].mean(axis=1)
    tree=ExtraTreesRegressor(n_estimators=100,min_samples_leaf=8,max_features=.8,n_jobs=1,random_state=42).fit(otherx,Y[:,1]); ptree=tree.predict(othert)
    ridge=Ridge(alpha=100).fit(otherx,Y[:,1]).predict(othert)
    enet=ElasticNet(alpha=2,l1_ratio=.7,max_iter=10000).fit(otherx,A[:,1]).predict(othert)
    kill=np.median(Y[:,1])+.3*(pknn-Y[:,1].mean())+.3*(ptree-Y[:,1].mean())+.2*(ridge-Y[:,1].mean())+.2*(enet-A[:,1].mean())
    pred={ac:{'synergy':float(s),'killing':float(k)} for ac,s,k in zip(target,syn,kill)}
    with open(out,'w') as f: json.dump(pred,f,allow_nan=False)
if __name__=='__main__': main(sys.argv[1],sys.argv[2])
