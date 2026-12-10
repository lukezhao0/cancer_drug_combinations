#!/usr/bin/env python3
import os
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['OMP_NUM_THREADS']='1'
import sys,json
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.metrics.pairwise import euclidean_distances

def matrix(cells, train, test, mode):
    a=cells.reindex(train).to_numpy(dtype=float); b=cells.reindex(test).to_numpy(dtype=float)
    with np.errstate(all='ignore'):
        med=np.nanmedian(a,axis=0)
    med=np.nan_to_num(med,nan=0.0)
    a=np.where(np.isfinite(a),a,med); b=np.where(np.isfinite(b),b,med)
    mu=a.mean(axis=0);sd=a.std(axis=0);mask=sd>0.1
    a=a[:,mask]-mu[mask]; b=b[:,mask]-mu[mask]; sd=sd[mask]
    if mode=='std': a/=sd; b/=sd
    elif mode=='half': a/=np.sqrt(sd);b/=np.sqrt(sd)
    return a,b

def predict(cells,train,test,values,mode,kind='linear',alpha=0.1):
    a,b=matrix(cells,train,test,mode)
    if kind=='linear':
        norm=max(np.mean(np.sum(a*a,axis=1)),1e-12)
        k=a@a.T/norm;kt=b@a.T/norm
    else:
        d=euclidean_distances(a,a,squared=True); dt=euclidean_distances(b,a,squared=True)
        dist=np.median(d[d>1e-12]) if np.any(d>1e-12) else 1.
        k=np.exp(-.5*d/dist);kt=np.exp(-.5*dt/dist)
    vals=np.asarray(values,float); mean=np.mean(vals)
    return mean+kt@np.linalg.solve(k+alpha*np.eye(len(train)),vals-mean)

def main(inp,out):
    base=Path(inp)
    task=json.loads((base/'task.json').read_text());data=json.loads((base/'training.json').read_text())
    cells=pd.DataFrame(json.loads((base/'cells.json').read_text())).set_index('cellosaurus_ac')
    cells=cells[[c for c in cells if c.startswith('expr_')]]
    pair=pd.DataFrame(data['pair_training_outcomes']).set_index('cellosaurus_ac')
    a=pd.DataFrame(data['drug_a_other_pairs_by_line']).set_index('cellosaurus_ac')
    b=pd.DataFrame(data['drug_b_other_pairs_by_line']).set_index('cellosaurus_ac')
    targets=[t['cellosaurus_ac'] for t in task['targets']];tr=sorted(pair.index)
    aux=sorted(a.index.intersection(b.index).intersection(cells.index).difference(targets))
    tr=[i for i in tr if i in cells.index];paired=[i for i in tr if i in aux]
    def transfer(col,summary,mode,kind):
        z= b[col] if summary=='b' else (a[col]+b[col])/2
        yp=predict(cells,aux,targets,z.reindex(aux),mode,kind)
        x=z.reindex(paired).to_numpy(float); y=pair.loc[paired,col].to_numpy(float)
        slope=np.dot(x-x.mean(),y-y.mean())/max(np.dot(x-x.mean(),x-x.mean()),1e-12)
        return y.mean()+slope*(yp-x.mean())
    syn=.7*transfer('synergy','b','std','linear')+.3*transfer('synergy','b','half','linear')+.5
    direct=predict(cells,tr,targets,pair.loc[tr,'killing'],'raw','linear')
    k=.5*transfer('killing','b','raw','linear')+.3*transfer('killing','avg','raw','rbf')+.2*direct
    k=pair.loc[tr,'killing'].mean()+.7*(k-pair.loc[tr,'killing'].mean())
    result={ac:{'synergy':float(x),'killing':float(y)} for ac,x,y in zip(targets,syn,k)}
    Path(out).write_text(json.dumps(result,allow_nan=False,indent=2))
if __name__=='__main__':main(sys.argv[1],sys.argv[2])
