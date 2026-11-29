from datetime import date,datetime
from django.core.management.base import BaseCommand,CommandError
from finrel_shadow.config import config
from finrel_shadow.store import select,load,dumps,root

class Command(BaseCommand):
    help='Read immutable FinRel local snapshots; no database access.'
    requires_system_checks=[]
    requires_migrations_checks=False
    def add_arguments(self,p):
        p.add_argument('--date',required=True); p.add_argument('--known-at'); p.add_argument('--source'); p.add_argument('--target'); p.add_argument('--cross-sector',action='store_true'); p.add_argument('--top',type=int,default=20); p.add_argument('--from-date'); p.add_argument('--transitions',action='store_true')
    def handle(self,*a,**o):
        try:
            cfg=config(); day=date.fromisoformat(o['date']); start=date.fromisoformat(o['from_date'] or o['date']); known=datetime.fromisoformat(o['known_at']) if o['known_at'] else None
            if known and known.tzinfo is None: raise ValueError('--known-at requires timezone')
            if not 1<=o['top']<=10000 or start>day: raise ValueError('Invalid query range/top')
            days=sorted(p.name for p in root(cfg).glob('????-??-??') if str(start)<=p.name<=str(day))
            result=[]
            for d in days:
                p=select(cfg,d,known)
                if not p: continue
                c=load(p/'candidates.json')
                if o['source']: c=[x for x in c if x['source']==o['source'].upper()]
                if o['target']: c=[x for x in c if x['target']==o['target'].upper()]
                if o['cross_sector']: c=[x for x in c if x.get('source_sector') and x.get('target_sector') and x['source_sector']!=x['target_sector']]
                item={'manifest':load(p/'manifest.json'),'candidates':c[:o['top']]}
                if o['transitions']: item['transitions']=load(p/'context.json')['transitions']
                result.append(item)
            self.stdout.write(dumps(result))
        except Exception as e: raise CommandError(str(e)) from e
