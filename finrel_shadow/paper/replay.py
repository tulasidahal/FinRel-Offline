"""Replay real historical returns with the paper's recorded +0.01 correction schedule.
New implementation uses the operational vectorized engine. It is NOT the original timed implementation.
"""
import argparse, copy, json, time
from pathlib import Path
import numpy as np
import pandas as pd
from ..engine import Engine
from .run import save

def independent(data,t,window=120,lagmax=5,min_obs=80):
    # Pairwise direct centered correlation (independent of rolling six sums).
    N=data.shape[1]; count=np.zeros((lagmax,N,N),int); result=np.full(count.shape,np.nan)
    for lag in range(1,lagmax+1):
        lo=max(lag,t-window+1); x=data[lo-lag:t+1-lag]; y=data[lo:t+1]
        for i in range(N):
            for j in range(N):
                if i==j: continue
                ok=np.isfinite(x[:,i])&np.isfinite(y[:,j]); a=x[ok,i]; b=y[ok,j]; n=len(a); count[lag-1,i,j]=n
                if n<min_obs: continue
                a=a-a.mean(); b=b-b.mean(); sx=a@a; sy=b@b
                if n*sx>1e-12 and n*sy>1e-12: result[lag-1,i,j]=np.clip((a@b)/np.sqrt(sx*sy),-1,1)
    return count,result

def run(panel,reference,out,reps=20,positions=None):
    frame=pd.read_csv(panel,index_col=0,parse_dates=True,float_precision='round_trip'); data=frame.to_numpy(float); symbols=list(frame.columns); T,N=data.shape
    if (T,N)!=(2035,20): raise ValueError(f'Paper replay expects (2035,20), got {(T,N)}; do not force a count')
    schedule=pd.read_csv(reference).drop_duplicates('correction_index').sort_values('correction_index')
    if len(schedule)!=30: raise ValueError('Original 30-position schedule missing')
    for row in schedule.itertuples(index=False):
        if str(frame.index[row.correction_index].date())!=row.correction_date or row.symbol not in symbols or not np.isfinite(data[row.correction_index,symbols.index(row.symbol)]): raise ValueError(f'Recorded correction date or symbol not recoverable: {row.correction_index}, {row.correction_date}, {row.symbol}')
    schedule=schedule if positions is None else schedule.iloc[:positions]
    out.mkdir(parents=True,exist_ok=False); checkpoints={-1:Engine(symbols,120,5,80)}; base=copy.deepcopy(checkpoints[-1]);
    for i,x in enumerate(data):
        base.append(x)
        if (i+1)%50==0: checkpoints[i]=copy.deepcopy(base)
    trials=[]; checks=0; ref_checks=0; maxerr=0.; offdiag=np.broadcast_to(~np.eye(N,dtype=bool),(5,N,N))
    for row in schedule.itertuples(index=False):
        d=int(row.correction_index); j=symbols.index(row.symbol); changed=data.copy(); changed[d,j]+=.01; cp=max(i for i in checkpoints if i<d); stop=min(T-1,d+124); sample=sorted(set([d,(d+stop)//2,stop])); states={}
        if cp!=row.checkpoint_base_index or stop!=row.bounded_stop_index: raise AssertionError('Recorded correction schedule disagrees')
        def execute(start,end,capture=False):
            e=copy.deepcopy(checkpoints[start]); ss={}; scores={}
            for idx in range(start+1,end+1):
                e.append(changed[idx])
                if capture and d<=idx<=stop:
                    ss[idx]=e.stats.copy()
                    if idx in sample: scores[idx]=e.scores()
            return ss,scores
        f,fs=execute(-1,T-1,True); s,ss=execute(cp,T-1,True); b,bs=execute(cp,stop,True)
        if set(f)!=set(s) or set(f)!=set(b): raise AssertionError('Affected state keys differ')
        for idx in f:
            np.testing.assert_allclose(f[idx],s[idx],atol=2e-10,rtol=2e-10); np.testing.assert_allclose(f[idx],b[idx],atol=2e-10,rtol=2e-10); checks+=2
        for idx in sample:
            nr,rr=independent(changed,idx)
            for ns,rs in (fs[idx],ss[idx],bs[idx]):
                np.testing.assert_array_equal(ns[offdiag],nr[offdiag]); np.testing.assert_allclose(rs[offdiag],rr[offdiag],atol=2e-10,rtol=2e-10,equal_nan=True); both=np.isfinite(rs)&np.isfinite(rr)&offdiag
                if both.any(): maxerr=max(maxerr,float(np.max(np.abs(rs[both]-rr[both]))))
                ref_checks+=1
        for rep in range(reps):
            ts=[]
            for start,end in [(-1,T-1),(cp,T-1),(cp,stop)]:
                t=time.perf_counter(); execute(start,end); ts.append(time.perf_counter()-t)
            trials.append([d,row.correction_date,row.symbol,rep+1,*ts,T,T-cp-1,stop-cp])
        print(f'PASS correction {d} at {row.correction_date}; {len(f)} affected states',flush=True)
    f=pd.DataFrame(trials,columns=['correction_index','correction_date','symbol','rep','full_s','suffix_s','bounded_s','full_sessions','suffix_sessions','bounded_sessions']); f.to_csv(out/'trials.csv',index=False)
    med=f[['full_s','suffix_s','bounded_s']].median(); report={'source':'real adjusted-price return panel, controlled +0.01 corrections (not vendor revisions)','implementation':'new vectorized operational engine; not historical timing parity','positions':len(schedule),'repetitions':reps,'trials_per_method':len(f),'intermediate_comparisons':checks,'exhaustive_comparisons':ref_checks,'maximum_abs_error':maxerr,'median_ms':{k:float(v*1000) for k,v in med.items()},'p95_ms':{k:float(v*1000) for k,v in f[['full_s','suffix_s','bounded_s']].quantile(.95).items()},'median_sessions':{k:float(v) for k,v in f[['full_sessions','suffix_sessions','bounded_sessions']].median().items()},'full_to_bounded_ratio':float(med.full_s/med.bounded_s),'suffix_to_bounded_ratio':float(med.suffix_s/med.bounded_s),'all_passed':True}
    save(out/'summary.json',report); print(json.dumps(report,indent=2)); return report

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--panel',type=Path,required=True); p.add_argument('--recorded-schedule',type=Path,required=True); p.add_argument('--output',type=Path,required=True); p.add_argument('--repetitions',type=int,default=20); p.add_argument('--positions',type=int,choices=range(1,31)); a=p.parse_args()
    if not 1<=a.repetitions<=20: p.error('repetitions must be 1–20')
    run(a.panel,a.recorded_schedule,a.output,a.repetitions,a.positions)
if __name__=='__main__': main()
