#!/usr/bin/env python3
import os
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['OMP_NUM_THREADS']='1'
os.environ['MKL_NUM_THREADS']='1'
import json, sys
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.feature_selection import f_regression
from sklearn.metrics.pairwise import euclidean_distances


def read(p):
    with open(p) as f: return json.load(f)

def fill_scale(a, b):
    a=np.array(a,dtype=float,copy=True); b=np.array(b,dtype=float,copy=True)
    a[~np.isfinite(a)]=np.nan; b[~np.isfinite(b)]=np.nan
    with np.errstate(invalid='ignore'):
        mu=np.nanmean(a,axis=0)
    mu=np.where(np.isfinite(mu),mu,0.)
    a=np.where(np.isfinite(a),a,mu); b=np.where(np.isfinite(b),b,mu)
    st=a.std(axis=0); st=np.where(st>1e-5,st,1.)
    return a,b,mu,st

def main(indir,out):
    root=Path(indir); spec=read(root/'task.json'); data=read(root/'training.json')
    cells=pd.DataFrame(read(root/'cells.json')).set_index('cellosaurus_ac')
    rows=pd.DataFrame(data['pair_training_outcomes']).set_index('cellosaurus_ac').sort_index()
    target=[r['cellosaurus_ac'] for r in spec['targets']]; ids=rows.index.tolist()
    y=rows[['synergy','killing']].to_numpy(float)
    cols=[c for c in cells.columns if c.startswith('expr_')]
    X=cells.loc[ids,cols].apply(pd.to_numeric,errors='coerce').to_numpy(float)
    Xt=cells.loc[target,cols].apply(pd.to_numeric,errors='coerce').to_numpy(float)
    X,Xt,mu,st=fill_scale(X,Xt)
    a=(X-mu)/st; b=(Xt-mu)/st
    a_sqrt=(X-mu)/np.sqrt(st); b_sqrt=(Xt-mu)/np.sqrt(st)
    ym=y.mean(axis=0); med=np.median(y,axis=0)
    aux=[]; aux_tables=[]
    for key in ['drug_a_other_pairs_by_line','drug_b_other_pairs_by_line']:
        d=pd.DataFrame(data[key]).set_index('cellosaurus_ac'); aux_tables.append(d)
        r=d.reindex(ids)
        aux.extend([r['synergy'].to_numpy(float),r['killing'].to_numpy(float)])
    aux=np.array(aux).T
    def selected(auxj,n):
        ok=np.isfinite(aux[:,auxj]); n=min(n,a.shape[1])
        if ok.sum()<4: return Ridge(alpha=10000).fit(a,y).predict(b)
        fs=f_regression(a[ok],aux[ok,auxj])[0]
        fs=np.nan_to_num(fs,nan=0,posinf=1e8,neginf=0)
        ix=np.argsort(fs)[-n:]
        return Ridge(alpha=10*n).fit(a[:,ix],y).predict(b[:,ix])
    sel3_30=selected(3,30); sel3_100=selected(3,100)
    sel0_300=selected(0,300); sel1_300=selected(1,300)
    ridge_sqrt=Ridge(alpha=10*a.shape[1]).fit(a_sqrt,y).predict(b_sqrt)
    ridge_std=Ridge(alpha=10*a.shape[1]).fit(a,y).predict(b)
    # Only train the transfer model on lines with observed auxiliary summaries.
    # Validation and test targets are explicitly excluded even if summaries appear.
    auxids=sorted((set(aux_tables[0].index)|set(aux_tables[1].index)) & set(cells.index) - set(target))
    xaux=cells.loc[auxids,cols].apply(pd.to_numeric,errors='coerce').to_numpy(float)
    xaux,bt,ma,sa=fill_scale(xaux,Xt.copy())
    auxall=[]
    for d in aux_tables:
        d=d.reindex(auxids); auxall.extend([d['synergy'].to_numpy(float),d['killing'].to_numpy(float)])
    auxall=np.array(auxall).T
    # Outcome model maps observed auxiliary measurements to pair outcomes.
    auxmean=np.nanmean(aux,axis=0); auxmean=np.where(np.isfinite(auxmean),auxmean,0)
    auxtrain=np.where(np.isfinite(aux),aux,auxmean)
    auxstd=auxtrain.std(axis=0); auxstd=np.where(auxstd>1e-5,auxstd,1.)
    def transfer(power,alpha,reg):
        aa=(xaux-ma)/(sa**power); bb=(bt-ma)/(sa**power)
        pred=np.empty((len(target),4))
        for j in range(4):
            ok=np.isfinite(auxall[:,j]);
            if ok.sum()<4: pred[:,j]=auxmean[j]
            else: pred[:,j]=Ridge(alpha=alpha*len(cols)).fit(aa[ok],auxall[ok,j]).predict(bb)
        return Ridge(alpha=reg).fit((auxtrain-auxmean)/auxstd,y).predict((pred-auxmean)/auxstd)
    tr_sqrt=transfer(.5,1,10); tr_std=transfer(1,10,10); tr_raw=transfer(0,1,100)
    synergy=(sel3_30[:,0]+sel3_100[:,0]+ridge_sqrt[:,0]+tr_sqrt[:,0]+tr_std[:,0])/5
    kill=(sel0_300[:,1]+sel1_300[:,1]+tr_sqrt[:,1]+tr_raw[:,1]+ridge_std[:,1])/5
    d=euclidean_distances(b_sqrt,a_sqrt)
    k=max(1,len(ids)-2)
    nearest=np.argsort(d,axis=1)[:,:k]
    knn=y[nearest,1].mean(axis=1)
    synergy=ym[0]+1.5*(synergy-ym[0])
    killing=med[1]+1.2*(0.5*kill+0.5*knn-ym[1])
    result={ac:{'synergy':float(s),'killing':float(k)} for ac,s,k in zip(target,synergy,killing)}
    Path(out).write_text(json.dumps(result,allow_nan=False,indent=2))
if __name__=='__main__': main(sys.argv[1],sys.argv[2])
