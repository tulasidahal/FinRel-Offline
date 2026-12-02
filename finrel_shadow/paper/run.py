"""Real OHLCV paper-mode reconstruction; never pads candidates or fabricates timings."""
from __future__ import annotations
import argparse, csv, hashlib, json, os, platform, time
from pathlib import Path
from datetime import datetime, timezone
import numpy as np
import pandas as pd
import duckdb
from .maxT import maxT_phase_test

CORE20=['EBL','CHCL','SCB','PCBL','ADBL','NABIL','CZBIL','NTC','SBI','AHPC','SANIMA','ALICL','MNBBL','NLIC','SBL','LICN','NLICL','BPCL','SICL','KBL']
INDEX=set('NEPSE FINANCE BANKING HYDROPOWER SENSITIVE FLOAT SENFLOAT OTHERS DEVBANK HOTELS INVESTMENT LIFEINSU MANUFACTURE MICROFINANCE MUTUAL NONLIFEINSU TRADING'.split())
CUTOFF='2026-11-13'; W=120; L=5; MIN=80
PRICE_FIELDS=['open','high','low','close','volume']; KEY=['symbol','session_date']
EXPECTED={'adjusted_rows':540729,'raw_rows':553176,'adjusted_symbols':479,'raw_symbols':479,'adjusted_dates':6642,'raw_dates':6642,'adjusted_duplicate_groups':0,'raw_duplicate_groups':1640,'raw_conflicting_groups':0,'raw_unique_keys':551536,'adjusted_nonpositive_closes':159,'matched_keys':540520,'unmatched_adjusted_keys':209,'mismatch_keys':308005,'equal_keys':232515,'consecutive_valid_ratios':306448,'stable_ratios':287776,'ratio_steps_5pct':1660,'ratio_steps_20pct':388,'mismatch_symbols':370,'recent_adjusted_rows':217118,'recent_adjusted_dates':661}
MAXT_EXPECTED={'adjusted_raw':(.448548179492568,.692385556289376,.994),'adjusted_market_residualized':(.514403266795289,.610775707997657,.143),'daywise_raw':(.491660458364631,.673135379625253,.9254)}

def sha(path):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
    return h.hexdigest()

def save(path,obj):
    path.write_text(json.dumps(obj,indent=2,allow_nan=False,default=str)+'\n',encoding='utf-8')

def read_basis(path):
    f=pd.read_csv(path,dtype={'symbol':str},float_precision='round_trip')
    if not set(KEY+PRICE_FIELDS)<=set(f.columns): raise ValueError(f'Missing required columns in {path.name}')
    f['session_date']=pd.to_datetime(f.session_date,errors='raise').dt.normalize()
    if f[KEY].isna().any().any() or f.session_date.max()>pd.Timestamp(CUTOFF): raise ValueError('Null keys or data beyond paper cutoff')
    for k in PRICE_FIELDS: f[k]=pd.to_numeric(f[k],errors='raise')
    return f

def basis_audit(f,name):
    d=f[f.duplicated(KEY,keep=False)]; g=d.groupby(KEY,dropna=False)
    conflicts=int(g[PRICE_FIELDS].nunique(dropna=False).gt(1).any(axis=1).sum())
    return {name+'_rows':len(f),name+'_symbols':int(f.symbol.nunique()),name+'_dates':int(f.session_date.nunique()),name+'_duplicate_groups':g.ngroups,name+'_conflicting_groups':conflicts,name+'_unique_keys':int(len(f.drop_duplicates(KEY))),name+'_nonpositive_closes':int((f.close<=0).sum()),name+'_first_date':str(f.session_date.min().date()),name+'_last_date':str(f.session_date.max().date())}

def audit(a,r=None):
    s=basis_audit(a,'adjusted'); rec=a[a.session_date>=pd.Timestamp('2024-01-01')]; s.update(recent_adjusted_rows=len(rec),recent_adjusted_dates=int(rec.session_date.nunique()))
    if r is None: return s
    s.update(basis_audit(r,'raw'))
    if s['raw_conflicting_groups'] or s['adjusted_duplicate_groups']: raise ValueError('Conflicting raw or duplicate adjusted keys; cannot silently resolve')
    u=r.drop_duplicates(KEY); ax=a.sort_values(KEY).copy(); ax['seq']=ax.groupby('symbol').cumcount()
    joined=ax[KEY+['close','seq']].merge(u[KEY+['close']],on=KEY,suffixes=('_a','_r'),validate='one_to_one'); delta=(joined.close_a-joined.close_r).abs(); diff=joined[delta>0.01].copy(); diff['ratio']=diff.close_a/diff.close_r
    diff=diff.sort_values(KEY); pr=diff.groupby('symbol').ratio.shift(); ps=diff.groupby('symbol').seq.shift(); good=(diff.seq-ps==1)&np.isfinite(diff.ratio)&np.isfinite(pr)&(diff.ratio>0)&(pr>0)
    change=np.abs(np.log(diff.loc[good,'ratio']/pr[good])); counts=diff.symbol.value_counts()
    s.update(matched_keys=len(joined),unmatched_adjusted_keys=len(a)-len(joined),mismatch_keys=len(diff),equal_keys=int((delta<=.01).sum()),consecutive_valid_ratios=int(good.sum()),stable_ratios=int((change<np.log(1.01)).sum()),ratio_steps_5pct=int((change>=np.log(1.05)).sum()),ratio_steps_20pct=int((change>=np.log(1.20)).sum()),mismatch_symbols=len(counts),top10_share=float(counts.head(10).sum()/len(diff)) if len(diff) else None,top20_share=float(counts.head(20).sum()/len(diff)) if len(diff) else None)
    return s

def close_panel(f):
    c=f.drop_duplicates(KEY).pivot(index='session_date',columns='symbol',values='close').sort_index(); return c.where((c>0)&np.isfinite(c))

def returns(c): return np.log(c/c.shift(1))

def residualize(frame,market):
    out=frame.copy()*np.nan
    for s in frame:
        ok=frame[s].notna() & market.notna() & np.isfinite(frame[s]) & np.isfinite(market)
        if ok.sum()<2: continue
        x=market[ok].to_numpy(); y=frame.loc[ok,s].to_numpy(); X=np.column_stack([np.ones(len(x)),x]); beta=np.linalg.lstsq(X,y,rcond=None)[0]; out.loc[ok,s]=y-X@beta
    return out

def family(frame):
    # Same within-panel lag alignment as the archived maxT code, finite scores only.
    x=frame.to_numpy(float); syms=list(frame.columns); result=[]
    from .maxT import observed_family
    for lag,mat in enumerate(observed_family(x,L,MIN),1):
        for i,j in np.argwhere(np.isfinite(mat)):
            if i!=j: result.append((syms[i],syms[j],lag,int((np.isfinite(x[:-lag,i])&np.isfinite(x[lag:,j])).sum()),float(mat[i,j])))
    return result

def spec_at(ret,syms,end,model):
    panel=ret.loc[:end,syms].tail(W)
    if len(panel)!=W or panel.index[-1]!=pd.Timestamp(end): raise ValueError(f'Incomplete panel at {end}')
    if model=='adjusted_market_residualized':
        # Original panel ledger records 119 finite market returns in the 120-date slice.
        market=ret.loc[panel.index,'NEPSE'].copy(); market.iloc[0]=np.nan
        return residualize(panel,market)
    return panel

DDL='''CREATE TABLE temporal_edge_versions(edge_id VARCHAR, source_symbol VARCHAR, target_symbol VARCHAR, lag_sessions INTEGER, edge_status VARCHAR, valid_from_session DATE, valid_to_session DATE, system_from TIMESTAMPTZ, system_to TIMESTAMPTZ, correlation DOUBLE, p_value DOUBLE, q_value DOUBLE, matched_observations BIGINT, score_version VARCHAR, source_snapshot_hash VARCHAR, evidence_json VARCHAR)'''

def temporal_new(a,r,syms,dates,hashes,out,validation):
    records=[]; published=datetime.now(timezone.utc)
    for vintage,model,ret,ends in [('livedata_adjusted','adjusted_raw',a,dates),('livedata_adjusted','adjusted_market_residualized',a,dates),('livedata_daywiselivedata','daywise_raw',r,[CUTOFF])]:
        for d in ends:
            f=spec_at(ret,syms,d,model)
            for src,tgt,lag,n,corr in family(f):
                # Raw family scores: no threshold, no best-lag collapse, no synthetic or padded rows.
                key=f'{vintage}|{model}|{src}|{tgt}|{lag}|{d}|{hashes[vintage]}'
                pv=validation.get(model,{}).get((src,tgt,lag)) if d==CUTOFF else None
                status='validated' if pv is not None and pv<=.05 else 'candidate'
                records.append([hashlib.sha256(key.encode()).hexdigest(),src,tgt,lag,status,d,None,published,None,corr,pv,None,n,'reconstructed_120_within_panel',hashes[vintage],json.dumps({'source_vintage':vintage,'score_model':model,'origin':'new_real_data_reconstruction','historical_availability':'not_authenticated','validation':'maxT_FWER_adjusted_p_in_p_value' if pv is not None else 'not_tested'},sort_keys=True),model,vintage])
    cols=['edge_id','source_symbol','target_symbol','lag_sessions','edge_status','valid_from_session','valid_to_session','system_from','system_to','correlation','p_value','q_value','matched_observations','score_version','source_snapshot_hash','evidence_json','model','vintage']
    f=pd.DataFrame(records,columns=cols); f=f.sort_values(['vintage','model','source_symbol','target_symbol','lag_sessions','valid_from_session']); f['valid_to_session']=f.groupby(['vintage','model','source_symbol','target_symbol','lag_sessions']).valid_from_session.shift(-1); f=f.drop(columns=['model','vintage'])
    db=out/'temporal_reconstructed.duckdb'; con=duckdb.connect(str(db)); con.execute(DDL); con.register('frame',f); con.execute('INSERT INTO temporal_edge_versions SELECT * FROM frame'); con.close()
    return db

def temporal_audit(db,out,runs,origin):
    con=duckdb.connect(str(db),read_only=True); con.execute('SET threads=2'); con.execute("SET memory_limit='2GB'")
    q='temporal_edge_versions'; frame=con.execute(f'SELECT * FROM {q}').fetchdf()
    if not len(frame): raise ValueError('Empty temporal table')
    v=pd.Timestamp(CUTOFF); known=frame.system_from.max()+pd.Timedelta(seconds=1)
    vintage=frame.evidence_json.map(lambda s:json.loads(s)['source_vintage']); model=frame.evidence_json.map(lambda s:json.loads(s)['score_model'])
    adjusted=vintage.eq('livedata_adjusted'); daywise=vintage.eq('livedata_daywiselivedata')
    vf=pd.to_datetime(frame.valid_from_session); vt=pd.to_datetime(frame.valid_to_session); sf=pd.to_datetime(frame.system_from,utc=True); st=pd.to_datetime(frame.system_to,utc=True)
    valid=(vf<=v)&(vt.isna()|(vt>v)); k=(sf<=known)&(st.isna()|(st>known));
    vi='valid_from_session<=? AND (valid_to_session IS NULL OR valid_to_session>?)'; ki='system_from<=? AND (system_to IS NULL OR system_to>?)'; both=vi+' AND '+ki; aa=[v.date(),v.date()]; kk=[known.to_pydatetime(),known.to_pydatetime()]; filt=" AND json_extract_string(evidence_json,'$.source_vintage')=?"
    cases=[('valid_at_only',vi,aa,valid,5700),('known_at_only',ki,kk,k,32300),('combined_bitemporal',both,aa+kk,valid&k,5700),('adjusted_vintage',both+filt,aa+kk+['livedata_adjusted'],valid&k&adjusted,3800),('daywise_vintage',both+filt,aa+kk+['livedata_daywiselivedata'],valid&k&daywise,1900)]
    report={}; vectors=[]
    for name,where,params,mask,expected in cases:
        sql=f'SELECT * FROM {q} WHERE {where} ORDER BY source_symbol,target_symbol,lag_sessions'
        got=con.execute(sql,params).fetchdf(); ids=sorted(got.edge_id); oracle=sorted(frame.loc[mask,'edge_id']); equal=ids==oracle
        if not equal: raise AssertionError(name+' differs from independent Python filtering')
        for _ in range(10): con.execute(sql,params).fetchdf()
        times=[]
        for j in range(runs):
            t=time.perf_counter_ns(); con.execute(sql,params).fetchdf(); ms=(time.perf_counter_ns()-t)/1e6; times.append(ms); vectors.append([name,j+1,ms])
        report[name]={'rows':len(got),'paper_rows':expected,'count_match':len(got)==expected,'python_oracle_match':equal,'median_ms':float(np.median(times)),'p95_ms':sorted(times)[int(.95*(len(times)-1))],'runs':runs}
    invariants={'rows':len(frame),'adjusted':int(adjusted.sum()),'daywise':int(daywise.sum()),'validated':int(frame.edge_status.eq('validated').sum()),'distinct_system_from':int(sf.nunique()),'open_system_to':int(st.isna().sum()),'unique_edge_ids':int(frame.edge_id.nunique())}
    expect={'rows':32300,'adjusted':30400,'daywise':1900,'validated':0,'distinct_system_from':1,'open_system_to':32300,'unique_edge_ids':32300}
    schedule=frame.assign(vintage=vintage,model=model).groupby(['vintage','model','valid_from_session']).size().reset_index(name='count'); schedule.to_csv(out/'publication_schedule.csv',index=False)
    pd.DataFrame(vectors,columns=['query','rep','ms']).to_csv(out/'new_query_timings.csv',index=False)
    con.close(); return {'origin':origin,'counts':invariants,'expected':expect,'counts_match':invariants==expect,'queries':report,'timings':'new host measurements, not historical latency parity','archive_identity':'not authenticated without original artifact hash'}

def scaling_inputs(a,out,syms):
    c=close_panel(a[a.session_date>=pd.Timestamp('2024-01-01')]); coverage=c[[s for s in sorted(c.columns) if s not in INDEX]].notna().sum().sort_values(ascending=False,kind='stable'); order=syms+[s for s in coverage.index if s not in syms]+sorted(INDEX.intersection(c.columns)); f=returns(c[order]); f.to_csv(out/'scaling_panel.csv',index_label='session_date'); uni=out/'universes'; uni.mkdir()
    for n in [20,50,100,250,479]:
        symbols=order[:n]; pd.DataFrame({'symbol':symbols,'is_index':[s in INDEX for s in symbols]}).to_csv(uni/f'universe_{n}.csv',index=False)
    return {'dates':len(f),'series':len(order),'index_series':sum(s in INDEX for s in order)}

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--inputs',type=Path,required=True); p.add_argument('--output',type=Path,required=True); p.add_argument('--symbols',nargs=20,default=CORE20); p.add_argument('--seed',type=int,default=20261123); p.add_argument('--archive-db',type=Path); p.add_argument('--snapshot-dates',nargs=8); p.add_argument('--reconstruct-eight-snapshots',action='store_true'); p.add_argument('--skip-maxT',action='store_true'); p.add_argument('--query-runs',type=int,default=120); p.add_argument('--adjusted-only',action='store_true',help='partial diagnostic from real adjusted archive; does not verify whole paper'); p.add_argument('--allow-source-drift',action='store_true',help='label changed capture as new experiment; do not claim parity'); a=p.parse_args(argv)
    if len(set(a.symbols))!=20: p.error('20 distinct symbols required')
    if not 1<=a.query_runs<=120: p.error('query-runs must be 1–120')
    if sum(bool(x) for x in [a.archive_db,a.snapshot_dates,a.reconstruct_eight_snapshots])>1: p.error('Choose one temporal mode')
    a.output.mkdir(parents=True,exist_ok=False,mode=0o700); m=json.loads((a.inputs/'manifest.json').read_text());
    if m['cutoff']!=CUTOFF: raise ValueError('Capture cutoff does not match paper')
    fs={}; hashes={}
    for name in (['adjusted'] if a.adjusted_only else ['adjusted','raw']):
        rec=m['files'][name]; path=a.inputs/rec['name']; h=sha(path)
        if h!=rec['sha256']: raise ValueError('Input hash mismatch: '+name)
        fs[name]=read_basis(path); hashes[name]=h
        if len(fs[name])!=rec['rows']: raise ValueError('Input count mismatch: '+name)
    audit_result=audit(fs['adjusted'],fs.get('raw')); comp={k:{'actual':audit_result[k],'paper':v,'match':audit_result[k]==v} for k,v in EXPECTED.items() if k in audit_result}; drift=any(not x['match'] for x in comp.values()); save(a.output/'source_audit.json',{'actual':audit_result,'paper_comparison':comp,'complete':not a.adjusted_only,'all_checked_match':not drift})
    print(json.dumps({'audit':comp},indent=2),flush=True)
    if drift and not a.allow_source_drift: raise SystemExit('Source drift: inspect source_audit.json. Rerun with --allow-source-drift only for a new non-parity experiment.')
    ac=close_panel(fs['adjusted']); rc=close_panel(fs['raw']) if 'raw' in fs else None
    # The submitted latest window uses observed core-security dates, not index-only dates.
    adates=ac[a.symbols].dropna(how='all').index
    ap=returns(ac.loc[adates]); rp=returns(rc.loc[rc[a.symbols].dropna(how='all').index]) if rc is not None else None
    if not set(a.symbols+['NEPSE'])<=set(ap.columns): raise ValueError('Core/market symbols absent')
    panels={'adjusted_raw':spec_at(ap,a.symbols,CUTOFF,'adjusted_raw'),'adjusted_market_residualized':spec_at(ap,a.symbols,CUTOFF,'adjusted_market_residualized')}
    if rp is not None: panels['daywise_raw']=spec_at(rp,a.symbols,CUTOFF,'daywise_raw')
    report={'status':'NEW_REAL_DATA_EXECUTION_NOT_AUTHENTICATED_ORIGINAL_VINTAGE','source_capture_sha256':sha(a.inputs/'manifest.json'),'source_drift':drift,'symbols':a.symbols,'window':120,'lag':5,'min_obs':80,'seed':a.seed,'panel_order_basis':'core-20 from archived scaling preparation; original statistical manifest not supplied','residualization':'OLS intercept + contemporaneous NEPSE within each 120-date window; first market return omitted as in 119-return ledger','python':platform.python_version(),'numpy':np.__version__,'pandas':pd.__version__,'duckdb':duckdb.__version__,'maxT':{}}
    validation={}
    for name,frame in panels.items():
        frame.to_csv(a.output/(name+'_panel.csv'),index_label='session_date'); rows=family(frame); observed=max(abs(x[4]) for x in rows); result={'observed_max':observed,'family_size':len(rows),'start':str(frame.index.min().date()),'end':str(frame.index.max().date()),'paper_observed_max':MAXT_EXPECTED[name][0]}
        if not a.skip_maxT:
            scores,summary,maxima=maxT_phase_test(frame.to_numpy(float),a.symbols,max_lag=L,min_obs=MIN,permutations=19999,seed=a.seed,progress_every=5000); scores.to_csv(a.output/(name+'_scores.csv'),index=False); pd.DataFrame({'max_abs_correlation':maxima}).to_csv(a.output/(name+'_null_maxima.csv'),index=False)
            validation[name]={(row.source,row.target,int(row.lag)):float(row.maxT_fwer_p) for row in scores.itertuples(index=False)}
            result.update(summary); exp=MAXT_EXPECTED[name]; result['matches_table_II']=len(rows)==1900 and abs(observed-exp[0])<=5e-7 and abs(summary['maximum_null_statistic_q95']-exp[1])<=5e-7 and abs(summary['minimum_maxT_fwer_p']-exp[2])<1e-10 and summary['maxT_fwer_significant_0_05']==0; result['paper_null_q95']=exp[1]; result['paper_minimum_p']=exp[2]
        report['maxT'][name]=result; print(name,json.dumps(result),flush=True)
    report['scaling_input']=scaling_inputs(fs['adjusted'],a.output,a.symbols); hc=ac.loc['2018-01-01':CUTOFF]; hc=hc.loc[~(hc[a.symbols].isna().all(axis=1)&(hc.index>=pd.Timestamp('2024-01-01')))]; history=returns(hc[a.symbols]); history.to_csv(a.output/'replay_panel.csv',index_label='session_date'); report['replay_panel_dates']=len(history); report['replay_calendar_basis']='reconstructed calendar: all observed dates 2018 onward except core-empty dates from 2024; compare recorded correction-date indices before use; original full date manifest absent'
    if a.archive_db:
        report['temporal']=temporal_audit(a.archive_db,a.output,a.query_runs,'operator_supplied_original_archive_read_only'); report['temporal']['archive_sha256']=sha(a.archive_db)
    elif a.snapshot_dates or a.reconstruct_eight_snapshots:
        if rp is None: raise ValueError('Raw basis required for temporal reconstruction')
        dates=sorted(a.snapshot_dates or [str(d.date()) for d in ap.index[-8:]])
        if len(set(dates))!=8 or dates[-1]!=CUTOFF: raise ValueError('Eight distinct dates ending at paper cutoff required')
        db=temporal_new(ap,rp,a.symbols,dates,{'livedata_adjusted':hashes['adjusted'],'livedata_daywiselivedata':hashes['raw']},a.output,validation)
        report['temporal']=temporal_audit(db,a.output,a.query_runs,'new_real_data_reconstruction_not_original_snapshot_schedule'); report['temporal']['schedule']=dates; report['temporal']['schedule_basis']='explicit operator dates, original identity not authenticated' if a.snapshot_dates else 'latest eight source-observed dates; NOT recovered original schedule'
        report['temporal']['validation_scope']='latest window maxT only; earlier versions untested; no validated rows fabricated'
    else: report['temporal']={'status':'NOT_RUN','reason':'original candidate archive or explicit reconstruction dates required'}
    save(a.output/'paper_run_summary.json',report); print(json.dumps(report,indent=2),flush=True)
    return report

if __name__=='__main__': main()
