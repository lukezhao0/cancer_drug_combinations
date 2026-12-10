#!/usr/bin/env python3
import os
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['OMP_NUM_THREADS']='1'
os.environ['MKL_NUM_THREADS']='1'
import sys,json
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.ensemble import ExtraTreesRegressor
from sklearn.metrics import pairwise_distances

def prepare(df, cols, train, test):
    raw=df.loc[:,cols].to_numpy(dtype=float)
    a=raw[train]; b=raw[test]
    with np.errstate(all='ignore'):
        med=np.nanmedian(a,axis=0)
    med=np.nan_to_num(med)
    a=np.where(np.isfinite(a),a,med); b=np.where(np.isfinite(b),b,med)
    mu=a.mean(axis=0); sd=a.std(axis=0); sd[sd<0.1]=0.1
    return (a-mu)/sd,(b-mu)/sd

def selected_ridge(a,b,y,n):
    # univariate screening, based on training lines only
    ac=a-a.mean(axis=0); yc=y-y.mean()
    den=np.sqrt((ac**2).sum(axis=0) * (yc**2).sum())
    cor=np.divide(np.abs(ac.T@yc),den,out=np.zeros_like(den),where=den>0)
    ix=np.argsort(cor)[-min(n,a.shape[1]):]
    model=Ridge(alpha=len(ix)*5).fit(a[:,ix],y)
    return model.predict(b[:,ix])

def main():
    path=Path(sys.argv[1]); output=Path(sys.argv[2]);
    task=json.loads((path/'task.json').read_text()); tr=json.loads((path/'training.json').read_text())
    cells=pd.DataFrame(json.loads((path/'cells.json').read_text())).set_index('cellosaurus_ac')
    train=pd.DataFrame(tr['pair_training_outcomes']).sort_values('cellosaurus_ac').set_index('cellosaurus_ac')
    targets=[t['cellosaurus_ac'] for t in task['targets']]
    ti=np.array([cells.index.get_loc(x) for x in train.index]); te=np.array([cells.index.get_loc(x) for x in targets]);
    numeric=cells.select_dtypes(include='number').columns
    expr=[c for c in numeric if c.startswith('expr_')]
    mc=[c for c in numeric if c.startswith(('mut_','cn_'))]
    allcols=[c for c in numeric if c.startswith(('expr_','mut_','cn_'))]
    bio=[c for c in ['expr_TP53','expr_UPP1','expr_CDA','expr_EGFR','expr_ERBB2'] if c in cells]
    ys=train['synergy'].to_numpy(dtype=float); yk=train['killing'].to_numpy(dtype=float)
    a,b=prepare(cells,allcols,ti,te)
    forest=ExtraTreesRegressor(n_estimators=150,min_samples_leaf=15,max_features=.7,n_jobs=1,random_state=1).fit(a,ys)
    ps1=forest.predict(b)
    ab,bb=prepare(cells,bio,ti,te)
    ps2=Ridge(alpha=len(bio)).fit(ab,ys).predict(bb)
    ae,be=prepare(cells,expr,ti,te)
    ps3=selected_ridge(ae,be,ys,15)
    synergy=(ps1+ps2+ps3)/3
    am,bm=prepare(cells,mc,ti,te)
    pk1=selected_ridge(am,bm,yk,5)
    top=np.argsort(pairwise_distances(be,ae),axis=1)[:,:3]
    pk2=yk[top].mean(axis=1)
    aux=pd.DataFrame(tr['drug_b_other_pairs_by_line']).set_index('cellosaurus_ac')
    aux=aux.loc[aux.index.intersection(cells.index)]
    aux=aux[np.isfinite(aux['synergy'])]
    ai=np.array([cells.index.get_loc(x) for x in aux.index]); aa,ba=prepare(cells,expr,ai,te)
    predicted_aux=Ridge(alpha=.1*len(expr)).fit(aa,aux['synergy']).predict(ba)
    fit=pd.DataFrame({'yk':train['killing']}).join(aux[['synergy']],how='inner').dropna()
    pk3=Ridge(alpha=10).fit(fit[['synergy']].to_numpy(),fit['yk'].to_numpy()).predict(predicted_aux[:,None])
    killing=(pk1+pk2+pk3)/3
    out={k:{'synergy':float(s),'killing':float(v)} for k,s,v in zip(targets,synergy,killing)}
    output.write_text(json.dumps(out,allow_nan=False))
if __name__=='__main__': main()
