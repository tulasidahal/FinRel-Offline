#!/usr/bin/env python3
"""Regenerate FinRel's two benchmark panels from published CSVs and assert cited ledger facts.
Inputs: saved controlled replay and scaling result exports; DOES NOT rerun raw-market experiments.
"""
from pathlib import Path
import argparse, csv, json, math
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

BASE=Path(__file__).resolve().parent
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--output-dir', type=Path, default=BASE/'generated')
OUT=parser.parse_args().output_dir.resolve()
if OUT==BASE: parser.error('Use a separate output directory to preserve recorded evidence')
OUT.mkdir(parents=True, exist_ok=True)
claims=pd.read_csv(BASE/'CLAIMS_LEDGER.csv')
assert list(claims.columns)==['index','task','claim','exact_definition','value','unit','script_or_query','evidence_file','status']
assert len(claims)==455 and claims['index'].tolist()==list(range(455))
lookup={str(r['claim']):str(r['value']) for _,r in claims.iterrows()}
replay=pd.read_csv(BASE/'replay_30pos_20rep.trials.csv')
scaling=pd.read_csv(BASE/'scaling_15_configurations.csv')
assert replay.shape==(600,15)
assert scaling.shape==(15,26)
assert replay.correction_index.nunique()==30
assert replay.groupby('correction_index').size().eq(20).all()
assert set(scaling['N'])=={20,50,100,250,479}
assert set(scaling['W'])=={60,120,250}
assert all(scaling.numba_correct) and all(scaling.duckdb_sql_correct)
assert '7144'==lookup['intermediate sufficient-statistic comparisons']
assert '264'==lookup['sampled exhaustive-reference comparisons']
assert '17'==str(scaling.loc[scaling.N.eq(479),'index_series'].iloc[0])
assert '462'==str(scaling.loc[scaling.N.eq(479),'non_index_series'].iloc[0])
assert '17/20 = 0.8500'==lookup['SYNTHETIC planted lag-2 power coefficient 0.9']
assert '93/100 = 0.9300'==lookup['synthetic planted-edge power']
assert '4/100 = 0.0400'==lookup['synthetic global-null FWER']
assert '0/30 = 0.0000'==lookup['SYNTHETIC global-null FWER']

meds=replay[['full_recompute_s','checkpoint_suffix_s','bounded_window_s']].median()*1000
assert np.allclose(meds.values,[195.72804050039844,103.08690100009694,18.4947304996967],atol=0.02)
assert np.isclose(meds.iloc[0]/meds.iloc[2],10.582908494049601,atol=1e-7)
assert np.isclose(meds.iloc[1]/meds.iloc[2],5.573852563128048,atol=1e-7)
case=scaling.loc[(scaling.N==479)&(scaling.W==120)].iloc[0]
assert np.isclose(case.numba_update_p50_ms,3.072048999456456)
assert np.isclose(case.numpy_snapshot_p50_s*1000,53.1758540000737)
assert np.isclose(case.duckdb_sql_snapshot_p50_s,16.565029572499952)
assert case.duckdb_sql_repetitions==10
for w in [60,120,250]:
    assert scaling.loc[(scaling.N==479)&(scaling.W==w),'duckdb_sql_repetitions'].iloc[0]==10

p=replay.groupby('correction_index',sort=True).agg(full=('full_recompute_s','median'),suffix=('checkpoint_suffix_s','median'),bounded=('bounded_window_s','median')).reset_index()
x=np.arange(1,len(p)+1)
fig,ax=plt.subplots(figsize=(7.0,3.5),layout='constrained')
for label,col in [('Full recomputation','full'),('Checkpoint suffix','suffix'),('Bounded window','bounded')]:
    ax.plot(x,p[col]*1000,marker='o',markersize=2.7,linewidth=1.35,label=label)
ax.set(yscale='log',xlabel='Correction position (ordered early to late)',ylabel='Median latency per trial (ms)',title='Correction replay: 20 repetitions per position')
ax.set_xlim(1,30);ax.set_xticks([1,5,10,15,20,25,30]);ax.grid(alpha=0.25,which='both')
ax.legend(loc='lower left',fontsize=8)
fig.savefig(OUT/'fig_replay_by_position.png',dpi=210,bbox_inches='tight')
plt.close(fig)

s=scaling.loc[scaling.W==120].sort_values('N')
fig,ax=plt.subplots(figsize=(7.0,3.5),layout='constrained')
ax.plot(s.N,s.numba_update_p50_ms,marker='o',linewidth=1.5,label='Numba incremental update')
ax.plot(s.N,s.numpy_snapshot_p50_s*1000,marker='s',linewidth=1.5,label='NumPy exhaustive snapshot')
ax.plot(s.N,s.duckdb_sql_snapshot_p50_s*1000,marker='^',linewidth=1.5,label='DuckDB SQL exhaustive snapshot')
ax.set(yscale='log',xlabel='Universe size N (series)',ylabel='Measured refresh cost (ms)',title='One-date refresh alternatives, W=120, L=5')
ax.set_xticks([20,50,100,250,479]);ax.grid(alpha=0.25,which='both');ax.legend(loc='upper left',fontsize=7.5)
fig.savefig(OUT/'fig_scaling_w120.png',dpi=210,bbox_inches='tight')
plt.close(fig)

result={'ledger_records':455,'correction_positions':30,'trials_per_position':20,'replay_medians_ms':{k:float(v) for k,v in meds.items()},'replay_full_to_bounded_ratio':float(meds.iloc[0]/meds.iloc[2]),'replay_suffix_to_bounded_ratio':float(meds.iloc[1]/meds.iloc[2]),'scaling_N479_W120_p50_ms':{'numba':float(case.numba_update_p50_ms),'numpy':float(case.numpy_snapshot_p50_s*1000),'duckdb_sql':float(case.duckdb_sql_snapshot_p50_s*1000)},'scaling_N479_W120_refresh_ratios':{'numpy_over_numba':float(case.numpy_snapshot_p50_s*1000/case.numba_update_p50_ms),'sql_over_numba':float(case.duckdb_sql_snapshot_p50_s*1000/case.numba_update_p50_ms)},'correct_scaling_configs':15,'correlation_exhaustive_comparisons':264,'intermediate_six_sum_comparisons':7144,'full_universe':{'non_index_securities':462,'index_sector_series':17},'warning':'No new underlying experiments were run. Results checked against saved ledger and CSVs.'}
(OUT/'VERIFICATION_RESULT.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(result,indent=2))
