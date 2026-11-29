from datetime import date,timedelta
from time import perf_counter
import csv, hashlib, platform
import numpy as np
from django.core.management.base import BaseCommand,CommandError
from finrel_shadow.config import config
from finrel_shadow.sources import prices,trade_context,fundamentals,preflight
from finrel_shadow.engine import Engine,returns_from_rows
from finrel_shadow.store import publish,resume,digest,dumps,select,load

class Command(BaseCommand):
    help='Read-only FinRel candidate mining; local artifacts only.'
    requires_system_checks=[]
    requires_migrations_checks=False
    def add_arguments(self,p):
        p.add_argument('--check',action='store_true'); p.add_argument('--date'); p.add_argument('--from-date'); p.add_argument('--symbols',nargs='+'); p.add_argument('--window',type=int); p.add_argument('--max-lag',type=int); p.add_argument('--min-obs',type=int); p.add_argument('--threshold',type=float); p.add_argument('--lookback-days',type=int); p.add_argument('--with-trades',action='store_true'); p.add_argument('--with-fundamentals',action='store_true'); p.add_argument('--no-resume',action='store_true'); p.add_argument('--verify',action='store_true')
    def handle(self,*args,**o):
        try: self.run(o)
        except Exception as e: raise CommandError(f'{type(e).__name__}: {e}') from e
    def run(self,o):
        cfg=config()
        if o['check']:
            self.stdout.write(dumps(preflight(cfg))); return
        if not o['date']: raise ValueError('--date required')
        end=date.fromisoformat(o['date']); first=date.fromisoformat(o['from_date'] or o['date'])
        if first>end or end>date.today(): raise ValueError('Invalid date interval')
        w=cfg['window'] if o['window'] is None else o['window']; lag=cfg['max_lag'] if o['max_lag'] is None else o['max_lag']; min_obs=cfg['min_obs'] if o['min_obs'] is None else o['min_obs']; threshold=cfg['threshold'] if o['threshold'] is None else o['threshold']; lookback=cfg['lookback_days'] if o['lookback_days'] is None else o['lookback_days']
        if not 3<=min_obs<=w<=250 or not 1<=lag<=10 or not 0<threshold<=1 or not 1<=lookback<=cfg['max_calendar_days']: raise ValueError('Invalid bounds')
        start=first-timedelta(days=lookback)
        if (end-start).days>cfg['max_calendar_days']: raise ValueError('Date range exceeds cap')
        requested=sorted(set(s.upper() for s in o['symbols'])) if o['symbols'] else None
        t0=perf_counter(); raw=prices(cfg,'raw',start,end); adj=prices(cfg,'adjusted',start,end,requested)
        observed=sorted({r[0] for r in raw}); dates=observed; calendar='observed_raw_market_sessions_not_authoritative'
        if cfg['calendar_file']:
            with open(cfg['calendar_file'],newline='') as f: dates=sorted({date.fromisoformat(r['session_date']) for r in csv.DictReader(f) if start<=date.fromisoformat(r['session_date'])<=end})
            if not set(observed)<=set(dates): raise ValueError('Raw data has sessions outside configured calendar')
            calendar='operator_supplied_calendar'
        if not dates or not adj: self.stdout.write(dumps({'status':'no_data','date':str(end),'raw_rows':len(raw),'adjusted_rows':len(adj)})); return
        extra={r[0] for r in adj}-set(dates)
        if extra: raise ValueError('Adjusted-only session dates; reconcile calendar: '+str(sorted(extra)[:5]))
        # For each replay session, use only symbols observed by then. Stable explicit list recommended for checkpoint reuse.
        adj_by={}; raw_by={}
        for row in adj: adj_by.setdefault(row[0],[]).append(row)
        for row in raw: raw_by.setdefault(row[0],[]).append(row)
        seen=set(); data_seconds=perf_counter()-t0; previous_engine=None; previous_sig=None; previous_idx=None; prior_candidates=None
        for i,day in enumerate(dates):
            seen.update(r[1] for r in adj_by.get(day,[]))
            if day<first: continue
            if day>end: break
            if not raw_by.get(day) or not adj_by.get(day):
                self.stdout.write(dumps({'date':str(day),'status':'missing_source_session'})); previous_engine=None; continue
            symbols=requested or sorted(seen)
            if len(symbols)<2 or len(symbols)>cfg['max_symbols']: raise ValueError('Universe outside configured symbol limits; use --symbols')
            sig=digest([symbols,w,lag,min_obs,calendar,'finrel-kernel-v1'])
            # Only the required tail plus prior close; no forward-fill, no future rows.
            ds=dates[max(0,i-w-lag-1):i+1]; ss=set(symbols)
            ar=[(r[0],r[1],r[2]) for d in ds for r in adj_by.get(d,[]) if r[1] in ss]
            matrix,missing=returns_from_rows(ar,ds,symbols)
            eng=Engine(symbols,w,lag,min_obs); tick=perf_counter(); mode='vectorized_rebuild'
            if not o['no_resume'] and previous_engine is not None and previous_sig==sig and previous_idx==i-1:
                old=previous_engine.history; k=len(old)
                if len(matrix)>=k+1 and np.array_equal(old,matrix[-k-1:-1],equal_nan=True): eng=previous_engine.append(matrix[-1]); mode='incremental_in_process'
            if mode=='vectorized_rebuild' and not o['no_resume'] and i>0 and resume(cfg,dates[i-1],eng,matrix,ds,sig): mode='incremental_checkpoint'
            if mode=='vectorized_rebuild': eng.rebuild(matrix)
            kernel_seconds=perf_counter()-tick
            if o['verify']:
                ref=Engine(symbols,w,lag,min_obs).rebuild(matrix); a,b=eng.scores(); c,d=ref.scores(); np.testing.assert_array_equal(a,c); np.testing.assert_allclose(b,d,atol=1e-9,rtol=0,equal_nan=True)
            candidates=eng.candidates(threshold)
            for x in candidates:
                x['source_sector']=cfg['sector_map'].get(x['source']); x['target_sector']=cfg['sector_map'].get(x['target'])
            ctx={'trades_status':'not_requested','fundamentals_status':'not_requested','trades':{},'fundamentals':[]}
            ct=perf_counter()
            if o['with_trades']:
                ctx['trades']=trade_context(cfg,day,symbols); ctx['trades_status']='current_aggregate' if ctx['trades'] else 'no_data'
            if o['with_fundamentals']: ctx['fundamentals'],ctx['fundamentals_status']=fundamentals(cfg,day,symbols)
            context_seconds=perf_counter()-ct
            # Source snapshots are revised-now, never backdated PIT evidence.
            prev=select(cfg,dates[i-1]) if i else None
            old=[]
            if prev and load(prev/'manifest.json').get('kernel_signature')==sig and load(prev/'manifest.json').get('threshold')==threshold: old=load(prev/'candidates.json')
            def keys(a): return {(x['source'],x['target'],x['lag']) for x in a}
            transitions={'comparable_previous':bool(prev and load(prev/'manifest.json').get('kernel_signature')==sig and load(prev/'manifest.json').get('threshold')==threshold),'emerged':[],'vanished':[]}
            if transitions['comparable_previous']: transitions.update(emerged=sorted(keys(candidates)-keys(old)),vanished=sorted(keys(old)-keys(candidates)))
            ctx['transitions']=transitions
            n,r=eng.scores(); diagonal=np.eye(len(symbols),dtype=bool)[None,:,:]; finite=int((np.isfinite(r)&~diagonal).sum())
            manifest={'status':'observed_candidate_snapshot','data_semantics':'revised_now_not_point_in_time','kernel_signature':sig,'source_price_digest':digest(ar),'context_digest':digest(ctx),'calendar':calendar,'window':w,'max_lag':lag,'min_obs':min_obs,'threshold':threshold,'window_start':str(dates[max(0,i-w+1)]),'window_end':str(day),'symbols':len(symbols),'raw_rows_session':len(raw_by[day]),'adjusted_rows_session':len(adj_by[day]),'missing_close_cells_in_input':missing,'candidate_count':len(candidates),'finite_directed_lag_scores':finite,'tested_directed_lag_slots':len(symbols)*(len(symbols)-1)*lag,'mode':mode,'kernel_seconds':kernel_seconds,'source_read_seconds_batch':data_seconds,'context_seconds':context_seconds,'verification':'vectorized_rebuild_agreement' if o['verify'] else 'not_requested','python':platform.python_version(),'numpy':np.__version__,'machine':platform.machine(),'statistical_validation':'not_performed','source_models':[cfg['raw_model'],cfg['adjusted_model']]}
            p=publish(cfg,day,manifest,candidates,ctx,eng,ds[-len(eng.history):]); self.stdout.write(dumps({**manifest,'path':str(p)}))
            previous_engine,previous_sig,previous_idx=eng,sig,i
        if end not in dates: self.stdout.write(dumps({'status':'no_observed_session','date':str(end)}))
