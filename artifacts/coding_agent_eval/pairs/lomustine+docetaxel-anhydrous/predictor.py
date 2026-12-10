#!/usr/bin/env python3
import os,sys,json
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['OMP_NUM_THREADS']='1'
import numpy as np
import pandas as pd
from pathlib import Path

def main():
    path=Path(sys.argv[1]); output=Path(sys.argv[2]); spec=json.loads((path/'task.json').read_text()); data=json.loads((path/'training.json').read_text()); cells=pd.DataFrame(json.loads((path/'cells.json').read_text())).set_index('cellosaurus_ac')
    rows=sorted(data['pair_training_outcomes'],key=lambda x:x['cellosaurus_ac']); ids=[r['cellosaurus_ac'] for r in rows]; targets=[r['cellosaurus_ac'] for r in spec['targets']]; allids=ids+targets;n=len(ids)
    c=cells.reindex(allids); cols=[col for col in c if col.startswith('expr_')]; x=c[cols].apply(pd.to_numeric,errors='coerce').to_numpy(dtype=float,copy=True);x[~np.isfinite(x)]=np.nan
    with np.errstate(invalid='ignore'): means=np.nanmean(x[:n],axis=0)
    means=np.nan_to_num(means);x=np.where(np.isfinite(x),x,means)-means; sd=np.std(x[:n],axis=0)
    metadata={r['cellosaurus_ac']:r for r in rows+spec['targets']}; lineages=[metadata[ac].get('lineage') or '' for ac in allids]; L=np.equal.outer(lineages,lineages).astype(float)
    y=np.array([[r['synergy'],r['killing']] for r in rows],float)
    def kern_pred(K,alpha,vals):
        mu=np.mean(vals,axis=0);return mu+K[n:,:n]@np.linalg.solve(K[:n,:n]+alpha*np.eye(n),vals-mu)
    def expr_kernel(z):
        norm=np.mean(np.sum(z[:n]**2,axis=1));return z@z.T/max(norm,1e-10)
    yc=y[:,0]-y[:,0].mean(); corr=(x[:n].T@yc)/(np.sqrt(np.sum(x[:n]**2,axis=0)*np.sum(yc**2))+1e-10)
    preds=[]
    for top,scale,weight in [(50,0,0.6),(50,.5,.2),(100,0,.2)]:
        sel=np.argsort(np.abs(corr))[-min(top,x.shape[1]):]; z=x[:,sel]/np.maximum(sd[sel],.4)**scale; K=expr_kernel(z)+L;preds.append((weight,kern_pred(K,.3,y[:,0])))
    syn=sum(w*p for w,p in preds)
    lin=kern_pred(L,1,y[:,1]); K=expr_kernel(x)+2*L;exp=kern_pred(K,3,y[:,1]); killing=.7*lin+.3*exp
    result={ac:{'synergy':float(a),'killing':float(b)} for ac,a,b in zip(targets,syn,killing)}
    output.write_text(json.dumps(result,allow_nan=False))
if __name__=='__main__':main()
