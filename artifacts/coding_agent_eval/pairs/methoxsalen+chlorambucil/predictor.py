#!/usr/bin/env python3
import os
os.environ.setdefault('OPENBLAS_NUM_THREADS','1')
os.environ.setdefault('OMP_NUM_THREADS','1')
import json, sys
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.feature_selection import SelectKBest, f_regression
from sklearn.ensemble import ExtraTreesRegressor
from sklearn.linear_model import Ridge
import warnings
warnings.filterwarnings('ignore', category=UserWarning)

def preprocess(train, test):
    imputer=SimpleImputer(strategy='median',keep_empty_features=True)
    train=imputer.fit_transform(train); test=imputer.transform(test)
    scale=StandardScaler()
    return scale.fit_transform(train), scale.transform(test)

def sel_ridge(x, xt, y, alpha=100, k=10):
    sel=SelectKBest(f_regression,k=min(k,x.shape[1]))
    a=sel.fit_transform(x,y); b=sel.transform(xt)
    return Ridge(alpha=alpha).fit(a,y).predict(b)

def main(indir, output):
    p=Path(indir)
    spec=json.loads((p/'task.json').read_text())
    data=json.loads((p/'training.json').read_text())
    cells=pd.DataFrame(json.loads((p/'cells.json').read_text())).set_index('cellosaurus_ac')
    train=pd.DataFrame(data['pair_training_outcomes']).set_index('cellosaurus_ac').sort_index()
    targets=[r['cellosaurus_ac'] for r in spec['targets']]
    expr=[c for c in cells.columns if c.startswith('expr_')]
    mutcn=[c for c in cells.columns if c.startswith('mut_') or (c.startswith('cn_') and not c.startswith('cn_missing'))]
    def matrices(cols):
        f=cells.reindex(list(train.index)+targets)[cols].apply(pd.to_numeric,errors='coerce').to_numpy(dtype=float)
        return preprocess(f[:len(train)],f[len(train):])
    x, xt=matrices(expr)
    xm, xmt=matrices(mutcn)
    ys=train['synergy'].to_numpy(float); yk=train['killing'].to_numpy(float)
    forest=ExtraTreesRegressor(n_estimators=300,min_samples_leaf=5,max_features=.8,n_jobs=1,random_state=12).fit(x,ys)
    syn=.5*forest.predict(xt)+.5*Ridge(alpha=100).fit(xm,ys).predict(xmt)
    direct=(sel_ridge(x,xt,yk,alpha=50)+sel_ridge(x,xt,yk,alpha=100))/2
    auxiliary=pd.DataFrame(data['drug_b_other_pairs_by_line']).set_index('cellosaurus_ac').reindex(train.index)
    good=auxiliary['killing'].notna().to_numpy()
    if good.sum()>=15:
        ya=auxiliary.loc[good,'killing'].to_numpy(float)
        # All feature selection and scaling are training-only; fit again on rows with auxiliary measurements.
        if good.all(): xa,xat=x,xt
        else:
            raw=cells.reindex(list(train.index[good])+targets)[expr].apply(pd.to_numeric,errors='coerce').to_numpy(dtype=float)
            xa,xat=preprocess(raw[:good.sum()],raw[good.sum():])
        pa=sel_ridge(xa,xat,ya,alpha=100)
        bridge=Ridge(alpha=1).fit(ya[:,None],yk[good])
        kill=.75*direct+.25*bridge.predict(pa[:,None])
    else:
        kill=direct
    pred={ac:{'synergy':float(s), 'killing':float(k)} for ac,s,k in zip(targets,syn,kill)}
    Path(output).write_text(json.dumps(pred,allow_nan=False))
if __name__=='__main__': main(sys.argv[1],sys.argv[2])
