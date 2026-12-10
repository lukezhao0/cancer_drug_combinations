#!/usr/bin/env python3
import os
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['OMP_NUM_THREADS']='1'
import json, sys
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.feature_selection import SelectKBest, f_regression
from sklearn.linear_model import Ridge

def main(input_dir, output_file):
    root=Path(input_dir)
    spec=json.loads((root/'task.json').read_text())
    training=json.loads((root/'training.json').read_text())
    cells=pd.DataFrame(json.loads((root/'cells.json').read_text())).set_index('cellosaurus_ac')
    labels=pd.DataFrame(training['pair_training_outcomes']).set_index('cellosaurus_ac').sort_index()
    targets=[t['cellosaurus_ac'] for t in spec['targets']]
    expr=[k for k in cells.columns if k.startswith('expr_')]
    x=cells.loc[labels.index,expr].astype(float).to_numpy(copy=True)
    z=cells.reindex(targets)[expr].astype(float).to_numpy(copy=True)
    x[~np.isfinite(x)]=np.nan; z[~np.isfinite(z)]=np.nan
    imputer=SimpleImputer(strategy='median',keep_empty_features=True)
    x=imputer.fit_transform(x); z=imputer.transform(z)
    ys=labels['synergy'].to_numpy(dtype=float)
    yk=labels['killing'].to_numpy(dtype=float)
    def selected(y,k,alpha):
        selector=SelectKBest(f_regression,k=min(k,x.shape[1]))
        xx=selector.fit_transform(x,y); zz=selector.transform(z)
        return Ridge(alpha=alpha).fit(xx,y).predict(zz)
    syn=0.5*selected(ys,3,100)+0.5*selected(ys,300,1000)
    kill=0.3*selected(yk,1,10)+0.7*Ridge(alpha=100).fit(x,yk).predict(z)
    result={a:{'synergy':float(s),'killing':float(k)} for a,s,k in zip(targets,syn,kill)}
    Path(output_file).write_text(json.dumps(result,allow_nan=False))

if __name__=='__main__': main(sys.argv[1],sys.argv[2])
