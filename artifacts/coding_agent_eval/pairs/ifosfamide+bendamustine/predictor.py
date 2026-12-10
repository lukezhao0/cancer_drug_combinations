#!/usr/bin/env python3
import os
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['OMP_NUM_THREADS']='1'
import json, sys
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge

def main(indir,outfile):
    d=Path(indir)
    spec=json.loads((d/'task.json').read_text())
    train=json.loads((d/'training.json').read_text())
    cells=pd.DataFrame(json.loads((d/'cells.json').read_text())).set_index('cellosaurus_ac')
    rows=pd.DataFrame(train['pair_training_outcomes']).sort_values('cellosaurus_ac').reset_index(drop=True)
    target=spec['targets']; ids=rows.cellosaurus_ac.tolist()+[x['cellosaurus_ac'] for x in target]
    n=len(rows); nt=len(target)
    c=cells.reindex(ids)
    cols=[k for k in c.columns if k.startswith('mut_') or (k.startswith('cn_') and k!='cn_source')]
    x=c[cols].apply(pd.to_numeric,errors='coerce').to_numpy(dtype=float)
    x=SimpleImputer(strategy='mean').fit(x[:n]).transform(x)
    center=x[:n].mean(axis=0); scale=x[:n].std(axis=0); scale=np.where(scale<0.3,1,scale)
    xp=(x-center)/np.maximum(x[:n].std(axis=0),0.3)
    kp=xp@xp.T/xp.shape[1]
    x=(x-center)/scale; x=x-x[:n].mean(axis=0)
    k=x@x.T/x.shape[1]
    line=np.array(rows['lineage'].tolist()+[t['lineage'] for t in target],dtype=object)
    lk=(line[:,None]==line[None,:]).astype(float)
    yy=rows[['synergy','killing']].to_numpy(dtype=float); ym=yy.mean(axis=0)
    def predict_kernel(kernel,alpha,y):
        m=y.mean(axis=0)
        return m+kernel[n:,:n]@np.linalg.solve(kernel[:n,:n]+alpha*np.eye(n),y-m)
    direct=predict_kernel(k,1,yy)
    ss=[]
    for drug in ('a','b'):
        s=pd.DataFrame(train['drug_'+drug+'_other_pairs_by_line']).set_index('cellosaurus_ac')
        ss.append(s.reindex(ids[:n])[['synergy','killing']].to_numpy(dtype=float))
    s=np.concatenate(ss,axis=1)
    # Missing auxiliary summaries are imputed only from available training lines.
    s=SimpleImputer(strategy='mean').fit_transform(s)
    sm=s.mean(axis=0); sd=np.maximum(s.std(axis=0),.01)
    model=Ridge(alpha=10).fit((s-sm)/sd,yy)
    proxy1=model.predict((predict_kernel(kp,.1,s)-sm)/sd)
    proxy2=model.predict((predict_kernel(kp+lk,.1,s)-sm)/sd)
    synergy=.7*proxy1[:,0]+.3*proxy2[:,0]
    killing=.5*direct[:,1]+.5*proxy2[:,1]
    result={t['cellosaurus_ac']:{'synergy':float(synergy[i]),'killing':float(killing[i])} for i,t in enumerate(target)}
    Path(outfile).write_text(json.dumps(result,allow_nan=False))
if __name__=='__main__': main(sys.argv[1],sys.argv[2])
