#!/usr/bin/env python3
import os
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['OMP_NUM_THREADS']='1'
import sys,json
import numpy as np
import pandas as pd
from sklearn.cross_decomposition import PLSRegression

def main(path,out):
 from pathlib import Path
 path=Path(path)
 spec=json.loads((path/'task.json').read_text()); dat=json.loads((path/'training.json').read_text()); cells=pd.DataFrame(json.loads((path/'cells.json').read_text())).set_index('cellosaurus_ac')
 rows=pd.DataFrame(dat['pair_training_outcomes']).sort_values('cellosaurus_ac'); ids=rows.cellosaurus_ac.to_list(); targets=[x['cellosaurus_ac'] for x in spec['targets']]; genes=[x for x in cells if x.startswith('expr_')];
 x=cells.reindex(ids)[genes].to_numpy(float); t=cells.reindex(targets)[genes].to_numpy(float)
 mean=np.nanmean(x,axis=0);mean=np.nan_to_num(mean); x=np.where(np.isfinite(x),x,mean);t=np.where(np.isfinite(t),t,mean); sd=np.maximum(x.std(axis=0),1.0);x=(x-mean)/sd;t=(t-mean)/sd
 y=rows[['synergy','killing']].to_numpy(float); avg=y.mean(axis=0); p=[]
 for k,n in [(0,8),(1,3)]:
  model=PLSRegression(n_components=n,scale=False).fit(x,y[:,k]);p.append(model.predict(t).ravel())
 pls=np.array(p).T
 pls5=PLSRegression(n_components=5,scale=False).fit(x,y[:,1]).predict(t).ravel()
 ker=x@x.T/x.shape[1]; px=avg+(t@x.T/x.shape[1])@np.linalg.solve(ker+.1*np.eye(len(x)),y-avg)
 # auxiliary outcome-guided filtering; fold targets have no outcome-derived information
 aa=pd.DataFrame(dat['drug_a_other_pairs_by_line']).set_index('cellosaurus_ac');bb=pd.DataFrame(dat['drug_b_other_pairs_by_line']).set_index('cellosaurus_ac'); common=[a for a in aa.index if a in bb.index and a in cells.index and a not in targets];
 if len(common)>3:
  z=cells.reindex(common)[genes].to_numpy(float);z=(np.where(np.isfinite(z),z,mean)-mean)/sd
  aux=np.column_stack([aa.loc[common,'synergy'].to_numpy(float),bb.loc[common,'killing'].to_numpy(float)]);aux=aux-np.nanmean(aux,axis=0);aux=np.nan_to_num(aux)
  score=np.abs(z.T@aux)/(np.sqrt((z*z).sum(axis=0))[:,None]+1e-8)
  pp=[]
  for k,n,alpha in [(0,300,1),(1,30,4)]:
   ix=np.argsort(score[:,k])[-n:];xx=x[:,ix];tt=t[:,ix];K=xx@xx.T/n;pp.append(avg[k]+(tt@xx.T/n)@np.linalg.solve(K+alpha*np.eye(len(x)),y[:,k]-avg[k]))
  auxp=np.array(pp).T
 else: auxp=px
 pred=np.column_stack([.6*pls[:,0]+.2*px[:,0]+.2*auxp[:,0],.5*pls[:,1]+.2*pls5+.15*px[:,1]+.15*auxp[:,1]])
 pred[:,1]=np.clip(pred[:,1],-5,60)
 json.dump({a:{'synergy':float(p[0]),'killing':float(p[1])} for a,p in zip(targets,pred)},open(out,'w'),allow_nan=False)
if __name__=='__main__':main(sys.argv[1],sys.argv[2])
