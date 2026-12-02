#!/usr/bin/env python3
"""Check the saved backend evidence, optionally verify the private real input capture.
This does not execute any market experiment or authenticate the original paper vintage.
"""
import argparse, csv, gzip, hashlib, json, statistics
from collections import Counter
from pathlib import Path
ROOT=Path(__file__).resolve().parent
E=ROOT/'verification/backend_paper_20261202'
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''): h.update(block)
    return h.hexdigest()
def require(ok,msg):
    if not ok: raise SystemExit('FAIL: '+msg)
def read(p): return json.loads(p.read_text(encoding='utf-8'))
def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--capture',type=Path); a=p.parse_args()
    for line in (E/'SHA256SUMS').read_text().splitlines():
        digest,name=line.split('  ',1); require(sha(E/name)==digest,'evidence hash '+name)
    s=read(E/'paper_run_summary.json'); m=read(E/'capture_manifest.json'); r=read(E/'replay_summary.json')
    require(s['source_capture_sha256']==sha(E/'capture_manifest.json'),'capture manifest linkage')
    require(s['source_drift'] and s['temporal']['counts_match'],'source drift and temporal count flags')
    require(s['temporal']['counts']['rows']==32300 and s['temporal']['counts']['adjusted']==30400 and s['temporal']['counts']['daywise']==1900,'temporal population')
    require(len(s['maxT'])==3 and all(v['permutations']==19999 and v['family_size']==1900 and v['maxT_fwer_significant_0_05']==0 for v in s['maxT'].values()),'maxT families')
    require(len(s['temporal']['queries'])==5 and all(v['count_match'] and v['python_oracle_match'] for v in s['temporal']['queries'].values()),'temporal queries')
    with (E/'replay_trials_aggregate_timing.csv').open(newline='') as f: tr=list(csv.DictReader(f))
    require(len(tr)==600 and len(Counter(v['correction_index'] for v in tr))==30 and set(Counter(v['correction_index'] for v in tr).values())=={20},'trial schedule dimensions')
    require(r['all_passed'] and r['intermediate_comparisons']==7144 and r['exhaustive_comparisons']==264,'replay correctness reports')
    for k in ['full_s','suffix_s','bounded_s']:
        require(abs(statistics.median(float(v[k]) for v in tr)*1000-r['median_ms'][k])<1e-9,'replay median '+k)
    for n in [20,50,100,250,479]:
        for w in [60,120,250]:
            j=read(E/'scaling'/f'N{n}_W{w}.json'); c=j['configuration']; q=j['duckdb_sql']; v=j['compiled_implementation']
            require((c['universe_size'],c['window'],c['sessions'],c['max_lag'])==(n,w,661,5),'scaling configuration')
            require(q['correctness_vs_numpy']['all_passed'] and v['correctness_vs_numpy']['all_passed'] and q['correctness_vs_numpy']['rows_got']==n*(n-1)*5,'scaling correctness flags')
    print('PASS: recorded backend evidence hashes; 32,300 candidates; 3 maxT families; 5 query checks; 600 replay trials; 15 scaling reports.')
    if a.capture:
        require(sha(a.capture/'manifest.json')==s['source_capture_sha256'],'private manifest identity')
        for v in m['files'].values():
            f=a.capture/v['name']; require(sha(f)==v['sha256'],'private file hash '+f.name)
            with gzip.open(f,'rt',encoding='utf-8',newline='') as stream: count=sum(1 for _ in csv.reader(stream))-1
            require(count==v['rows'],'private row count '+f.name)
        print('PASS: private real source hashes and row counts.')
    print('Recorded-evidence verification only; source drift and original schedule uncertainty remain.')
if __name__=='__main__': main()
