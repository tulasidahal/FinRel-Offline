import argparse,importlib.util,json
from pathlib import Path
import pandas as pd
p=argparse.ArgumentParser(); p.add_argument('--panel',type=Path,required=True); p.add_argument('--universe-dir',type=Path,required=True); p.add_argument('--size',type=int,required=True); p.add_argument('--window',type=int,required=True); p.add_argument('--out',type=Path,required=True); p.add_argument('--reps',type=int,default=1); p.add_argument('--threads',type=int,default=4); a=p.parse_args()
s=importlib.util.spec_from_file_location('bench',Path(__file__).resolve().parent / 'benchmark_scalability.py'); m=importlib.util.module_from_spec(s); s.loader.exec_module(m)
orig_summary=m.summarize
def summarize_with_total(values):
    out=orig_summary(values); out['total_s']=float(sum(values)); return out
m.summarize=summarize_with_total
panel=pd.read_csv(a.panel,parse_dates=['session_date']).set_index('session_date'); u=pd.read_csv(a.universe_dir/f'universe_{a.size}.csv'); syms=u.symbol.tolist(); frame=panel[syms]; minobs=max(20,int(__import__('math').ceil(a.window*2/3)))
r=m.duckdb_sql_benchmark(frame,syms,a.window,5,minobs,a.reps,a.threads)
out={'universe_size':a.size,'window':a.window,'min_obs':minobs,'sessions':len(frame),'sql':r}
a.out.parent.mkdir(parents=True,exist_ok=True); a.out.write_text(json.dumps(out,indent=2)); print(json.dumps(out,indent=2))