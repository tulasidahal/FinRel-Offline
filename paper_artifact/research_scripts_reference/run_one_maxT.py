import argparse, importlib.util, json, time, hashlib
from pathlib import Path
import numpy as np, pandas as pd
p=argparse.ArgumentParser(); p.add_argument('--module',type=Path,required=True); p.add_argument('--input',type=Path,required=True); p.add_argument('--outdir',type=Path,required=True); p.add_argument('--name',required=True); p.add_argument('--permutations',type=int,default=99999); p.add_argument('--seed',type=int,default=20261123); a=p.parse_args()
a.outdir.mkdir(parents=True,exist_ok=True)
s=importlib.util.spec_from_file_location('mx',a.module); m=importlib.util.module_from_spec(s); s.loader.exec_module(m)
f=pd.read_csv(a.input); syms=list(f.columns[1:]); x=f.iloc[:,1:].to_numpy(float); t=time.perf_counter()
r,summary,maxima=m.maxT_phase_test(x,syms,max_lag=5,min_obs=80,permutations=a.permutations,seed=a.seed,progress_every=25000)
summary.update({'specification':a.name,'input_csv':str(a.input),'input_sha256':hashlib.sha256(a.input.read_bytes()).hexdigest(),'date_start':str(f.iloc[0,0]),'date_end':str(f.iloc[-1,0]),'wall_elapsed_s':time.perf_counter()-t})
r.to_csv(a.outdir/f'{a.name}_maxT_candidates.csv',index=False); pd.DataFrame({'max_abs_correlation':maxima}).to_csv(a.outdir/f'{a.name}_maxT_null_maxima.csv',index=False); (a.outdir/f'{a.name}_maxT_summary.json').write_text(json.dumps(summary,indent=2)); print(json.dumps(summary,indent=2))