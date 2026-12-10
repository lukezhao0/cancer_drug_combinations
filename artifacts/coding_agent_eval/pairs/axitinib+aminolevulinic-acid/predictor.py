#!/usr/bin/env python3
import json,sys
from pathlib import Path
import numpy as np
from sklearn.linear_model import Ridge
from sklearn.metrics.pairwise import euclidean_distances

def main():
 p=Path(sys.argv[1]); task=json.loads((p/'task.json').read_text());data=json.loads((p/'training.json').read_text());cells={c['cellosaurus_ac']:c for c in json.loads((p/'cells.json').read_text())}
 rows=sorted(data['pair_training_outcomes'],key=lambda r:r['cellosaurus_ac']);targets=task['targets']; y=np.array([[r['synergy'],r['killing']] for r in rows],float)
 lin=[r['lineage'] for r in rows];lt=[r['lineage'] for r in targets];cats=sorted(set(lin));L=np.array([[float(t==c) for c in cats] for t in lin]); T=np.array([[float(t==c) for c in cats] for t in lt]);
 def lb(ll):return np.array([[float(x in ('Myeloid','Lymphoid')),float(x=='CNS/Brain')] for x in ll])
 B=lb(lin);Bt=lb(lt);a=Ridge(alpha=1).fit(B,y).predict(Bt);b=Ridge(alpha=10).fit(L,y).predict(T);a2=Ridge(alpha=.1).fit(B,y).predict(Bt)
 # molecular distance to residualized nearby samples, with train-only mean imputation
 keys=[k for k in cells[rows[0]['cellosaurus_ac']] if k.startswith('expr_')];
 def expr(rr):return np.array([[float(cells[r['cellosaurus_ac']].get(k)) if cells[r['cellosaurus_ac']].get(k) is not None else np.nan for k in keys] for r in rr])
 X=expr(rows);Z=expr(targets); means=np.nanmean(X,axis=0);means=np.nan_to_num(means);X=np.where(np.isfinite(X),X,means);Z=np.where(np.isfinite(Z),Z,means)
 er=Ridge(alpha=1).fit(B,X); rt=X-er.predict(B); rz=Z-er.predict(Bt);idx=np.argsort(euclidean_distances(rz,rt),axis=1)[:,:3];yr=Ridge(alpha=.1).fit(B,y); res=y-yr.predict(B);kn=res[idx].mean(axis=1)
 sy=.5*a[:,0]+.5*b[:,0]; kill=a2[:,1]+.2*kn[:,1]
 out={t['cellosaurus_ac']:{'synergy':float(s),'killing':float(k)} for t,s,k in zip(targets,sy,kill)};Path(sys.argv[2]).write_text(json.dumps(out,allow_nan=False))
if __name__=='__main__':main()
