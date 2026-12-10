#!/usr/bin/env python3
import os
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['OMP_NUM_THREADS']='1'
import json, sys
import numpy as np
import pandas as pd
from sklearn.preprocessing import StandardScaler
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.ensemble import RandomForestRegressor

def main(indir, outfile):
    from pathlib import Path
    indir=Path(indir)
    spec=json.loads((indir/'task.json').read_text())
    T=json.loads((indir/'training.json').read_text())
    cells=pd.DataFrame(json.loads((indir/'cells.json').read_text())).set_index('cellosaurus_ac')
    D=pd.DataFrame(T['pair_training_outcomes']).set_index('cellosaurus_ac').sort_index()
    A=pd.DataFrame(T['drug_a_other_pairs_by_line']).set_index('cellosaurus_ac').reindex(D.index)
    B=pd.DataFrame(T['drug_b_other_pairs_by_line']).set_index('cellosaurus_ac').reindex(D.index)
    test=[t['cellosaurus_ac'] for t in spec['targets']]
    allids=list(D.index)+test; n=len(D)
    X=cells.reindex(allids)
    exp=X.loc[:,X.columns.str.startswith('expr_')].apply(pd.to_numeric,errors='coerce').to_numpy(dtype=float)
    exp=SimpleImputer(strategy='median',keep_empty_features=True).fit(exp[:n]).transform(exp)
    E=np.clip(StandardScaler().fit(exp[:n]).transform(exp),-4,4)
    raw=np.clip((exp-exp[:n].mean(axis=0))/3,-4,4)
    lineages=pd.get_dummies(X['lineage'].fillna('Unknown')).to_numpy(dtype=float)
    Y=D[['synergy','killing']].to_numpy(dtype=float)
    aux=np.column_stack([A.synergy,B.synergy,A.killing,B.killing]).astype(float)
    aux=SimpleImputer(strategy='median',keep_empty_features=True).fit_transform(aux)
    # Two-stage estimates: predict the other-pair summaries from expression,
    # then map those (and, for synergy, lineage) to the requested outcome.
    xx=np.hstack([E,lineages*3])
    auxhat=Ridge(alpha=10000).fit(xx[:n],aux).predict(xx[n:])
    xx1=np.hstack([aux,lineages[:n]*3]); xx2=np.hstack([auxhat,lineages[n:]*3])
    ps=Ridge(alpha=10).fit(xx1,Y).predict(xx2)[:,0]
    rf=RandomForestRegressor(n_estimators=150,min_samples_leaf=8,max_features=15,n_jobs=1,random_state=42)
    rf.fit(np.hstack([E[:n],lineages[:n]*3]),Y)
    ps2=rf.predict(np.hstack([E[n:],lineages[n:]*3]))[:,0]
    syn=(ps+ps2)/2
    # Combination CSS: blend lineage model and two independent proxy models.
    xx=np.hstack([raw,lineages*10])
    auxhat=Ridge(alpha=100).fit(xx[:n],aux).predict(xx[n:])
    pk1=Ridge(alpha=10).fit(aux,Y).predict(auxhat)[:,1]
    xx=np.hstack([E,lineages*3])
    auxhat=Ridge(alpha=1000).fit(xx[:n],aux).predict(xx[n:])
    pk2=Ridge(alpha=10).fit(aux,Y).predict(auxhat)[:,1]
    pkl=Ridge(alpha=3).fit(lineages[:n],Y).predict(lineages[n:])[:,1]
    kill=(pk1+pk2+pkl)/3
    out={a:{'synergy':float(s),'killing':float(k)} for a,s,k in zip(test,syn,kill)}
    with open(outfile,'w') as f: json.dump(out,f,allow_nan=False)
if __name__=='__main__': main(sys.argv[1],sys.argv[2])
