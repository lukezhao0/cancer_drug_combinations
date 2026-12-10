#!/usr/bin/env python3
import os
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['OMP_NUM_THREADS']='1'
os.environ['MKL_NUM_THREADS']='1'
import json, sys
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.cross_decomposition import PLSRegression
from sklearn.decomposition import PCA


def main(inp, output):
    root=Path(inp)
    spec=json.loads((root/'task.json').read_text())
    train=json.loads((root/'training.json').read_text())
    cells=pd.DataFrame(json.loads((root/'cells.json').read_text())).set_index('cellosaurus_ac')
    pair=pd.DataFrame(train['pair_training_outcomes']).set_index('cellosaurus_ac').sort_index()
    ids=pair.index.tolist(); targets=[r['cellosaurus_ac'] for r in spec['targets']]
    genes=[c for c in cells if c.startswith('expr_')]
    allx=cells.reindex(ids+targets)[genes].apply(pd.to_numeric, errors='coerce').to_numpy(dtype=float)
    imp=SimpleImputer(strategy='median'); x=imp.fit_transform(allx[:len(ids)]); xt=imp.transform(allx[len(ids):])
    mu=x.mean(axis=0); sd=x.std(axis=0); sd=np.maximum(sd,0.2)
    raw=x-mu; rawt=xt-mu; std=raw/sd; stdt=rawt/sd
    y=pair[['synergy','killing']].to_numpy(float)
    tables=[]
    for key in ['drug_a_other_pairs_by_line','drug_b_other_pairs_by_line']:
        a=pd.DataFrame(train[key]).set_index('cellosaurus_ac').reindex(ids)
        tables.append(a[['synergy','killing']].to_numpy(dtype=float))
    aux=np.hstack(tables)
    aux=SimpleImputer(strategy='mean').fit_transform(aux)
    n=len(ids)
    # Predict mean combination synergy from direct pair responses and from predicted
    # mean drug-specific other-pair synergies.
    direct=PLSRegression(n_components=min(8,n-1),scale=False).fit(raw,y).predict(rawt)[:,0]
    ridge=Ridge(alpha=100).fit(raw,y).predict(rawt)[:,0]
    auxhat=Ridge(alpha=100).fit(std,aux).predict(stdt)
    map_s=Ridge(alpha=10).fit(aux[:,[0,2]],y[:,0])
    sy=(direct+ridge+map_s.predict(auxhat[:,[0,2]]))/3
    # Predict killing summaries with two latent-factor methods, then calibrate
    # the two drug-specific means to the requested pair's CSS.
    map_k=Ridge(alpha=10).fit(aux[:,[1,3]],y[:,1])
    khat=[]
    out=np.zeros((len(targets),2))
    for j,col in enumerate([1,3]):
        m=PLSRegression(n_components=min(2,n-1),scale=False).fit(raw,aux[:,col])
        out[:,j]=m.predict(rawt).ravel()
    khat.append(map_k.predict(out))
    m=PLSRegression(n_components=min(3,n-1),scale=False).fit(raw,aux)
    out=m.predict(rawt)
    khat.append(map_k.predict(out[:,[1,3]]))
    for xx,xxt in [(raw,rawt),(std,stdt)]:
        pca=PCA(n_components=min(10,n-1),svd_solver='full').fit(xx)
        model=Ridge(alpha=1).fit(pca.transform(xx),aux)
        out=model.predict(pca.transform(xxt))
        khat.append(map_k.predict(out[:,[1,3]]))
    killing=np.mean(khat,axis=0)
    pred={ac:{'synergy':float(sy[i]),'killing':float(killing[i])} for i,ac in enumerate(targets)}
    Path(output).write_text(json.dumps(pred,allow_nan=False))

if __name__=='__main__':main(sys.argv[1],sys.argv[2])
