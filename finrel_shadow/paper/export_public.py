"""Export only aggregate real-execution evidence. Captured source/panel/edge data remain private."""
import argparse, hashlib, json, shutil
from pathlib import Path

ALLOWED=('source_audit.json','paper_run_summary.json','publication_schedule.csv','new_query_timings.csv','adjusted_raw_null_maxima.csv','adjusted_market_residualized_null_maxima.csv','daywise_raw_null_maxima.csv')

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--run',type=Path,required=True); p.add_argument('--output',type=Path,required=True); p.add_argument('--replay-results',type=Path); p.add_argument('--scaling-results',type=Path); a=p.parse_args()
    if not (a.run/'paper_run_summary.json').is_file(): p.error('A completed paper run summary is required')
    a.output.mkdir(parents=True,exist_ok=False)
    for name in ALLOWED:
        f=a.run/name
        if f.is_file(): shutil.copyfile(f,a.output/name)
    if a.replay_results:
        shutil.copyfile(a.replay_results/'summary.json',a.output/'replay_summary.json')
    if a.scaling_results:
        out=a.output/'scaling'; out.mkdir()
        for f in sorted(a.scaling_results.glob('N*_W*')):
            if f.is_file() and (f.suffix in ('', '.json')): shutil.copyfile(f,out/(f.stem+'.json'))
    manifest={'scope':'new execution evidence, not original paper results; no price or candidate-level rows','files':{f.relative_to(a.output).as_posix():hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(a.output.rglob('*')) if f.is_file()}}
    (a.output/'EXPORT_MANIFEST.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(f'Exported {len(manifest["files"])} aggregate files to {a.output}; review before publication.')
if __name__=='__main__': main()
