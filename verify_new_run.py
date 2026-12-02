#!/usr/bin/env python3
"""Compare a fresh paper-mode run against the December 2 backend capture summary, not the submitted historical experiment."""
import argparse,json,math,csv
from pathlib import Path
ROOT=Path(__file__).resolve().parent
E=ROOT/'verification/backend_paper_20261202'
def load(p): return json.loads(p.read_text(encoding='utf-8'))
def null_values(path):
    with path.open(encoding='utf-8', newline='') as f:
        return [float(r['max_abs_correlation']) for r in csv.DictReader(f)]

def boundary_check(name, ref, got, run):
    # Fixed score-space tolerance, not a blanket p-value tolerance.
    tol = 1e-12
    x, y = ref['observed_max'], got['observed_max']
    a = null_values(E/(name+'_null_maxima.csv'))
    b = null_values(run/(name+'_null_maxima.csv'))
    n = ref['permutations']
    if len(a)!=n or len(b)!=n or not all(math.isfinite(v) for v in a+b+[x,y]): return False
    if abs(x-y)>tol or any(abs(u-v)>tol for u,v in zip(a,b)): return False
    # Only comparisons within the numerical tie band may change classification.
    near = sum(abs(u-x)<=2*tol or abs(v-y)<=2*tol for u,v in zip(a,b))
    if any((u>=x)!=(v>=y) and abs(u-x)>2*tol and abs(v-y)>2*tol for u,v in zip(a,b)): return False
    for values, threshold, summary in [(a,x,ref),(b,y,got)]:
        p=summary['minimum_maxT_fwer_p']; count=round(p*(n+1)-1)
        low=sum(v>threshold+tol for v in values); high=sum(v>=threshold-tol for v in values)
        if not 0<=p<=1 or abs(p-(count+1)/(n+1))>1e-12 or not low<=count<=high: return False
    delta=abs(ref['minimum_maxT_fwer_p']-got['minimum_maxT_fwer_p'])*(n+1)
    if delta>near+1e-8: return False
    print(f'BOUNDARY CHECK {name}: backend p={ref["minimum_maxT_fwer_p"]}, new p={got["minimum_maxT_fwer_p"]}, near-tie permutations={near}, exceedance difference={delta:.0f}')
    return True

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--run',type=Path,required=True); p.add_argument('--replay',type=Path); p.add_argument('--scaling',type=Path); a=p.parse_args()
    old=load(E/'paper_run_summary.json'); new=load(a.run/'paper_run_summary.json'); errors=[]
    def check(ok,name):
        print(('MATCH ' if ok else 'DIFFER ')+name)
        if not ok: errors.append(name)
    for k in ['source_capture_sha256','source_drift','symbols','window','lag','min_obs','seed','scaling_input','replay_panel_dates']:
        check(new.get(k)==old[k],k)
    check(load(a.run/'source_audit.json')['actual']==load(E/'source_audit.json')['actual'],'source audit')
    for name,ref in old['maxT'].items():
        got=new.get('maxT',{}).get(name,{})
        for key in ['family_size','permutations','maxT_fwer_significant_0_05','minimum_maxT_fwer_p','observed_max','maximum_null_statistic_q95']:
            v=got.get(key); ok=isinstance(v,(int,float)) and math.isclose(v,ref[key],rel_tol=0,abs_tol=1e-10)
            if not ok and key=='minimum_maxT_fwer_p':
                ok=boundary_check(name,ref,got,a.run)
                if ok:
                    print('NUMERICAL BOUNDARY EQUIVALENCE '+name+'/'+key)
                    continue
            check(ok,name+'/'+key)
    nt=new.get('temporal',{}); ot=old['temporal']; check(nt.get('counts')==ot['counts'],'temporal counts'); check(nt.get('schedule')==ot['schedule'],'reconstructed schedule')
    for name,ref in ot['queries'].items():
        q=nt.get('queries',{}).get(name,{}); check(q.get('rows')==ref['rows'] and q.get('python_oracle_match') is True,'query '+name)
    if a.replay:
        got=load(a.replay/'summary.json'); ref=load(E/'replay_summary.json')
        for k in ['positions','repetitions','trials_per_method','intermediate_comparisons','exhaustive_comparisons','median_sessions','all_passed']: check(got.get(k)==ref[k],'replay/'+k)
    if a.scaling:
        for n in [20,50,100,250,479]:
            for w in [60,120,250]:
                name=f'N{n}_W{w}'; f=a.scaling/(name+'.json'); f=f if f.is_file() else a.scaling/name
                if not f.is_file(): check(False,'missing '+name); continue
                got=load(f); ref=load(E/'scaling'/(name+'.json')); check(got['configuration']==ref['configuration'] and got['compiled_implementation']['correctness_vs_numpy']['all_passed'] and got['duckdb_sql']['correctness_vs_numpy']['all_passed'] and got['duckdb_sql']['correctness_vs_numpy']['rows_got']==ref['duckdb_sql']['correctness_vs_numpy']['rows_got'],'scaling/'+name)
    print('Timing, individual candidate identity and historical paper parity are not tested by this summary comparator.')
    if errors: raise SystemExit('FAIL: '+str(len(errors))+' differences')
    print('PASS: selected backend summary results match or satisfy documented numerical boundary checks.')
if __name__=='__main__': main()
