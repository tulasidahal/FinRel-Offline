from datetime import date
from collections import Counter
import numpy as np
from django.core.management.base import BaseCommand,CommandError
from finrel_shadow.config import config
from finrel_shadow.store import root,select,load,dumps
class Command(BaseCommand):
    help='Summarize observed snapshot timings (not production uptime or user latency).'
    requires_system_checks=[]
    requires_migrations_checks=False
    def add_arguments(self,p): p.add_argument('--from-date',required=True); p.add_argument('--to-date',required=True)
    def handle(self,*a,**o):
        try:
            start,end=map(date.fromisoformat,[o['from_date'],o['to_date']]); cfg=config(); rows=[]
            for d in sorted(root(cfg).glob('????-??-??')):
                if start<=date.fromisoformat(d.name)<=end:
                    p=select(cfg,d.name)
                    if p: rows.append(load(p/'manifest.json'))
            groups={}
            for mode in sorted({r['mode'] for r in rows}):
                subset=[r for r in rows if r['mode']==mode]; x=[r['kernel_seconds']*1000 for r in subset]; groups[mode]={'n':len(x),'kernel_p50_ms':float(np.percentile(x,50)),'kernel_p95_ms':float(np.percentile(x,95)),'symbols_range':[min(r['symbols'] for r in subset),max(r['symbols'] for r in subset)]}
            self.stdout.write(dumps({'observed_snapshots':len(rows),'by_mode':groups,'statistical_validation':'not_measured','uptime':'not_measured','publication_latency':'not_measured'}))
        except Exception as e: raise CommandError(str(e)) from e
