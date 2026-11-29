"""Immutable per-session observations; KNOWN AT means local recorded time only."""
import json, os, tempfile, uuid, hashlib
from pathlib import Path
from datetime import datetime, timezone
import numpy as np


def utcnow(): return datetime.now(timezone.utc)
def root(cfg): return Path(cfg['output_dir']).expanduser().resolve()
def dumps(x): return json.dumps(x,default=str,allow_nan=False,sort_keys=True)
def digest(x): return hashlib.sha256(dumps(x).encode()).hexdigest()
def load(path): return json.loads(path.read_text())
def versions(cfg, day):
    p=root(cfg)/str(day)
    return sorted((x for x in p.glob('run-*') if (x/'manifest.json').is_file()),key=lambda x:load(x/'manifest.json')['recorded_at'])
def select(cfg,day,known_at=None):
    v=versions(cfg,day)
    if known_at: v=[x for x in v if datetime.fromisoformat(load(x/'manifest.json')['recorded_at'])<=known_at]
    return v[-1] if v else None

def publish(cfg, day, manifest, candidates, context, engine=None, dates=None):
    parent=root(cfg)/str(day); parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    os.chmod(parent,0o700)
    tmp=Path(tempfile.mkdtemp(prefix='.tmp-',dir=parent))
    try:
        if engine is not None:
            n,r=engine.scores()
            np.savez_compressed(tmp/'state.npz',stats=engine.stats,history=engine.history,dates=np.asarray(dates,dtype='U10'),symbols=np.asarray(engine.symbols,dtype=str),n=n,correlation=r)
        (tmp/'candidates.json').write_text(dumps(candidates)+'\n')
        (tmp/'context.json').write_text(dumps(context)+'\n')
        manifest={**manifest,'recorded_at':utcnow().isoformat(),'session_date':str(day)}
        (tmp/'manifest.json').write_text(dumps(manifest)+'\n')
        dest=parent/('run-'+uuid.uuid4().hex); tmp.rename(dest)
        return dest
    except BaseException:
        import shutil
        shutil.rmtree(tmp,ignore_errors=True); raise


def resume(cfg, previous, engine, history, dates, signature):
    p=select(cfg,previous)
    if p is None or not (p/'state.npz').exists(): return False
    if load(p/'manifest.json').get('kernel_signature')!=signature: return False
    with np.load(p/'state.npz',allow_pickle=False) as f:
        old=f['history']; od=f['dates']; size=len(old)
        # Full rolling buffer (including lag history) must agree, not just last row.
        if size==0 or len(history)<size+1 or not np.array_equal(od,np.asarray(dates[-size-1:-1],dtype='U10')) or not np.array_equal(old,history[-size-1:-1],equal_nan=True): return False
        engine.history=old.copy(); engine.stats=f['stats'].copy()
    engine.append(history[-1]); return True
