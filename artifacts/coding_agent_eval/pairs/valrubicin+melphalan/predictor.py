#!/usr/bin/env python3
import os
for s in ['OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS','NUMEXPR_NUM_THREADS']:
    os.environ[s] = '1'
import json,sys
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.cross_decomposition import PLSRegression
from sklearn.linear_model import Ridge

def main(inp,out):
    inp=Path(inp)
    task=json.loads((inp/'task.json').read_text())
    data=json.loads((inp/'training.json').read_text())
    cells=pd.DataFrame(json.loads((inp/'cells.json').read_text())).set_index('cellosaurus_ac')
    rows=pd.DataFrame(data['pair_training_outcomes']).sort_values('cellosaurus_ac')
    ac=rows['cellosaurus_ac'].tolist(); targets=[x['cellosaurus_ac'] for x in task['targets']]
    names=[c for c in cells.columns if c.startswith('expr_')]
    # Use the training-only column medians for any missing expression values.
    raw=cells.reindex(ac)[names].apply(pd.to_numeric,errors='coerce').to_numpy(float)
    test=cells.reindex(targets)[names].apply(pd.to_numeric,errors='coerce').to_numpy(float)
    with np.errstate(all='ignore'):
        med=np.nanmedian(raw,axis=0)
    med=np.nan_to_num(med,nan=0.0)
    raw=np.where(np.isfinite(raw),raw,med); test=np.where(np.isfinite(test),test,med)
    mean=raw.mean(axis=0); X=raw-mean; T=test-mean
    sd=np.maximum(X.std(axis=0),0.3); XS=X/sd; TS=T/sd
    y=rows[['synergy','killing']].to_numpy(float)
    # two latent components, fit jointly on both pair outcomes
    ps=[]
    for A,B in [(X,T),(XS,TS)]:
        ps.append(PLSRegression(n_components=2,scale=False,max_iter=100).fit(A,y).predict(B)[:,0])
    all_lines=sorted(set(rows['lineage']).union(t['lineage'] for t in task['targets']))
    L=np.array([[float(s==v) for v in all_lines] for s in rows['lineage']]); LT=np.array([[float(t['lineage']==v) for v in all_lines] for t in task['targets']])
    center=y.mean(axis=0)
    lin=center+LT@np.linalg.solve(L.T@L+4*np.eye(len(all_lines)),L.T@(y-center))
    syn0=.7*(ps[0]+ps[1])/2+.3*lin[:,0]
    syn=.75*syn0+.25*np.median(y[:,0])
    # Per-fold feature selection, then shrinkage. Keep multiple normalizations.
    pp=[]
    for A,B,k in [(XS,TS,50),(XS,TS,100),(X,T,50)]:
        centered=y[:,1]-y[:,1].mean()
        assoc=(A.T@centered)/np.sqrt((A*A).sum(axis=0)+1e-10)
        sel=np.argsort(np.abs(assoc))[-min(k,A.shape[1]):]
        pp.append(Ridge(alpha=100).fit(A[:,sel],y[:,1]).predict(B[:,sel]))
    direct=np.mean(pp,axis=0)
    # Regress the other-pair melphalan sensitivity on expression, and calibrate
    # to this specific combination using only lines with available summaries.
    b=pd.DataFrame(data['drug_b_other_pairs_by_line']).set_index('cellosaurus_ac').reindex(ac)
    z=pd.to_numeric(b['killing'],errors='coerce').to_numpy(float)
    mask=np.isfinite(z)
    if mask.sum()>=5:
        zpred=PLSRegression(n_components=1,scale=False,max_iter=100).fit(XS[mask],z[mask]).predict(TS).ravel()
        proxy=Ridge(alpha=10).fit(z[mask,None],y[mask,1]).predict(zpred[:,None])
        killing=.65*direct+.35*proxy-1
    else:
        killing=direct-1
    result={a:{'synergy':float(s),'killing':float(k)} for a,s,k in zip(targets,syn,killing)}
    Path(out).write_text(json.dumps(result,allow_nan=False))
if __name__=='__main__':main(sys.argv[1],sys.argv[2])
