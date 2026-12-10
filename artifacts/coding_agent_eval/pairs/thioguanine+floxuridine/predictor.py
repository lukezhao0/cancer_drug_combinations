#!/usr/bin/env python3
import os
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['OMP_NUM_THREADS']='1'
import sys,json
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import Ridge
from sklearn.ensemble import ExtraTreesRegressor


def main(input_dir,output):
    root=Path(input_dir)
    spec=json.loads((root/'task.json').read_text())
    data=json.loads((root/'training.json').read_text())
    cells=pd.DataFrame(json.loads((root/'cells.json').read_text())).set_index('cellosaurus_ac')
    df=pd.DataFrame(data['pair_training_outcomes']).sort_values('cellosaurus_ac').reset_index(drop=True)
    ids=df.cellosaurus_ac.tolist(); targets=[x['cellosaurus_ac'] for x in spec['targets']]
    ex=[x for x in cells.columns if x.startswith('expr_')]
    mut=[x for x in cells.columns if x.startswith(('mut_','cn_')) and x!='cn_source']
    lin=[x for x in cells.columns if x.startswith('lineage_')]
    columns={'expr':ex,'mut':mut,'all':ex+mut+lin}
    def matrices(mode,scale=True):
        cs=columns[mode];imp=SimpleImputer()
        X=imp.fit_transform(cells.loc[ids,cs].astype(float)); Z=imp.transform(cells.loc[targets,cs].astype(float))
        if scale:
            sc=StandardScaler();X=sc.fit_transform(X);Z=np.clip(sc.transform(Z),-5,5)
        return X,Z
    mats={(m,s):matrices(m,s) for m,s in [('expr',True),('all',True),('mut',False),('mut',True)]}
    y0=np.maximum(df.synergy.to_numpy(dtype=float),-20);y1=df.killing.to_numpy(dtype=float)
    aux=[]
    for key in ['drug_a_other_pairs_by_line','drug_b_other_pairs_by_line']:
        a=pd.DataFrame(data[key]).set_index('cellosaurus_ac').reindex(ids)
        aux.append(a[['synergy','killing']].astype(float))
    T=np.column_stack([aux[0].synergy,aux[1].synergy,aux[0].killing,aux[1].killing])
    # The summaries are not available on target lines. Only train on matching lines.
    T=SimpleImputer().fit_transform(T)
    def sel(y,mode,n,alpha,scale=True,select_by=None):
        X,Z=mats[(mode,scale)]; q=y if select_by is None else select_by
        corr=np.abs(X.T@(q-q.mean()))/(np.sqrt((X*X).sum(axis=0))+1e-8)
        idx=np.argsort(corr)[-n:]
        return Ridge(alpha=alpha).fit(X[:,idx],y).predict(Z[:,idx])
    def extra(y,mode,leaf,maxf,scale=True):
        X,Z=mats[(mode,scale)]
        return ExtraTreesRegressor(n_estimators=150,min_samples_leaf=leaf,max_features=maxf,n_jobs=1,random_state=42).fit(X,y).predict(Z)
    def auxiliary(y,alpha,n):
        X,Z=mats[('expr',True)];t=StandardScaler().fit_transform(T)
        mapping=Ridge(alpha=10).fit(t,y)
        if n:
            pp=[]
            for j in range(t.shape[1]):
                cor=np.abs(X.T@(t[:,j]-t[:,j].mean()))/(np.sqrt((X*X).sum(axis=0))+1e-8)
                ix=np.argsort(cor)[-n:]
                pp.append(Ridge(alpha=alpha).fit(X[:,ix],t[:,j]).predict(Z[:,ix]))
            predicted=np.array(pp).T
        else:
            predicted=Ridge(alpha=alpha).fit(X,t).predict(Z)
        return mapping.predict(predicted)
    s=.25*sel(y0,'mut',10,25,False)+.20*extra(y0,'mut',4,.4)+.20*sel(y0,'all',20,100,select_by=T[:,1])+.15*sel(y0,'expr',200,100,select_by=T[:,3])+.20*auxiliary(y0,10,20)
    k=.30*sel(y1,'expr',10,10)+.20*sel(y1,'expr',25,10)+.15*sel(y1,'all',10,10)+.10*sel(y1,'all',25,10)+.15*auxiliary(y1,100,0)+.10*extra(y1,'expr',2,.6)
    ans={ac:{'synergy':float(a),'killing':float(b)} for ac,a,b in zip(targets,s,k)}
    Path(output).write_text(json.dumps(ans,allow_nan=False,indent=2))
if __name__=='__main__':
    main(sys.argv[1],sys.argv[2])
