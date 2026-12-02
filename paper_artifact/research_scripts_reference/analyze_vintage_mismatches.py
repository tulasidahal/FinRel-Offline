#!/usr/bin/env python3
"""Descriptive source-vintage mismatch diagnostics for FinRel Item E.

Inputs are the existing unique matched-key reconciliation export, the raw
mismatch reconciliation export, a unique-key symbol summary, and the original
adjusted-label source extracted into DuckDB. This does not reconstruct or verify
corporate actions; all inferred discontinuities are labelled diagnostic proxies.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import math
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

INDEX_SYMBOLS = {
    "NEPSE", "FINANCE", "BANKING", "HYDROPOWER", "SENSITIVE", "FLOAT",
    "SENFLOAT", "OTHERS", "DEVBANK", "HOTELS", "INVESTMENT",
    "LIFEINSU", "MANUFACTURE", "MICROFINANCE", "MUTUAL", "NONLIFEINSU", "TRADING"
}


def sha256(path: Path) -> str:
    h=hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(8*1024*1024),b""):
            h.update(chunk)
    return h.hexdigest()


def ratio_band(x):
    if not np.isfinite(x) or x<=0: return "undefined_or_nonpositive"
    if x<0.25: return "below_0.25"
    if x<0.50: return "0.25_to_0.50"
    if x<0.80: return "0.50_to_0.80"
    if x<0.95: return "0.80_to_0.95"
    if x<=1.05: return "0.95_to_1.05"
    return "above_1.05"


def proximity_to_events(df:pd.DataFrame,event_mask:np.ndarray,radius:int) -> np.ndarray:
    result=np.zeros(len(df),dtype=bool)
    if not event_mask.any(): return result
    for _,idx in df.groupby("symbol",sort=False).indices.items():
        idx=np.asarray(idx,dtype=np.int64)
        positions=df.iloc[idx]["adj_seq"].to_numpy(dtype=np.int64)
        events=positions[event_mask[idx]]
        if not len(events):continue
        closest=np.searchsorted(events,positions)
        left=np.clip(closest-1,0,len(events)-1)
        right=np.clip(closest,0,len(events)-1)
        mindist=np.minimum(np.abs(positions-events[left]),np.abs(positions-events[right]))
        result[idx]=mindist<=radius
    return result


def analyze(input_dir:Path,out:Path)->dict:
    input_dir=input_dir.resolve();out=out.resolve();out.mkdir(parents=True,exist_ok=True)
    ufile=input_dir/"daywise_adjusted_unique_close_differences.csv"
    rfile=input_dir/"daywise_adjusted_close_differences.csv"
    sfile=input_dir/"daywise_adjusted_unique_symbol_summary.csv"
    jfile=input_dir/"daywise_unique_reconciliation.json"
    dbfile=input_dir/"finrel_item_d_prices.duckdb"
    for path in (ufile,rfile,sfile,jfile,dbfile):
        if not path.is_file(): raise FileNotFoundError(path)
    recon=json.loads(jfile.read_text())
    con=duckdb.connect(":memory:")
    con.execute("SET threads=4")
    con.execute(f"ATTACH '{dbfile.as_posix()}' AS src (READ_ONLY)")
    con.execute("""
        CREATE TEMP TABLE differences AS
        SELECT symbol,CAST(session_date AS DATE) session_date,
               CAST(daywise_close AS DOUBLE) daywise_close,
               CAST(adjusted_close AS DOUBLE) adjusted_close,
               CAST(close_difference AS DOUBLE) close_difference,
               CAST(close_ratio AS DOUBLE) close_ratio
        FROM read_csv_auto(?,header=true)
    """,[str(ufile)]).fetchall()
    con.execute("""
        CREATE TEMP TABLE raw_unique AS
        SELECT symbol,CAST(session_date AS DATE) session_date,
             max(CAST(previous_closing AS DOUBLE)) previous_closing,
             max(CAST(raw_volume AS DOUBLE)) raw_volume,
             max(CAST(adjusted_volume AS DOUBLE)) adjusted_volume
        FROM read_csv_auto(?,header=true) GROUP BY 1,2
    """,[str(rfile)]).fetchall()
    con.execute("""
        CREATE TEMP VIEW adj AS
        SELECT symbol, session_date, close,
               row_number() OVER(PARTITION BY symbol ORDER BY session_date)-1 adj_seq,
               lag(close) OVER(PARTITION BY symbol ORDER BY session_date) prev_adj_close
        FROM src.livedata_adjusted
    """).fetchall()
    con.execute("""
        CREATE TEMP TABLE symbol_m AS
        SELECT symbol,CAST(matched_days AS BIGINT) matched_days,
             CAST(different_days AS BIGINT) different_days,
             CAST(median_ratio AS DOUBLE) median_ratio
        FROM read_csv_auto(?,header=true)
    """,[str(sfile)]).fetchall()
    # Audit the supplied aggregate before using it.
    a=con.execute("""
        SELECT count(*) rows, count(DISTINCT symbol||'|'||CAST(session_date AS VARCHAR)) keys,
        count(DISTINCT symbol) symbols,
        count(*) FILTER(WHERE abs(close_difference)>0.01) differences_gt_cent,
        count(*) FILTER(WHERE close_ratio IS NULL OR NOT isfinite(close_ratio) OR close_ratio<=0) bad_ratio
        FROM differences
    """).fetchone()
    b=con.execute("SELECT sum(matched_days),sum(different_days) FROM symbol_m").fetchone()
    assert a[0]==a[1]==a[3]==recon["close_different_gt_0_01"]==308005,(a,recon)
    assert int(b[0])==recon["matched_unique_symbol_dates"]==540520
    assert int(b[1])==a[0]
    # Recheck that all mismatching adjusted closes really match values stored in the adjusted source.
    detail=con.execute("""
        SELECT d.symbol,d.session_date,year(d.session_date)::INTEGER AS year,
            d.daywise_close,d.adjusted_close,d.close_difference,d.close_ratio,
            a.adj_seq,a.prev_adj_close,
            r.previous_closing,r.raw_volume,r.adjusted_volume,
            p.close AS live_adjusted_close
        FROM differences d
        LEFT JOIN adj a ON a.symbol=d.symbol AND a.session_date=d.session_date
        LEFT JOIN src.livedata_adjusted p ON p.symbol=d.symbol AND p.session_date=d.session_date
        LEFT JOIN raw_unique r ON r.symbol=d.symbol AND r.session_date=d.session_date
        ORDER BY d.symbol,d.session_date
    """).fetchdf()
    if len(detail)!=308005 or detail.adj_seq.isna().any():
        raise AssertionError("Mismatch keys do not join one-to-one to adjusted source")
    delta=(detail.live_adjusted_close-detail.adjusted_close).abs()
    bad_val=int((delta.fillna(np.inf)>0.01).sum())
    if bad_val: raise AssertionError(f"{bad_val} mismatch export rows disagree with adjusted source")
    # Preserve source semantics and a previous-price proxy; no official corporate-action labels exist.
    detail["close_ratio"]=(detail["adjusted_close"]/detail["daywise_close"]).replace([np.inf,-np.inf],np.nan)
    detail["prev_seq"]=detail.groupby("symbol")["adj_seq"].shift(1)
    detail["prev_ratio"]=detail.groupby("symbol")["close_ratio"].shift(1)
    detail["consecutive_mismatch_observations"]=detail["adj_seq"].sub(detail["prev_seq"]).eq(1)
    r=detail.close_ratio.to_numpy(float); pr=detail.prev_ratio.to_numpy(float)
    can_use=detail.consecutive_mismatch_observations.to_numpy(bool)&np.isfinite(r)&np.isfinite(pr)&(r>0)&(pr>0)
    log_ratio_step=np.full(len(detail),np.nan)
    log_ratio_step[can_use]=np.log(r[can_use]/pr[can_use])
    detail["log_ratio_step"]=log_ratio_step
    detail["large_ratio_step_5pct"]=np.isfinite(log_ratio_step)&(np.abs(log_ratio_step)>=np.log(1.05))
    detail["large_ratio_step_20pct"]=np.isfinite(log_ratio_step)&(np.abs(log_ratio_step)>=np.log(1.20))
    detail["stable_ratio_1pct"]=np.isfinite(log_ratio_step)&(np.abs(log_ratio_step)<np.log(1.01))
    detail["within_5_observations_of_ratio_step_20pct"]=proximity_to_events(
       detail,detail.large_ratio_step_20pct.to_numpy(bool),radius=5)
    detail["within_5_observations_of_ratio_step_5pct"]=proximity_to_events(
       detail,detail.large_ratio_step_5pct.to_numpy(bool),radius=5)
    def log_change(now,prev):
        now=np.asarray(now,dtype=float); prev=np.asarray(prev,dtype=float)
        values=np.full(len(now),np.nan)
        ok=np.isfinite(now)&np.isfinite(prev)&(now>0)&(prev>0)
        values[ok]=np.log(now[ok]/prev[ok])
        return values
    detail["reported_daywise_log_change"]=log_change(detail.daywise_close,detail.previous_closing)
    detail["adjusted_prev_observation_log_change"]=log_change(detail.adjusted_close,detail.prev_adj_close)
    for threshold in (0.2,0.5):
        label=f"large_move_{int(threshold*100)}pct"
        detail[f"daywise_{label}"]=np.abs(detail.reported_daywise_log_change)>=np.log(1+threshold)
        detail[f"adjusted_{label}"]=np.abs(detail.adjusted_prev_observation_log_change)>=np.log(1+threshold)
    detail["ratio_band"]=pd.Series(r).map(ratio_band)
    detail["is_index_label"]=detail.symbol.isin(INDEX_SYMBOLS)
    # Export joined diagnostic values for independent auditing.
    detail.to_csv(out/"mismatch_daily_diagnostics.csv",index=False)
    # By year: proportion of mismatches over all adjusted rows, and rigorous bounds on
    # proportion of matched pairs given 209 unmatched adjusted rows in total.
    yrs=con.execute("""
        SELECT year(session_date)::INTEGER AS year, count(*) AS adjusted_source_rows
        FROM src.livedata_adjusted GROUP BY 1 ORDER BY 1
    """).fetchdf()
    yc=detail.groupby("year").agg(
       mismatch_keys=("symbol","size"),
       mismatch_symbols=("symbol","nunique"),
       median_ratio=("close_ratio","median"),
       ratio_steps_5pct=("large_ratio_step_5pct","sum"),
       ratio_steps_20pct=("large_ratio_step_20pct","sum"),
       near_step_20pct=("within_5_observations_of_ratio_step_20pct","sum"),
       raw_move_20pct=("daywise_large_move_20pct","sum"),
       adjusted_move_20pct=("adjusted_large_move_20pct","sum")
    ).reset_index()
    years=yrs.merge(yc,on="year",how="left").fillna({"mismatch_keys":0,"mismatch_symbols":0})
    years["mismatch_keys"]=years.mismatch_keys.astype(int)
    years["mismatch_symbols"]=years.mismatch_symbols.astype(int)
    unmatched_adjusted=int(recon["unmatched_adjusted_keys"])
    years["share_of_all_mismatches"]=years.mismatch_keys/recon["close_different_gt_0_01"]
    years["lower_bound_mismatch_rate_per_matched_key"]=years.mismatch_keys/years.adjusted_source_rows
    # The 209 unmatched adjusted keys have unknown year allocation. Worst case all
    # could be in this one year; rates are bounded, not falsely declared exact.
    years["upper_bound_mismatch_rate_per_matched_key"]=years.mismatch_keys/np.maximum(
        years.mismatch_keys,years.adjusted_source_rows-unmatched_adjusted)
    years.to_csv(out/"mismatch_by_year.csv",index=False)
    # Symbol denominators are exact from unique-key reconciliation export.
    sym=detail.groupby("symbol").agg(
        mismatch_keys=("symbol","size"),
        first_mismatch=("session_date","min"),last_mismatch=("session_date","max"),
        median_ratio=("close_ratio","median"),
        ratio_q10=("close_ratio",lambda z:float(z.quantile(.1))),
        ratio_q90=("close_ratio",lambda z:float(z.quantile(.9))),
        ratio_step_20pct=("large_ratio_step_20pct","sum"),
        near_step_20pct=("within_5_observations_of_ratio_step_20pct","sum"),
        consecutive_pairs=("consecutive_mismatch_observations","sum"),
        stable_ratio_1pct=("stable_ratio_1pct","sum"),
        daywise_moves_over_20pct=("daywise_large_move_20pct","sum"),
        adjusted_moves_over_20pct=("adjusted_large_move_20pct","sum")
    ).reset_index()
    sym=sym.merge(con.execute("SELECT * FROM symbol_m").fetchdf(),on="symbol",how="right")
    sym["mismatch_keys"]=sym.mismatch_keys.fillna(0).astype(int)
    sym=sym.rename(columns={"median_ratio_x":"median_ratio_mismatch_only", "median_ratio_y":"median_ratio_all_matched"})
    sym["mismatch_rate_of_matched_keys"]=sym.mismatch_keys/sym.matched_days
    sym["is_index_label"]=sym.symbol.isin(INDEX_SYMBOLS)
    sym.sort_values(["mismatch_keys","symbol"],ascending=[False,True]).to_csv(
        out/"mismatch_by_symbol.csv",index=False)
    # Ratio distributions are computed within mismatch keys only.
    bands=detail.groupby("ratio_band").agg(keys=("symbol","size"),symbols=("symbol","nunique")).reset_index()
    bands["share_of_mismatches"]=bands["keys"]/len(detail)
    bands.to_csv(out/"mismatch_ratio_bands.csv",index=False)
    # Export threshold-defined ratio regime discontinuities (diagnostic proxies).
    event_cols=["symbol","session_date","year","adj_seq","daywise_close","adjusted_close",
      "close_ratio","prev_ratio","log_ratio_step","reported_daywise_log_change",
      "adjusted_prev_observation_log_change","previous_closing"]
    detail.loc[detail.large_ratio_step_20pct,event_cols].to_csv(
        out/"ratio_step_events_20pct.csv",index=False)
    detail.loc[detail.large_ratio_step_5pct,event_cols].to_csv(
        out/"ratio_step_events_5pct.csv",index=False)
    # Annual profile, conditional on mismatch occurrence; never treat as matched-key rate.
    rannual=detail.groupby(["year","ratio_band"]).size().rename("mismatch_keys").reset_index()
    rannual.to_csv(out/"ratio_bands_by_year.csv",index=False)
    # Example high-concentration symbols and high ratio-change events; not endorsed as corporate actions.
    by_sym=sym.sort_values("mismatch_keys",ascending=False)
    top20=by_sym.head(20)
    top10=by_sym.head(10)
    valid_consecutive=detail.consecutive_mismatch_observations.to_numpy(bool)&np.isfinite(log_ratio_step)
    vol_ok=(detail.raw_volume.notna()&detail.adjusted_volume.notna())
    vol_equal=vol_ok&detail.raw_volume.sub(detail.adjusted_volume).abs().le(.01)
    raw_20=detail.daywise_large_move_20pct.to_numpy(bool)
    adj_20=detail.adjusted_large_move_20pct.to_numpy(bool)
    both_valid=(np.isfinite(detail.reported_daywise_log_change)&np.isfinite(detail.adjusted_prev_observation_log_change)).to_numpy(bool)
    extra={
       "all_source_mismatch_unique_key_count":int(len(detail)),
       "total_unique_matched_keys_from_reconciliation":int(recon["matched_unique_symbol_dates"]),
       "overall_mismatch_rate":len(detail)/int(recon["matched_unique_symbol_dates"]),
       "mismatch_symbols":int(detail.symbol.nunique()),
       "all_matched_symbols":int(len(sym)),
       "top_10_symbols_mismatch_count":int(top10.mismatch_keys.sum()),
       "top_10_symbols_share_of_mismatches":float(top10.mismatch_keys.sum()/len(detail)),
       "top_20_symbols_mismatch_count":int(top20.mismatch_keys.sum()),
       "top_20_symbols_share_of_mismatches":float(top20.mismatch_keys.sum()/len(detail)),
       "index_label_mismatches":int(detail.is_index_label.sum()),
       "index_label_mismatch_fraction":float(detail.is_index_label.mean()),
       "ratio_valid_positive":int(np.isfinite(r).sum()-(np.isfinite(r)&(r<=0)).sum()),
       "ratio_nonpositive_or_undefined":int((~np.isfinite(r)|(r<=0)).sum()),
       "mismatches_ratio_less_than_half":int(((r<.5)&np.isfinite(r)&(r>0)).sum()),
       "mismatches_ratio_between_0_99_and_1_01":int(((r>=.99)&(r<=1.01)).sum()),
       "median_valid_positive_ratio":float(np.nanmedian(r[(r>0)&np.isfinite(r)])),
       "consecutive_mismatch_observation_pairs":int(valid_consecutive.sum()),
       "consecutive_pairs_with_ratio_change_below_1pct":int(detail.stable_ratio_1pct.sum()),
       "consecutive_pairs_with_ratio_change_below_1pct_fraction":float(detail.stable_ratio_1pct.sum()/max(1,valid_consecutive.sum())),
       "ratio_step_5pct_events":int(detail.large_ratio_step_5pct.sum()),
       "ratio_step_20pct_events":int(detail.large_ratio_step_20pct.sum()),
       "consecutive_pairs_log_ratio_abs_p50":float(np.nanmedian(np.abs(log_ratio_step))),
       "consecutive_pairs_log_ratio_abs_p95":float(np.nanpercentile(np.abs(log_ratio_step),95)),
       "consecutive_pairs_log_ratio_abs_p99":float(np.nanpercentile(np.abs(log_ratio_step),99)),
       "mismatches_within_5_observations_of_20pct_step":int(detail.within_5_observations_of_ratio_step_20pct.sum()),
       "mismatches_within_5_observations_of_20pct_step_fraction":float(detail.within_5_observations_of_ratio_step_20pct.mean()),
       "mismatches_within_5_observations_of_5pct_step":int(detail.within_5_observations_of_ratio_step_5pct.sum()),
       "raw_previous_close_available_and_positive":int(np.isfinite(detail.reported_daywise_log_change).sum()),
       "adjusted_previous_close_available_and_positive":int(np.isfinite(detail.adjusted_prev_observation_log_change).sum()),
       "mismatched_keys_with_both_move_proxies":int(both_valid.sum()),
       "raw_large_moves_20pct_given_previous_closing":int(raw_20.sum()),
       "adjusted_large_moves_20pct":int(adj_20.sum()),
       "raw_large_and_adjusted_not_large_20pct":int((raw_20&~adj_20&both_valid).sum()),
       "raw_and_adjusted_large_20pct":int((raw_20&adj_20&both_valid).sum()),
       "adjusted_large_and_raw_not_large_20pct":int((~raw_20&adj_20&both_valid).sum()),
       "mismatch_keys_with_both_volume_values":int(vol_ok.sum()),
       "equal_volumes_within_cent":int(vol_equal.sum()),
       "volume_equal_fraction_when_both_available":float(vol_equal.sum()/max(1,vol_ok.sum())),
       "matched_daywise_source_sql_available_in_this_package":False,
       "corrected_for_corporate_actions":False,
       "verified_corporate_action_events":None,
       "corporate_action_ground_truth_available":False,
       "event_label":"Ratio-step thresholds are descriptive corporate-action-like proxies; no authoritative issuer event linkage is available"
    }
    years=years[years.year>=2012]
    topyear=years.sort_values("mismatch_keys",ascending=False).head(5)[["year","mismatch_keys"]].to_dict("records")
    summary={
        "input_sha256":{p.name:sha256(p) for p in (ufile,rfile,sfile,jfile,dbfile)},
        "source_provenance":{
          "adjusted_source_label":"livedata_adjusted",
          "daywise_source_label":"livedata_daywiselivedata",
          "original_daywise_sql_sha256_from_prior_reconciliation":"7246f2e627b4b5defc1d353e0bad0d6628edb2e936124aff186a9350c852a1dd",
          "original_daywise_sql_unavailable_in_current_package":True,
          "adjusted_db_rebuilt_from_user_sql_in_Item_D":True,
          "unique_matched_pair_reconciliation":"deduplicated daywise symbol/date; 1,640 exact duplicate key rows removed in prior pipeline"
        },
        "source_export_crosscheck":{
            "unique_difference_rows":int(a[0]),"unique_difference_keys":int(a[1]),
            "all_difference_keys_found_in_adjusted_source":True,
            "adjusted_price_mismatches_over_0_01_when_rejoining_source":bad_val,
            "source_symbols_in_unique_reconciliation":int(len(sym)),
            "exact_matched_keys_from_reconciliation":int(b[0]),
            "exact_diff_keys_from_reconciliation":int(b[1])
        },
        "metrics":extra,
        "highest_mismatch_count_years":topyear,
        "limitations":[
           "Adjusted and daywise provenance labels are not verified corporate-action processing definitions.",
           "The full daywise source SQL is absent from this package; existing unique-key reconciliation exports are the available daywise evidence.",
           "Factor ratio steps are statistical proxies, not confirmed corporate action event dates.",
           "Raw daywise move uses source previous_closing field; adjusted move uses previous observed adjusted close; conventions may differ.",
           "Annual numerator uses exact deduplicated mismatch keys; 209 unmatched adjusted keys have unknown year allocation, so per-year mismatch prevalence is reported as bounds.",
           "Only 308,005 mismatching matched keys are available at day level, so jump diagnostics are conditional on the mismatch cohort and are not whole-market enrichment tests.",
           "Descriptive mismatch analysis is retrospective; no historical source availability times are known."
        ]
    }
    (out/"concentration_summary.json").write_text(json.dumps(summary,indent=2,default=str))
    con.close()
    return summary


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--input",type=Path,default=Path(__file__).resolve().parents[1]/"input")
    ap.add_argument("--output",type=Path,default=Path(__file__).resolve().parents[1]/"reports")
    args=ap.parse_args()
    result=analyze(args.input,args.output)
    print(json.dumps({"provenance":result["source_provenance"],"metrics":result["metrics"],
      "highest_mismatch_count_years":result["highest_mismatch_count_years"]},indent=2))

if __name__=="__main__":main()