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
from sklearn.ensemble import ExtraTreesRegressor


def main(input_dir, output):
    folder=Path(input_dir)
    spec=json.loads((folder/'task.json').read_text())
    data=json.loads((folder/'training.json').read_text())
    cells=pd.DataFrame(json.loads((folder/'cells.json').read_text())).set_index('cellosaurus_ac')
    rows=pd.DataFrame(data['pair_training_outcomes']).set_index('cellosaurus_ac').sort_index()
    targets=[r['cellosaurus_ac'] for r in spec['targets']]
    ids=list(rows.index)+targets
    df=cells.reindex(ids)
    n=len(rows)
    expr=[c for c in df.columns if c.startswith('expr_')]
    X=df[expr].apply(pd.to_numeric,errors='coerce').to_numpy(dtype=float)
    med=np.nanmedian(X[:n],axis=0);med=np.nan_to_num(med)
    X=np.where(np.isfinite(X),X,med)
    mu=X[:n].mean(axis=0);sd=np.maximum(X[:n].std(axis=0),.1)
    xs=np.clip((X-mu)/sd,-10,10)
    xq=np.clip((X-mu)/np.sqrt(sd),-10,10)
    lineage=df['lineage'].fillna('Unknown').astype(str)
    L=pd.get_dummies(lineage,dtype=float).to_numpy()
    H=lineage.isin(['Lymphoid','Myeloid']).to_numpy(dtype=float)[:,None]
    outcomes=rows[['synergy','killing']].to_numpy(dtype=float)
    a=pd.DataFrame(data['drug_a_other_pairs_by_line']).set_index('cellosaurus_ac').reindex(rows.index)
    b=pd.DataFrame(data['drug_b_other_pairs_by_line']).set_index('cellosaurus_ac').reindex(rows.index)
    aux=np.column_stack([a['synergy'],b['synergy'],a['killing'],b['killing']]).astype(float)
    med_aux=np.nanmedian(aux,axis=0); med_aux=np.nan_to_num(med_aux)
    aux=np.where(np.isfinite(aux),aux,med_aux)

    # Winsorizing protects the very small training set from high-leverage responses.
    syn=np.clip(outcomes[:,0],-6,6)
    synproxy=Ridge(alpha=20).fit(aux,syn).predict(aux)
    synblend=.5*syn+.5*synproxy
    synpred=[]
    for xx in (xs,xq):
        features=np.column_stack([xx,L*15])
        synpred.append(Ridge(alpha=100).fit(features[:n],synblend).predict(features[n:]))
    psyn=np.mean(synpred,axis=0)

    # Combination CSS can be partly estimated using within-training line response
    # summaries. Predict that denoised target from molecular features only.
    kill=outcomes[:,1]
    killproxy=Ridge(alpha=20).fit(aux,kill).predict(aux)
    killblend=.5*kill+.5*killproxy
    feats=np.column_stack([xs,L*10,H*20])
    k1=Ridge(alpha=10).fit(feats[:n],killblend).predict(feats[n:])
    xx=xq
    yc=killblend-killblend.mean()
    corr=np.abs((xx[:n].T@yc)/(np.sqrt(np.sum(xx[:n]**2,axis=0))+1e-8))
    ix=np.argsort(corr)[-min(100,xx.shape[1]):]
    feats2=np.column_stack([xx[:,ix],L*5])
    k2=Ridge(alpha=10).fit(feats2[:n],killblend).predict(feats2[n:])
    # Trees add a nonlinear, relatively regularized prediction.
    feats3=np.column_stack([xq,L*5])
    k3=ExtraTreesRegressor(n_estimators=150,min_samples_leaf=3,max_features=.3,random_state=12,n_jobs=1).fit(feats3[:n],kill).predict(feats3[n:])
    pkill=.5*k1+.25*k2+.25*k3
    pred={ac:{'synergy':float(s),'killing':float(k)} for ac,s,k in zip(targets,psyn,pkill)}
    Path(output).write_text(json.dumps(pred,allow_nan=False))

if __name__=='__main__':main(sys.argv[1],sys.argv[2])
