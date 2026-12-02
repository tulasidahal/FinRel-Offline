# FinRel — Versioned Financial Data Management for Incremental Discovery of Evolving Cross-Asset Dependencies

FinRel maintains rolling cross-asset dependency candidates and supports bounded correction replay and bitemporal retrieval. This artifact accompanies the submitted ICDE 2027 Industry & Application paper on Lagani Sutra / NEPSE. Candidates are exploratory associations, not validated trading signals.

## Real-data paper experiment

The primary workflow uses **120 observed dates, five positive lags, 80 minimum observations, 20 securities and 19,999 maxT permutations per specification**. A December 2, 2026 backend capture of actual adjusted and unadjusted OHLCV through November 13 independently produced 32,300 candidate versions (30,400 adjusted + 1,900 daywise), with no padding. All five temporal query counts and independent oracle checks passed. All three latest-window statistical families returned zero discoveries. All 600 correction trials per method and all 15 scaling configurations completed successfully.

| Experiment | Submitted paper | New backend execution |
|---|---|---|
| Source rows adjusted/raw | 540,729 / 553,176 | same counts; nine audit metrics differ |
| Candidate versions | 32,300 | 32,300; reconstructed schedule |
| maxT minimum adjusted p (three models) | 0.9940 / 0.1430 / 0.9254 | 0.9940 / 0.1413 / 0.92455 |
| Correction comparisons | 7,144 / 264 | 7,144 / 264; all passed |
| Scaling | 15 configurations | 15/15 Numba and SQL agree with NumPy |

The original historical source identity and snapshot schedule are not authenticated. Matching row counts do not imply identical candidate values. New measurements are not replacements for the submitted results. The original Python-object baseline and 6,786,800-row temporal fixture were not rerun. Original synthetic-validation evidence is archived only; no synthetic market data are used in the new workflow.

## Install and reproduce

The combined distribution includes both real OHLCV files under `data/finrel_paper_capture/`. No database, separate data download or credentials are needed. Install Python 3.12 and the dependencies, then run from this directory:

```sh
python -m pip install -r requirements-paper.txt
python reproduce.py --mode verify
python reproduce.py --mode paper
```

For all supported paper workloads (including 600 correction trials per method and 15 scaling configurations):

```sh
python reproduce.py --mode full --output runs/full_run
```

The runner verifies input hashes, explicitly permits the known source drift, and compares fresh results with the saved backend summaries. Full execution can be resource-intensive; use a separate analysis machine. Use a new output directory for each run. See [PAPER_REAL_DATA.md](PAPER_REAL_DATA.md) for manual commands.

**Redistribution notice:** the capture manifest still states PRIVATE until separately authorized. This combined ZIP is directly executable locally; publish its data to GitHub only after securing redistribution authorization. See [PUBLISH.md](PUBLISH.md).

## Evidence

- [Submitted PDF and original evidence](paper_artifact/README.md): 455-record ledger, Tables I–V, recorded benchmarks and figure scripts.
- [Actual backend execution](verification/backend_paper_20261202/README.md): source audit, statistical results, temporal queries, correction replay and scaling.
- [Separate operational replay](OPERATIONAL_REPLAY.md): earlier 60-session/three-lag experiment, 11,298 records across 17 snapshots, not the manuscript workload.
- [Data availability](DATA_AVAILABILITY.md) and [publishing guide](PUBLISH.md).

The submitted PDF is unchanged. Code is offline-only; live server adapters are not included.

After the fresh runs, use `python verify_new_run.py --run runs/full_run/paper --replay runs/full_run/replay --scaling runs/full_run/scaling` to compare selected summaries to the saved backend evidence (not historical paper parity).
