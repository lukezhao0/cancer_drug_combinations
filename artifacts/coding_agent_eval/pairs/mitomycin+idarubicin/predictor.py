#!/usr/bin/env python3
import os
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['OMP_NUM_THREADS']='1'
os.environ['MKL_NUM_THREADS']='1'
import sys,json
import numpy as np
import pandas as pd
from sklearn.ensemble import ExtraTreesRegressor
from sklearn.metrics import pairwise_distances
from scipy.linalg import solve


def ridge(x,z,y,alpha):
    xm=x.mean(axis=0); ym=y.mean(); x=x-xm; z=z-xm
    kernel=x@x.T
    kernel.flat[::len(kernel)+1]+=alpha
    return ym+(z@x.T)@solve(kernel,y-ym,assume_a='pos')


def main(inp,out):
    from pathlib import Path
    root=Path(inp)
    spec=json.loads((root/'task.json').read_text())
    data=json.loads((root/'training.json').read_text())
    cells=pd.DataFrame(json.loads((root/'cells.json').read_text())).set_index('cellosaurus_ac')
    rows=pd.DataFrame(data['pair_training_outcomes'])
    ids=rows.cellosaurus_ac.tolist(); testids=[x['cellosaurus_ac'] for x in spec['targets']]
    train=cells.reindex(ids); test=cells.reindex(testids)
    features=[c for c in cells.columns if c.startswith('expr_')]
    x=train[features].to_numpy(dtype=float,copy=True); z=test[features].to_numpy(dtype=float,copy=True)
    means=np.nanmean(x,axis=0); means=np.where(np.isfinite(means),means,0.)
    x=np.where(np.isfinite(x),x,means); z=np.where(np.isfinite(z),z,means)
    xc=x-means; zc=z-means
    sd=xc.std(axis=0); sd=np.where(sd<1e-3,1.,sd)
    xs=xc/sd; zs=zc/sd
    lin_names=sorted(set(train.lineage.dropna().tolist())|set(test.lineage.dropna().tolist()))
    lt=np.array([[float(v==s) for s in lin_names] for v in train.lineage]); lz=np.array([[float(v==s) for s in lin_names] for v in test.lineage])
    b=pd.DataFrame(data['drug_b_other_pairs_by_line']).set_index('cellosaurus_ac').reindex(ids)
    pred=[]
    for outcome in ['synergy','killing']:
        y=rows[outcome].to_numpy(dtype=float)
        bv=pd.to_numeric(b[outcome],errors='coerce').to_numpy(dtype=float,copy=True)
        if np.isfinite(bv).sum()>=5:
            bv[~np.isfinite(bv)]=np.nanmean(bv)
            slope=np.cov(bv,y)[0,1]/max(np.var(bv,ddof=1),0.001)
            proxy=y.mean()+slope*(bv-bv.mean())
        else: proxy=y.copy()
        blend=0.5*(y+proxy)
        if outcome=='synergy':
            # Expression similarity neighborhoods and an all-feature forest.
            ds=pairwise_distances(zs,xs)
            inds3=np.argsort(ds,axis=1)[:,:3]
            inds7=np.argsort(ds,axis=1)[:,:7]
            knn=.25*(y[inds3].mean(1)+blend[inds3].mean(1)+y[inds7].mean(1)+blend[inds7].mean(1))
            forest=ExtraTreesRegressor(n_estimators=300,min_samples_leaf=3,max_features=.8,n_jobs=1,random_state=123)
            forest.fit(x,y); trees=forest.predict(z)
            line=ridge(lt,lz,blend,4.0)
            p=.25*line+.75*(.3*trees+.7*knn)
            p=y.mean()+.8*(p-y.mean())
        else:
            trees=[]
            for q in [proxy,blend]:
                cor=np.abs(xc.T@(q-q.mean()))/sd
                order=np.argsort(-cor)
                for n in [20,100]:
                    use=order[:n]
                    forest=ExtraTreesRegressor(n_estimators=300,min_samples_leaf=7,max_features=.8,n_jobs=1,random_state=123)
                    forest.fit(x[:,use],q)
                    trees.append(forest.predict(z[:,use]))
            cor=np.abs(xc.T@(blend-blend.mean()))/sd
            use=np.argsort(-cor)[:10]
            scale=np.mean(np.sum(xs[:,use]**2,axis=1))
            pridge=ridge(xs[:,use],zs[:,use],blend,10*max(scale,1e-6))
            p=.8*np.mean(trees,axis=0)+.2*pridge
        pred.append(p)
    result={ac:{'synergy':float(pred[0][i]),'killing':float(pred[1][i])} for i,ac in enumerate(testids)}
    with open(out,'w') as f:json.dump(result,f,allow_nan=False,indent=2)

if __name__=='__main__':main(sys.argv[1],sys.argv[2])
