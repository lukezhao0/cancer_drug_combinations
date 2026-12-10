#!/usr/bin/env python3
"""Predict pair outcomes using molecular features and training-only responses."""
import os
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['OMP_NUM_THREADS']='1'
import sys, json
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.cross_decomposition import PLSRegression
from sklearn.ensemble import ExtraTreesRegressor

def main(folder, output):
    folder=Path(folder)
    spec=json.loads((folder/'task.json').read_text())
    data=json.loads((folder/'training.json').read_text())
    cells=pd.DataFrame(json.loads((folder/'cells.json').read_text())).set_index('cellosaurus_ac')
    rows=pd.DataFrame(data['pair_training_outcomes']).sort_values('cellosaurus_ac').set_index('cellosaurus_ac')
    tids=[t['cellosaurus_ac'] for t in spec['targets']]
    ids=list(rows.index)+tids
    c=cells.reindex(ids)
    n=len(rows); tr=np.arange(n); te=np.arange(n,len(ids))
    y=rows[['synergy','killing']].to_numpy(dtype=float)
    a=[]
    for name in ('drug_a_other_pairs_by_line','drug_b_other_pairs_by_line'):
        table=pd.DataFrame(data[name]).set_index('cellosaurus_ac').reindex(rows.index)
        a.append(table[['synergy','killing']].to_numpy(dtype=float))
    a=np.column_stack(a)
    # No target response summaries are used. Impute training-summary gaps by training means.
    avg=np.nanmean(a,axis=0); avg=np.nan_to_num(avg); a=np.where(np.isfinite(a),a,avg)
    X=c.filter(regex='^expr_').to_numpy(dtype=float)
    means=np.nanmean(X[tr],axis=0); means=np.nan_to_num(means)
    X=np.where(np.isfinite(X),X,means)
    X=X-X[tr].mean(axis=0)
    sd=X[tr].std(axis=0)
    Xh=X/np.maximum(sd,0.5)**0.5
    model=Ridge(alpha=10).fit(a,y)
    def kernel_predict(x, z, reg):
        K=x@x.T
        norm=np.mean(np.sum(x[tr]**2,axis=1))
        K=K/max(norm,1e-9)
        return z.mean(0)+K[np.ix_(te,tr)]@np.linalg.solve(K[np.ix_(tr,tr)]+reg*np.eye(n),z-z.mean(0))
    # Predicted auxiliary response, from unselected genes, captures a broad response phenotype.
    aux_ridge_syn=model.predict(kernel_predict(Xh,a,1))[:,0]
    aux_ridge_kill=model.predict(kernel_predict(Xh,a,.3))[:,1]
    # Response-guided screening is fitted only on training data, separately for each auxiliary endpoint.
    ap=np.zeros((len(te),4))
    for j in range(4):
        centered=a[:,j]-a[:,j].mean()
        score=np.abs(Xh[tr].T@centered)/(np.linalg.norm(Xh[tr],axis=0)+1e-7)
        cols=np.argsort(score)[-min(100,Xh.shape[1]):]
        ap[:,j]=kernel_predict(Xh[:,cols],a[:,j:j+1],1)[:,0]
    aux_screen_syn=model.predict(ap)[:,0]
    # Trees give a complementary nonlinear smooth auxiliary phenotype.
    forest=ExtraTreesRegressor(n_estimators=250,min_samples_leaf=2,max_features=.5,random_state=42,n_jobs=1)
    forest.fit(X[tr],a)
    aux_tree_syn=model.predict(forest.predict(X[te]))[:,0]
    synergy=.35*aux_tree_syn+.35*aux_screen_syn+.30*aux_ridge_syn
    # PLS models capture multivariate correlation between expression and auxiliary phenotypes.
    def pls_pred(x,z):
        return PLSRegression(n_components=min(3,n-1,x.shape[1]),scale=False).fit(x[tr],z).predict(x[te])
    aux_pls0=model.predict(pls_pred(X,a))[:,1]
    aux_plsh=model.predict(pls_pred(Xh,a))[:,1]
    direct_pls=pls_pred(X,y)[:,1]
    killing=.25*(aux_pls0+aux_plsh+direct_pls+aux_ridge_kill)
    result={ac:{'synergy':float(s),'killing':float(k)} for ac,s,k in zip(tids,synergy,killing)}
    Path(output).write_text(json.dumps(result,allow_nan=False,indent=2))

if __name__=='__main__': main(sys.argv[1],sys.argv[2])
