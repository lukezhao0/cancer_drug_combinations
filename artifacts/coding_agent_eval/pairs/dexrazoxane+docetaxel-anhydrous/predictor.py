#!/usr/bin/env python3
import os
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['OMP_NUM_THREADS']='1'
import sys, json
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge

def main():
    inp, out = Path(sys.argv[1]), Path(sys.argv[2])
    spec = json.loads((inp/'task.json').read_text())
    data = json.loads((inp/'training.json').read_text())
    cells = pd.DataFrame(json.loads((inp/'cells.json').read_text())).set_index('cellosaurus_ac')
    rows = pd.DataFrame(data['pair_training_outcomes']).set_index('cellosaurus_ac')
    ids = sorted(rows.index)
    targets = [t['cellosaurus_ac'] for t in spec['targets']]
    rows = rows.loc[ids]
    cols = [k for k in cells.columns if k.startswith('expr_')]
    x = cells.loc[ids+targets,cols].apply(pd.to_numeric,errors='coerce').to_numpy(float)
    n = len(ids)
    # Training-only median imputation and centering; preserve original expression scale.
    with np.errstate(all='ignore'):
        med = np.nanmedian(x[:n],axis=0)
    med = np.nan_to_num(med)
    x = np.where(np.isfinite(x),x,med)
    x -= x[:n].mean(axis=0)
    K = x @ x.T / len(cols)
    ktr=K[:n,:n]; kte=K[n:,:n]
    y=rows['synergy'].to_numpy(float)
    syn=y.mean()+kte@np.linalg.solve(ktr+0.1*np.eye(n),y-y.mean())
    summaries=pd.DataFrame(data['drug_a_other_pairs_by_line']).set_index('cellosaurus_ac')
    z=summaries.reindex(ids)['killing'].to_numpy(float)
    mask=np.isfinite(z)
    if mask.sum() >= 5:
        # Forecast the other-pair dexrazoxane sensitivity for new lines, then
        # calibrate against the pair's observed CSS in measured lines.
        km=ktr[np.ix_(mask,mask)]; ktm=kte[:,mask]
        zm=z[mask].mean()
        zp=zm+ktm@np.linalg.solve(km+0.5*np.eye(mask.sum()),z[mask]-zm)
        calibration=Ridge(alpha=30).fit(z[mask,None],rows['killing'].to_numpy(float)[mask])
        kill=calibration.predict(zp[:,None])
    else:
        kill=np.full(len(targets),rows['killing'].median())
    output={ac:{'synergy':float(s),'killing':float(k)} for ac,s,k in zip(targets,syn,kill)}
    out.write_text(json.dumps(output,allow_nan=False))
if __name__=='__main__': main()
