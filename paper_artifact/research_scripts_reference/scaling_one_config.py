#!/usr/bin/env python3
"""Reproducible per-configuration scaling benchmark for FinRel.

Measures Numba six-sum incremental updates over the full source panel, NumPy
exhaustive recomputation of the latest snapshot, and DuckDB SQL self-join
recomputation of that same latest snapshot. SQL/NumPy latencies are repeated
snapshot-query timings, not an extrapolated full-history workload.
"""
from __future__ import annotations
import argparse, importlib.util, json, math, os, threading, time, resource, gc
from pathlib import Path
import duckdb, numpy as np, pandas as pd, psutil, numba
from finrel.core import RollingLeadLagMiner
from finrel.numba_incremental import NumbaRollingLeadLagMiner, warmup_numba_kernel


def monitor_start():
    proc=psutil.Process(os.getpid()); stop=threading.Event(); peak=[proc.memory_info().rss]
    def run():
        while not stop.wait(.002):
            try: peak[0]=max(peak[0],proc.memory_info().rss)
            except psutil.Error: pass
    th=threading.Thread(target=run,daemon=True); th.start()
    return stop,th,peak

def monitor_end(m):
    stop,th,peak=m; stop.set(); th.join(timeout=2)
    peak[0]=max(peak[0],psutil.Process(os.getpid()).memory_info().rss)
    return peak[0]/1024/1024

def numpy_exhaustive(data,window,max_lag,min_obs):
    data=np.asarray(data,dtype=np.float64); T,N=data.shape; end=T-1
    target_start=max(0,end-window+1); y=data[target_start:end+1]
    my=np.isfinite(y).astype(np.float64); y0=np.nan_to_num(y,nan=0.0); y2=y0*y0
    mats=[]
    for lag in range(1,max_lag+1):
        source_start=target_start-lag
        if source_start<0:
            pad=-source_start; x=np.vstack([np.full((pad,N),np.nan),data[0:end+1-lag]])[-len(y):]
        else: x=data[source_start:end+1-lag]
        mx=np.isfinite(x).astype(np.float64); x0=np.nan_to_num(x,nan=0.0); x2=x0*x0
        n=mx.T@my; sx=x0.T@my; sy=mx.T@y0; sxx=x2.T@my; syy=mx.T@y2; sxy=x0.T@y0
        dx=n*sxx-sx*sx; dy=n*syy-sy*sy
        den=np.sqrt(np.maximum(dx,0)*np.maximum(dy,0))
        with np.errstate(divide='ignore',invalid='ignore'): corr=(n*sxy-sx*sy)/den
        corr=np.clip(corr,-1,1); corr[(n<min_obs)|(den<=1e-12)]=np.nan; np.fill_diagonal(corr,np.nan)
        mats.append((np.rint(n).astype(np.int32),corr))
    return mats

def flatten_numpy(symbols,mats):
    ii,jj=np.where(~np.eye(len(symbols),dtype=bool))
    src=np.asarray(symbols,dtype=object)[ii]; tgt=np.asarray(symbols,dtype=object)[jj]
    frames=[]
    for li,(n,c) in enumerate(mats,1):
        frames.append(pd.DataFrame({'source':src,'target':tgt,'lag':li,
          'n':n[ii,jj].astype(np.int32),'correlation':c[ii,jj]}))
    return pd.concat(frames,ignore_index=True)

def sql_query(con,window,max_lag,min_obs,end_idx):
    start=max(0,end_idx-window+1)
    sql=f"""
    CREATE OR REPLACE TEMP TABLE sql_scores AS
    WITH lag_values AS (SELECT range::INTEGER AS lag FROM range(1,{max_lag+1})),
    pair_observations AS (
      SELECT x.symbol AS source,y.symbol AS target,l.lag,x.ret AS xret,y.ret AS yret
      FROM ret x CROSS JOIN lag_values l
      JOIN ret y ON y.session_idx=x.session_idx+l.lag
      WHERE y.session_idx BETWEEN {start} AND {end_idx}
        AND x.session_idx BETWEEN {max(0,start-max_lag)} AND {end_idx-1}
        AND x.symbol<>y.symbol
    )
    SELECT source,target,lag,
      count(*) FILTER(WHERE xret IS NOT NULL AND yret IS NOT NULL)::INTEGER AS n,
      CASE WHEN count(*) FILTER(WHERE xret IS NOT NULL AND yret IS NOT NULL)>={min_obs}
           THEN corr(xret,yret) ELSE NULL END AS correlation
    FROM pair_observations GROUP BY source,target,lag
    """
    con.execute(sql)
    return con.execute('SELECT * FROM sql_scores').fetchdf()

def compare_frames(got,expected,tol=2e-9):
    g=got.sort_values(['source','target','lag']).reset_index(drop=True)
    e=expected.sort_values(['source','target','lag']).reset_index(drop=True)
    if len(g)!=len(e): return {'all_passed':False,'rows_got':len(g),'rows_expected':len(e),'mismatches':None,'max_abs_error':None}
    nm=(g.n.to_numpy()!=e.n.to_numpy())
    a=g.correlation.to_numpy(float); b=e.correlation.to_numpy(float)
    null=(np.isfinite(a)!=np.isfinite(b)); both=np.isfinite(a)&np.isfinite(b)
    err=np.abs(a[both]-b[both]); maxerr=float(err.max()) if len(err) else 0.0
    mismatches=int(nm.sum()+null.sum()+np.count_nonzero(err>tol))
    return {'all_passed':mismatches==0,'rows_got':len(g),'rows_expected':len(e),'mismatches':mismatches,'max_abs_error':maxerr}

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--panel',type=Path,required=True); ap.add_argument('--universe-dir',type=Path,required=True); ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--size',type=int,required=True); ap.add_argument('--window',type=int,required=True); ap.add_argument('--max-lag',type=int,default=5)
    ap.add_argument('--numpy-reps',type=int,default=5); ap.add_argument('--sql-reps',type=int,default=3); ap.add_argument('--threads',type=int,default=1); ap.add_argument('--skip-sql',action='store_true'); ap.add_argument('--skip-python',action='store_true')
    a=ap.parse_args(); a.out.parent.mkdir(parents=True,exist_ok=True)
    allpanel=pd.read_csv(a.panel,parse_dates=['session_date']).set_index('session_date')
    uni=pd.read_csv(a.universe_dir/f'universe_{a.size}.csv'); symbols=uni.symbol.tolist(); frame=allpanel[symbols]; data=frame.to_numpy(np.float64)
    T,N=data.shape; W=a.window; L=a.max_lag; min_obs=max(20,math.ceil(2*W/3)); end=T-1
    # Warmup is explicitly timed and excluded from the steady-state update distribution.
    t0=time.perf_counter(); warmup_numba_kernel(); jit_s=time.perf_counter()-t0
    # Numba incremental full stream.
    m=monitor_start(); miner=NumbaRollingLeadLagMiner(symbols,T,W,L,min_obs); updates=[]
    for row in data:
        t0=time.perf_counter(); miner.update_array(row); updates.append(time.perf_counter()-t0)
    nstate,cstate=miner.current_arrays(); numba_peak=monitor_end(m)
    numba_state_bytes=int(miner.history.nbytes+miner.stats.nbytes)
    # Exhaustive NumPy latest-snapshot recomputation repeated on identical input.
    numpy_times=[]; mats=None; m=monitor_start()
    for _ in range(a.numpy_reps):
        t0=time.perf_counter(); mats=numpy_exhaustive(data,W,L,min_obs); numpy_times.append(time.perf_counter()-t0)
    numpy_peak=monitor_end(m); expected=flatten_numpy(symbols,mats)
    offdiag=~np.eye(N,dtype=bool); nmis=0; nullmis=0; maxerr=0.0
    for li,(en,ec) in enumerate(mats):
        nmis+=int(np.count_nonzero(nstate[li][offdiag]!=en[offdiag]))
        aa=cstate[li][offdiag]; bb=ec[offdiag]; nullmis+=int(np.count_nonzero(np.isfinite(aa)!=np.isfinite(bb)))
        both=np.isfinite(aa)&np.isfinite(bb)
        if both.any(): maxerr=max(maxerr,float(np.max(np.abs(aa[both]-bb[both]))))
    numba_correct={'all_passed':nmis==0 and nullmis==0 and maxerr<=2e-9,'count_mismatches':nmis,'null_mismatches':nullmis,'max_abs_error':maxerr}
    # Release Numba state before measuring NumPy's own process peak RSS.
    del miner, nstate, cstate
    gc.collect()
    # DuckDB SQL table build and repeated latest-snapshot query.
    sql_result=None
    if not a.skip_sql:
        long=pd.DataFrame({'session_idx':np.repeat(np.arange(T),N),'symbol':np.tile(symbols,T),'ret':data.reshape(-1)})
        con=duckdb.connect(':memory:'); con.execute(f'SET threads={a.threads}'); con.execute("SET memory_limit='4GB'")
        t0=time.perf_counter(); con.register('long_input',long); con.execute('CREATE TABLE ret AS SELECT * FROM long_input ORDER BY session_idx,symbol'); con.unregister('long_input'); load_s=time.perf_counter()-t0
        sql_times=[]; sql_got=None; m=monitor_start()
        for _ in range(a.sql_reps):
            t0=time.perf_counter(); sql_got=sql_query(con,W,L,min_obs,end); sql_times.append(time.perf_counter()-t0)
        sql_peak=monitor_end(m); sql_correct=compare_frames(sql_got,expected)
        con.close()
        sql_result={'query':'self-join on session_idx+lag, pairwise count and CORR aggregation',
          'threads':a.threads,'table_load_s_excluded_from_query_latency':load_s,'snapshot_repetitions':a.sql_reps,
          'snapshot_median_s':float(np.median(sql_times)),'snapshot_p95_s':float(np.percentile(sql_times,95)),
          'total_measured_snapshot_s':float(sum(sql_times)),'peak_rss_mb':sql_peak,'correctness_vs_numpy':sql_correct}
    # Optional Python-object reference at W=120 for overhead analysis.
    python_result=None
    if W==120 and not a.skip_python:
        m=monitor_start(); py=RollingLeadLagMiner(symbols,window=W,max_lag=L,min_obs=min_obs); py_times=[]
        for row in data:
            vals={s:(float(v) if np.isfinite(v) else float('nan')) for s,v in zip(symbols,row)}
            t0=time.perf_counter(); py.update_fast(vals); py_times.append(time.perf_counter()-t0)
        python_peak=monitor_end(m)
        python_result={'total_update_call_s':float(sum(py_times)),'update_p50_ms':float(np.median(py_times)*1000),
          'update_p95_ms':float(np.percentile(py_times,95)*1000),'peak_rss_mb':python_peak,
          'numba_over_python_total_speedup':float(sum(py_times)/sum(updates))}
    result={'configuration':{'universe_size':N,'non_index_series':int((~uni.is_index).sum()),'index_series':int(uni.is_index.sum()),
       'sessions':T,'first_date':str(frame.index.min().date()),'last_date':str(frame.index.max().date()),'window':W,'max_lag':L,'min_obs':min_obs},
      'compiled_implementation':{'library':'Numba','version':numba.__version__,'decorator':'numba.njit(cache=True)','backend':'LLVM native CPU code via Numba/llvmlite; no GPU',
       'jit_compile_warmup_s_excluded':jit_s,'total_update_call_s':float(sum(updates)),
       'update_p50_ms':float(np.median(updates)*1000),'update_p95_ms':float(np.percentile(updates,95)*1000),
       'sessions_per_update_call_s':float(T/sum(updates)),'peak_rss_mb':numba_peak,'state_array_bytes':numba_state_bytes,
       'correctness_vs_numpy':numba_correct},
      'numpy_exhaustive':{'snapshot_repetitions':a.numpy_reps,'snapshot_median_s':float(np.median(numpy_times)),
       'snapshot_p95_s':float(np.percentile(numpy_times,95)),'total_measured_snapshot_s':float(sum(numpy_times)),
       'peak_rss_mb':numpy_peak},
      'duckdb_sql':sql_result,
      'python_reference':python_result}
    a.out.write_text(json.dumps(result,indent=2)); print(json.dumps(result,indent=2))
if __name__=='__main__': main()