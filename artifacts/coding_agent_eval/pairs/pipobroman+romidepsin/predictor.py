#!/usr/bin/env python3
import json,sys
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.ensemble import ExtraTreesRegressor


def main():
    path=Path(sys.argv[1]); spec=json.loads((path/'task.json').read_text()); dat=json.loads((path/'training.json').read_text()); cells=pd.DataFrame(json.loads((path/'cells.json').read_text())).set_index('cellosaurus_ac')
    rows=sorted(dat['pair_training_outcomes'],key=lambda r:r['cellosaurus_ac']); ids=[r['cellosaurus_ac'] for r in rows]; targets=[r['cellosaurus_ac'] for r in spec['targets']]; n=len(ids)
    y=np.array([[r['synergy'],r['killing']] for r in rows],float); y[:,0]=np.clip(y[:,0],-8,8)
    cols=[c for c in cells if c.startswith('expr_')]; xx=cells.reindex(ids+targets)[cols].apply(pd.to_numeric,errors='coerce').to_numpy(float)
    med=np.nanmedian(xx[:n],axis=0); med=np.nan_to_num(med,nan=0); xx=np.where(np.isfinite(xx),xx,med)
    xc=xx-xx[:n].mean(axis=0); xs=xc/np.maximum(xc[:n].std(axis=0),0.5)
    def predict(k,yy,alpha):
        center=yy.mean(axis=0); return center+k[n:,:n]@np.linalg.solve(k[:n,:n]+alpha*np.eye(n),yy-center)
    def rbf(x,alpha):
        k=x@x.T/x.shape[1]; d=np.maximum(np.diag(k)[:,None]+np.diag(k)[None,:]-2*k,0); scale=np.median(d[:n,:n]); k=np.exp(-d/max(scale,1e-8)); return predict(k,y,alpha)
    def feat(o):
        z=xc[:n]; tar=y[:,o]; score=np.abs(z.T@(tar-tar.mean()))/(np.sqrt((z*z).sum(axis=0))+1e-6); idx=np.argsort(score)[-min(100,len(score)):]; x=xc[:,idx]; k=x@x.T/len(idx); return predict(k,y[:,o],10)
    pr=rbf(xc,1); ps=rbf(xs,.1); fs=feat(0); fk=feat(1)
    tree=ExtraTreesRegressor(n_estimators=250,min_samples_leaf=8,max_features=.7,n_jobs=1,random_state=42).fit(xx[:n],y).predict(xx[n:])
    syn=.65*ps[:,0]+.35*fs
    kill=.35*pr[:,1]+.35*fk+.30*tree[:,1]
    result={ac:{'synergy':float(s),'killing':float(k)} for ac,s,k in zip(targets,syn,kill)}
    Path(sys.argv[2]).write_text(json.dumps(result,allow_nan=False))
if __name__=='__main__': main()
