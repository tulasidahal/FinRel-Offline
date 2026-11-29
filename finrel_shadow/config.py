from datetime import date, datetime, timezone, timedelta
from django.conf import settings
from django.apps import apps
from django.core.exceptions import ImproperlyConfigured

DEFAULTS = dict(mysql_alias='default',raw_model='livedata.DaywiseLiveData',adjusted_model='livedata.DaywiseAdjusted',fundamental_model=None,raw_date_mode='iso',adjusted_date_mode='epoch',output_dir='finrel_shadow_outputs',max_calendar_days=730,max_symbols=600,max_price_rows=500000,max_fundamental_rows=100000,window=60,max_lag=3,min_obs=20,threshold=.5,lookback_days=400,sector_map={},fundamental_fields={},fundamental_release_dates={},clickhouse={},floorsheet_table='floorsheet_db.floorsheet_data',floorsheet_date_field='trade_date',floorsheet_symbol_field='symbol',floorsheet_quantity_field='quantity',floorsheet_rate_field='rate',floorsheet_amount_field='amount',mysql_max_execution_ms=60000,calendar_file=None)

def config():
    cfg={**DEFAULTS,**getattr(settings,'FINREL_SHADOW',{})}
    return cfg

def model(label):
    return apps.get_model(label)

def encode(d,mode):
    if mode=='iso': return d.isoformat()
    if mode=='epoch': return int(datetime.combine(d,datetime.min.time(),timezone.utc).timestamp())
    if mode=='date': return d
    raise ImproperlyConfigured('Unsupported date mode')

def decode(v,mode):
    if mode=='epoch': return datetime.fromtimestamp(int(v),timezone.utc).date()
    if isinstance(v,datetime): return v.date()
    if isinstance(v,date): return v
    return date.fromisoformat(str(v))
