#!/usr/bin/env python3
import json, sys
import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.feature_selection import SelectKBest, f_regression


def main(inp, out):
    from pathlib import Path
    p=Path(inp)
    spec=json.loads((p/'task.json').read_text())
    train=json.loads((p/'training.json').read_text())
    cells=pd.DataFrame(json.loads((p/'cells.json').read_text())).set_index('cellosaurus_ac')
    rows=pd.DataFrame(train['pair_training_outcomes']).sort_values('cellosaurus_ac')
    ids=rows.cellosaurus_ac.to_list()
    targets=[t['cellosaurus_ac'] for t in spec['targets']]
    Y=rows[['synergy','killing']].to_numpy(dtype=float)
    lineage=pd.get_dummies(cells['lineage'],dtype=float)
    L=lineage.loc[ids].to_numpy(); Lt=lineage.loc[targets].to_numpy()
    direct_s=Ridge(alpha=3).fit(L,Y[:,0]).predict(Lt)
    direct_k=Ridge(alpha=.3).fit(L,Y[:,1]).predict(Lt)
    a=pd.DataFrame(train['drug_a_other_pairs_by_line']).set_index('cellosaurus_ac')[['synergy','killing']].rename(columns={'synergy':'sa','killing':'ka'})
    b=pd.DataFrame(train['drug_b_other_pairs_by_line']).set_index('cellosaurus_ac')[['synergy','killing']].rename(columns={'synergy':'sb','killing':'kb'})
    summ=a.join(b,how='inner').dropna(); summ=summ.loc[summ.index.intersection(cells.index)]
    pair_idx=[i for i,ac in enumerate(ids) if ac in summ.index]
    sidx=summ.index.tolist()
    genes=cells.filter(regex='^expr_')
    imp=SimpleImputer(strategy='median',keep_empty_features=True)
    raw=imp.fit_transform(genes.loc[sidx]); rawt=imp.transform(genes.loc[targets]);
    sd=raw.std(axis=0); mean=raw.mean(axis=0); keep=sd>.2
    sd=sd[keep]; mean=mean[keep]; x=raw[:,keep]-mean; xt=rawt[:,keep]-mean
    ysum=summ[['sa','ka','sb','kb']].to_numpy(float)
    s_train=summ.loc[[ids[i] for i in pair_idx]][['sa','ka','sb','kb']].to_numpy(float)
    # Cross-drug predicted killing: a separate expression ridge model per summary.
    # Use only the paclitaxel summary for the synergy surrogate.
    sqrtx=x/np.sqrt(sd); sqrtxt=xt/np.sqrt(sd)
    surrogate_s=Ridge(alpha=1000).fit(sqrtx,ysum[:,3]).predict(sqrtxt)
    response_s=Ridge(alpha=10).fit(s_train[:,[3]],Y[pair_idx,0])
    proxy_s=response_s.predict(surrogate_s[:,None])
    # Killing uses a blend of regularized expression and feature-selected models
    # to infer other-pair drug response summaries, followed by a pair model.
    z=x/sd; zt=xt/sd
    ll=lineage.loc[sidx].to_numpy(); llt=lineage.loc[targets].to_numpy()
    inferred=Ridge(alpha=1000).fit(np.hstack([z,20*ll]),ysum).predict(np.hstack([zt,20*llt]))
    selected=np.zeros((len(targets),4))
    for j in range(4):
        sel=SelectKBest(f_regression,k=min(10,x.shape[1])).fit(sqrtx,ysum[:,j])
        selected[:,j]=Ridge(alpha=1000).fit(np.hstack([sel.transform(sqrtx),10*ll]),ysum[:,j]).predict(np.hstack([sel.transform(sqrtxt),10*llt]))
    response_k=Ridge(alpha=10).fit(s_train[:,[1,2,3]],Y[pair_idx,1])
    # If a target's actual other-pair summaries are provided, use those instead of inference.
    for i,ac in enumerate(targets):
        if ac in summ.index:
            observed=summ.loc[ac,['sa','ka','sb','kb']].to_numpy(float)
            proxy_s[i]=response_s.predict(observed[[3]][None,:])[0]
            inferred[i]=observed; selected[i]=observed
    proxy_k=response_k.predict(inferred[:,[1,2,3]])
    select_k=response_k.predict(selected[:,[1,2,3]])
    syn=.75*direct_s+.25*proxy_s+.5
    kill=.3*direct_k+.45*proxy_k+.25*select_k-1
    result={ac:{'synergy':float(s),'killing':float(k)} for ac,s,k in zip(targets,syn,kill)}
    Path(out).write_text(json.dumps(result,allow_nan=False))

if __name__=='__main__': main(sys.argv[1],sys.argv[2])
