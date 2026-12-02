from __future__ import annotations
import argparse,csv,hashlib,json,time
from pathlib import Path
import duckdb
import numpy as np
import pandas as pd


COLUMNS=["id","date","symbol","open","high","low","close","volume","ltp","sector_id"]
INDEX_SYMBOLS={"NEPSE","FINANCE","BANKING","HYDROPOWER","SENSITIVE","FLOAT","SENFLOAT",
 "OTHERS","DEVBANK","HOTELS","INVESTMENT","LIFEINSU","MANUFACTURE","MICROFINANCE",
 "MUTUAL","NONLIFEINSU","TRADING"}


def parse_sql_to_csv(sql_path,csv_path):
    n=0; active=False
    with sql_path.open("r",encoding="utf-8",errors="strict") as inp, \
         csv_path.open("w",newline="",encoding="utf-8") as out:
        writer=csv.writer(out); writer.writerow(COLUMNS)
        for line_no,line in enumerate(inp,1):
            if line.startswith("INSERT INTO `livedata_adjusted`"):
                active=True; continue
            if not active: continue
            stripped=line.strip()
            if not stripped.startswith("("): continue
            if not (stripped.endswith("),") or stripped.endswith(");")):
                raise ValueError(f"Unexpected tuple termination at line {line_no}")
            values=next(csv.reader([stripped[1:-2]],delimiter=",",quotechar="'",
                escapechar="\\",skipinitialspace=True,strict=True))
            if len(values)!=len(COLUMNS):
                raise ValueError(f"Expected {len(COLUMNS)} columns at line {line_no}")
            writer.writerow(["" if x=="NULL" else x for x in values]); n+=1
            if stripped.endswith(");"): active=False
    if n==0: raise ValueError("No livedata_adjusted rows found")
    return n


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--sql",type=Path,required=True,help="Original livedata_adjusted MySQL dump")
    ap.add_argument("--root",type=Path,default=Path(__file__).resolve().parents[2])
    ap.add_argument("--start-date",default="2024-01-01")
    ap.add_argument("--core20",type=Path,default=None)
    args=ap.parse_args()
    root=args.root.resolve(); data=root/"data"; tables=root/"tables"; reports=root/"reports"
    for p in (data,tables,reports): p.mkdir(parents=True,exist_ok=True)
    csv_path=data/"livedata_adjusted_source.csv"; db_path=data/"finrel_item_d_prices.duckdb"
    t0=time.perf_counter()
    source_hash=hashlib.sha256(args.sql.read_bytes()).hexdigest()
    row_count=parse_sql_to_csv(args.sql,csv_path)
    if db_path.exists(): db_path.unlink()
    con=duckdb.connect(str(db_path)); con.execute("SET threads=4")
    con.execute(f"""
      CREATE TABLE livedata_adjusted AS
      SELECT TRY_CAST(id AS BIGINT) source_id,
        CAST(to_timestamp(TRY_CAST(date AS BIGINT)) AS DATE) session_date,
        symbol,TRY_CAST(open AS DOUBLE) open,TRY_CAST(high AS DOUBLE) high,
        TRY_CAST(low AS DOUBLE) low,TRY_CAST(close AS DOUBLE) close,
        TRY_CAST(volume AS DOUBLE) volume,TRY_CAST(ltp AS DOUBLE) ltp,
        TRY_CAST(sector_id AS INTEGER) sector_id
      FROM read_csv_auto('{csv_path.as_posix()}',header=true,nullstr='')
    """)
    audit=con.execute("""
      SELECT count(*) rows,count(DISTINCT symbol) symbols,
        count(DISTINCT session_date) dates,min(session_date) first_date,
        max(session_date) last_date,count(*) FILTER(WHERE close<=0) nonpositive_close,
        count(*)-count(DISTINCT symbol||'|'||CAST(session_date AS VARCHAR)) duplicate_keys
      FROM livedata_adjusted
    """).fetchdf().iloc[0].to_dict()
    recent=con.execute("""
      SELECT session_date,symbol,close FROM livedata_adjusted
      WHERE session_date>=CAST(? AS DATE) ORDER BY session_date,symbol
    """,[args.start_date]).fetchdf()
    recent["session_date"]=pd.to_datetime(recent.session_date)
    close=(recent.pivot(index="session_date",columns="symbol",values="close")
      .sort_index().reindex(columns=sorted(recent.symbol.unique())))
    close=close.where(close>0)
    all_symbols=list(close.columns)
    non_index=[s for s in all_symbols if s not in INDEX_SYMBOLS]
    if args.core20:
        core20=pd.read_csv(args.core20).symbol.tolist()
    else:
        core20=["EBL","CHCL","SCB","PCBL","ADBL","NABIL","CZBIL","NTC","SBI","AHPC",
          "SANIMA","ALICL","MNBBL","NLIC","SBL","LICN","NLICL","BPCL","SICL","KBL"]
    if not set(core20).issubset(set(non_index)):
        raise ValueError(f"Core-20 symbols absent from source: {sorted(set(core20)-set(non_index))}")
    coverage=close[non_index].notna().sum().sort_values(ascending=False,kind="stable")
    ordered=core20+[s for s in coverage.index if s not in set(core20)]
    indexes=sorted(set(INDEX_SYMBOLS).intersection(all_symbols))
    ordered_all=ordered+indexes
    returns=np.log(close[ordered_all]/close[ordered_all].shift(1))
    returns.to_csv(tables/"price_log_return_panel_2024_2026_all_479.csv",index_label="session_date")
    close[ordered_all].to_csv(tables/"price_close_panel_2024_2026_all_479.csv",index_label="session_date")
    coverage.reset_index().rename(columns={"index":"symbol",0:"positive_close_observations"}).to_csv(
      tables/"symbol_coverage.csv",index=False)
    summary=[]
    for size in (20,50,100,250,462,479):
        syms=ordered_all[:size] if size<=462 else ordered_all
        if size==479: syms=ordered_all
        f=returns[syms]
        is_index=[s in indexes for s in syms]
        pd.DataFrame({"symbol":syms,"is_index":is_index,
          "observed_returns":f.notna().sum().values}).to_csv(tables/f"universe_{size}.csv",index=False)
        summary.append({"universe_size":size,"non_index_symbols":sum(not x for x in is_index),
          "index_series":sum(is_index),"mean_observed_returns":float(f.notna().sum().mean()),
          "median_observed_returns":float(f.notna().sum().median()),
          "min_observed_returns":int(f.notna().sum().min()),
          "max_observed_returns":int(f.notna().sum().max()),
          "missing_rate":float(f.isna().to_numpy().mean())})
    result={"source_file":args.sql.name,"source_sha256":source_hash,
      "parsed_rows":row_count,"source_audit":audit,"recent_sessions":len(returns),
      "recent_start":str(returns.index.min().date()),"recent_end":str(returns.index.max().date()),
      "return_definition":"log(close_t/close_(t-1)) over observed source dates; no forward fill; nonpositive closes set missing",
      "core20_symbols":core20,"index_symbols":indexes,"universe_summary":summary,
      "limitations":["The livedata_adjusted table label does not verify corporate-action factor vintages.",
        "Universe is coverage-ranked using the full 2024+ period and is not a point-in-time investable universe.",
        "Source index-series classification is based on the explicit 17-name exclusion list; no official security master was provided.",
        "Late-listed or sparse instruments remain missing rather than forward-filled."],
      "elapsed_s":time.perf_counter()-t0}
    (reports/"source_parse_manifest.json").write_text(json.dumps({
      "source_file":args.sql.name,"source_sha256":source_hash,"parsed_rows":row_count,
      "columns":COLUMNS,"elapsed_s":result["elapsed_s"]},indent=2))
    (reports/"data_universe_audit.json").write_text(json.dumps(result,indent=2,default=str))
    con.close()
    print(json.dumps(result,indent=2,default=str))
if __name__=="__main__": main()