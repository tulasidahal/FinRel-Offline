#!/usr/bin/env python3
"""Run bundled real-data FinRel paper-mode workloads without a live database."""
import argparse, os, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--mode', choices=['verify','paper','full'], default='paper')
    p.add_argument('--output', type=Path, default=ROOT/'runs'/'paper_run')
    p.add_argument('--threads', type=int, default=4)
    a = p.parse_args()
    if a.threads < 1: p.error('--threads must be positive')
    capture = ROOT/'data'/'finrel_paper_capture'
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
    env.setdefault('OPENBLAS_NUM_THREADS','1'); env.setdefault('OMP_NUM_THREADS','1')
    def run(*args):
        print('RUN:', *map(str,args), flush=True)
        subprocess.run([sys.executable,*map(str,args)], cwd=ROOT, env=env, check=True)
    run('verify_package.py'); run('paper_artifact/verify_submission_claims.py'); run('verify_backend_evidence.py','--capture',capture)
    if a.mode == 'verify': return
    out = a.output.resolve()
    if out.exists(): p.error(f'Output already exists: {out}; choose a new --output')
    run('-m','finrel_shadow.paper.run','--inputs',capture,'--output',out/'paper','--reconstruct-eight-snapshots','--allow-source-drift')
    run('verify_new_run.py','--run',out/'paper')
    if a.mode == 'full':
        run('-m','finrel_shadow.paper.replay','--panel',out/'paper/replay_panel.csv','--recorded-schedule',ROOT/'paper_artifact/replay_30pos_20rep.trials.csv','--output',out/'replay')
        for n in (20,50,100,250,479):
            for w in (60,120,250):
                run('-m','finrel_shadow.paper.scaling','--panel',out/'paper/scaling_panel.csv','--universe-dir',out/'paper/universes','--out',out/'scaling'/f'N{n}_W{w}.json','--size',n,'--window',w,'--max-lag',5,'--numpy-reps',5,'--sql-reps',10,'--threads',a.threads,'--skip-python')
        run('verify_new_run.py','--run',out/'paper','--replay',out/'replay','--scaling',out/'scaling')
if __name__ == '__main__': main()
