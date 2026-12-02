from __future__ import annotations
import argparse,json,time
from pathlib import Path
import numpy as np,pandas as pd
from real_experiment_paths import ROOT
from finrel.incremental import CheckpointedRollingLeadLagMiner
from finrel.core import RollingLeadLagMiner
from finrel.bounded_replay import replay_correction_from_checkpoint,score_frames_equal


def summarize(values):
    return {"median_s":float(np.median(values)),"p95_s":float(np.percentile(values,95)),
            "min_s":float(np.min(values)),"max_s":float(np.max(values)),"samples":len(values)}

def exhaustive_numpy_reference(frame,window,max_lag,min_obs):
    """Independent exhaustive NumPy computation for one target-session snapshot."""
    data=frame.to_numpy(dtype=float); symbols=list(frame.columns); T=len(data)-1
    lo=max(0,T-window+1); out=[]
    for i,src in enumerate(symbols):
        for j,tgt in enumerate(symbols):
            if i==j: continue
            for lag in range(1,max_lag+1):
                a=max(lo,lag)
                x=data[a-lag:T+1-lag,i]; y=data[a:T+1,j]
                valid=np.isfinite(x)&np.isfinite(y); x=x[valid]; y=y[valid]; n=len(x)
                corr=np.nan
                if n>=min_obs:
                    sx=x.sum(); sy=y.sum()
                    dx=n*np.dot(x,x)-sx*sx; dy=n*np.dot(y,y)-sy*sy
                    if dx>1e-12 and dy>1e-12:
                        corr=float(np.clip((n*np.dot(x,y)-sx*sy)/np.sqrt(dx*dy),-1,1))
                out.append((src,tgt,lag,n,corr))
    return pd.DataFrame(out,columns=["source","target","lag","n","correlation"])

def run_full_with_snapshots(corrected_rows,symbols,window,max_lag,min_obs,d,impact_end,sample_idxs):
    miner=RollingLeadLagMiner(symbols,window,max_lag,min_obs); states={}; sample_scores={}
    for idx,row in enumerate(corrected_rows):
        miner.update_fast(row)
        if d<=idx<=impact_end:
            states[idx]=miner._stats_array.copy()
            if idx in sample_idxs: sample_scores[idx]=miner.current_scores()
    return states,sample_scores

def run_checkpoint_snapshots(cp,d,sym,new,stop_idx,capture_end,sample_idxs):
    cp.raw_rows[d][sym]=float(new)
    base=max(i for i in cp.checkpoints if i<d)
    cp._restore(cp.checkpoints[base]); cp.miner.revision+=1
    states={}; sample_scores={}
    for idx in range(base+1,stop_idx+1):
        cp.miner.update_fast(cp.raw_rows[idx])
        if d<=idx<=capture_end:
            states[idx]=cp.miner._stats_array.copy()
            if idx in sample_idxs: sample_scores[idx]=cp.current_scores()
    return states,sample_scores,base

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--root",type=Path,default=Path(__file__).resolve().parents[2])
    ap.add_argument("--positions",type=int,default=30)
    ap.add_argument("--repetitions",type=int,default=3)
    ap.add_argument("--checkpoint-every",type=int,default=50)
    ap.add_argument("--window",type=int,default=120)
    ap.add_argument("--max-lag",type=int,default=5)
    ap.add_argument("--min-obs",type=int,default=80)
    ap.add_argument("--position-start",type=int,default=0)
    ap.add_argument("--position-count",type=int,default=None)
    ap.add_argument("--output-suffix",type=str,default="")
    args=ap.parse_args()
    if args.positions<30: raise ValueError("At least 30 correction positions are required")
    if args.repetitions<3: raise ValueError("At least 3 repetitions required")
    root=args.root.resolve()
    panel=pd.read_csv(root/"tables"/"price_log_return_panel.csv",parse_dates=["observed_price_date"])
    dates=panel.pop("observed_price_date"); frame=panel
    symbols=list(frame.columns); rows=frame.to_dict("records"); n=len(rows)
    positions=np.unique(np.linspace(max(args.max_lag+2,10),n-1,args.positions,dtype=int))
    if len(positions)<30: raise RuntimeError("Fewer than 30 unique correction positions")
    if args.position_start<0 or args.position_start>=len(positions):
        raise ValueError("position-start is outside the correction-position list")
    selected=positions[args.position_start:args.position_start+args.position_count if args.position_count else None]
    corrections=[]
    for idx in selected:
        vals=frame.iloc[int(idx)].to_numpy(dtype=float); finite=np.flatnonzero(np.isfinite(vals))
        if not len(finite): raise RuntimeError(f"No finite values at correction position {idx}")
        sym_idx=int(finite[(int(idx)*7)%len(finite)]); sym=symbols[sym_idx]
        old=float(frame.iloc[int(idx),sym_idx])
        corrections.append((int(idx),sym,old,old+0.01,str(pd.Timestamp(dates.iloc[int(idx)]).date())))

    records=[]; max_error=0.0; snapshot_checks=0; reference_checks=0
    for pos_no,(d,sym,old,new,iso_date) in enumerate(corrections,1):
        impact_end=min(n-1,d+args.window+args.max_lag-1)
        # Checkpointed source state is constructed before timing; its checkpoints
        # are snapshots of the original, uncorrected stream.
        cp=CheckpointedRollingLeadLagMiner(symbols,window=args.window,max_lag=args.max_lag,
            min_obs=args.min_obs,checkpoint_every=args.checkpoint_every)
        for row in rows: cp.update_fast(row)
        base_idx=max(i for i in cp.checkpoints if i<d)
        corrected_rows=[dict(r) for r in rows]; corrected_rows[d][sym]=new

        # One untimed correctness pass captures every affected intermediate score
        # snapshot from each strategy.
        sample_idxs=sorted(set([d,(d+impact_end)//2,impact_end]))
        full_states,full_samples=run_full_with_snapshots(corrected_rows,symbols,args.window,
            args.max_lag,args.min_obs,d,impact_end,set(sample_idxs))
        suffix_states,suffix_samples,base_suffix=run_checkpoint_snapshots(
            cp,d,sym,new,n-1,impact_end,set(sample_idxs))
        bounded_states,bounded_samples,base_bounded=run_checkpoint_snapshots(
            cp,d,sym,new,impact_end,impact_end,set(sample_idxs))
        assert base_suffix==base_idx==base_bounded
        if set(full_states)!=set(suffix_states) or set(full_states)!=set(bounded_states):
            raise AssertionError(f"Snapshot coverage differs at correction {d}")
        ordered=sorted(full_states)
        full_stack=np.stack([full_states[k] for k in ordered])
        suffix_stack=np.stack([suffix_states[k] for k in ordered])
        bounded_stack=np.stack([bounded_states[k] for k in ordered])
        if not np.allclose(full_stack,suffix_stack,atol=2e-10,rtol=2e-10):
            raise AssertionError(f"Full vs suffix stats differ d={d}")
        if not np.allclose(full_stack,bounded_stack,atol=2e-10,rtol=2e-10):
            raise AssertionError(f"Full vs bounded stats differ d={d}")
        snapshot_checks+=2*len(ordered)
        # Independent exhaustive checks at beginning, midpoint and end of the
        # correction-impact interval for every correction position.
        for t_idx in sample_idxs:
            ref=exhaustive_numpy_reference(frame.iloc[:t_idx+1].assign(**{sym:
                frame.iloc[:t_idx+1][sym].where(frame.index[:t_idx+1]!=d,new)}),
                args.window,args.max_lag,args.min_obs)
            for candidate in (full_samples[t_idx],suffix_samples[t_idx],bounded_samples[t_idx]):
                if not score_frames_equal(candidate,ref):
                    raise AssertionError(f"Exhaustive reference mismatch d={d}, t={t_idx}")
                reference_checks+=1
                a=candidate.sort_values(["source","target","lag"]).reset_index(drop=True)
                b=ref.sort_values(["source","target","lag"]).reset_index(drop=True)
                err=np.abs(a.correlation.to_numpy()-b.correlation.to_numpy())
                if np.isfinite(err).any(): max_error=max(max_error,float(np.nanmax(err)))

        # Timed runs. Initial checkpoint construction is excluded for suffix and
        # bounded replay; this is correction processing latency, not ingestion.
        full_times=[]; suffix_times=[]; bounded_times=[]
        for rep in range(1,args.repetitions+1):
            t0=time.perf_counter()
            full_miner=RollingLeadLagMiner(symbols,args.window,args.max_lag,args.min_obs)
            for row in corrected_rows: full_miner.update_fast(row)
            full_times.append(time.perf_counter()-t0)

            t0=time.perf_counter()
            replay_correction_from_checkpoint(cp,correction_session_idx=d,
                correction_symbol=sym,corrected_value=new,stop_session_idx=n-1)
            suffix_times.append(time.perf_counter()-t0)

            t0=time.perf_counter()
            _,bounded_n,_=replay_correction_from_checkpoint(cp,
                correction_session_idx=d,correction_symbol=sym,corrected_value=new,
                stop_session_idx=impact_end)
            bounded_times.append(time.perf_counter()-t0)
        for rep in range(args.repetitions):
            records.append({
              "position_number":pos_no,"correction_index":d,"correction_date":iso_date,
              "symbol":sym,"repetition":rep+1,
              "full_recompute_s":full_times[rep],"checkpoint_suffix_s":suffix_times[rep],
              "bounded_window_s":bounded_times[rep],
              "full_replayed_sessions":n,
              "checkpoint_replayed_sessions":n-base_idx-1,
              "bounded_replayed_sessions":impact_end-base_idx,
              "checkpoint_base_index":base_idx,"bounded_stop_index":impact_end,
              "affected_snapshot_count":impact_end-d+1
            })
        print(f"position {pos_no}/{len(corrections)} d={d} base={base_idx} "
              f"suffix={n-base_idx-1} bounded={impact_end-base_idx} affected={impact_end-d+1}",flush=True)

    df=pd.DataFrame(records)
    output={
      "label":"REAL_NEPSE_PRICE_RETURN_PANEL_CONTROLLED_INJECTED_CORRECTIONS",
      "synthetic":False,
      "correction_type":"controlled +0.01 log-return fixture; not a source-reported historical correction",
      "semantics":"Replays every intermediate rolling score state affected by one correction, from d through d+W+L-1. Does not merely rebuild the current endpoint state.",
      "dataset":{"sessions":n,"assets":len(symbols),"first_date":str(pd.Timestamp(dates.min()).date()),
        "last_date":str(pd.Timestamp(dates.max()).date())},
      "parameters":{"window":args.window,"max_lag":args.max_lag,"min_obs":args.min_obs,
        "checkpoint_interval":args.checkpoint_every,"correction_positions":len(corrections),
        "repetitions_per_position":args.repetitions,"timed_trials_per_method":len(records)},
      "methods":{
        "full_recompute":{"timing":summarize(df.full_recompute_s),"replayed_sessions":n},
        "checkpoint_suffix_replay":{"timing":summarize(df.checkpoint_suffix_s),
          "median_replayed_sessions":float(df.checkpoint_replayed_sessions.median())},
        "bounded_window_replay":{"timing":summarize(df.bounded_window_s),
          "median_replayed_sessions":float(df.bounded_replayed_sessions.median()),
          "affected_intermediate_snapshots_per_correction":"min(W+L, remaining sessions)",
          "replay_bound":"checkpoint_interval + W + L - 1 (approximately)"},
      },
      "speedups":{
        "bounded_vs_full_median":float(df.full_recompute_s.median()/df.bounded_window_s.median()),
        "bounded_vs_checkpoint_suffix_median":float(df.checkpoint_suffix_s.median()/df.bounded_window_s.median()),
        "checkpoint_vs_full_median":float(df.full_recompute_s.median()/df.checkpoint_suffix_s.median())
      },
      "replay_reduction":{
        "bounded_vs_full_fraction":float(1-df.bounded_replayed_sessions.median()/n),
        "bounded_vs_checkpoint_suffix_median_sessions_fraction":
          float(1-df.bounded_replayed_sessions.median()/df.checkpoint_replayed_sessions.median())
      },
      "correctness":{"intermediate_snapshot_comparisons":snapshot_checks,
        "exhaustive_reference_comparisons":reference_checks,
        "all_passed":True,"max_abs_correlation_error_vs_exhaustive":max_error},
      "per_position":df.groupby(["position_number","correction_index","correction_date","symbol"],as_index=False).agg(
        full_median_s=("full_recompute_s","median"),
        checkpoint_median_s=("checkpoint_suffix_s","median"),
        bounded_median_s=("bounded_window_s","median"),
        checkpoint_sessions=("checkpoint_replayed_sessions","median"),
        bounded_sessions=("bounded_replayed_sessions","median"),
        affected_snapshots=("affected_snapshot_count","first")).to_dict("records"),
      "limitations":[
        "Corrections are controlled injections into the real observed-return panel, not source-reported historical revisions.",
        "Correction latency excludes initial data ingestion and checkpoint construction.",
        "Single-process local timings; no concurrent writers, persistence, crash recovery, or production SLA.",
        "Only rolling correlation score snapshots are replayed; downstream validation and temporal publication are not included in this benchmark."
      ]
    }
    suffix=("_"+args.output_suffix) if args.output_suffix else ""
    report=root/"reports"/f"bounded_replay_experiment{suffix}.json"
    csv=root/"reports"/f"bounded_replay_trials{suffix}.csv"
    report.parent.mkdir(parents=True,exist_ok=True)
    report.write_text(json.dumps(output,indent=2)); df.to_csv(csv,index=False)
    print(json.dumps(output,indent=2)); print("Saved",report,"and",csv)
if __name__=="__main__": main()