# FinRel — Versioned Financial Data Management for Incremental Discovery of Evolving Cross-Asset Dependencies

FinRel is a financial data management and analytics system developed for Lagani Sutra, using historical market data from the Nepal Stock Exchange (NEPSE). It supports incremental discovery of rolling cross-asset dependencies, bounded recomputation after corrections, and bitemporal retrieval of versioned dependency candidates.

This standalone research artifact accompanies the ICDE 2027 Industry & Application Track paper. It includes offline computation engines, captured market data, experimental evidence, and reproducibility scripts. Candidates represent exploratory statistical associations, not validated trading signals.

## Experimental configuration

The primary workflow uses adjusted and unadjusted OHLCV data through November 13, 2026.

| Parameter | Configuration |
|---|---:|
| Adjusted OHLCV records | 540,729 |
| Unadjusted OHLCV records | 553,176 |
| Statistical universe | 20 securities |
| Rolling window | 120 observed dates |
| Positive lags | 1–5 |
| Minimum matched observations | 80 |
| Directed pair–lag hypotheses per family | 1,900 |
| maxT permutations per specification | 19,999 |
| Adjusted candidate versions | 30,400 |
| Unadjusted candidate versions | 1,900 |
| Total candidate versions | 32,300 |
| Historical correction replay dates | 2,035 |
| Correction positions × repetitions | 30 × 20 |
| Scaling universe sizes | 20, 50, 100, 250, 479 |
| Scaling window sizes | 60, 120, 250 |

The workflow evaluates source reconciliation, statistical validation under a circular-shift maxT null, versioned dependency publication, temporal queries, controlled correction replay, and computational scalability. The correction workload applies controlled perturbations to real return histories; it does not represent observed vendor revisions.

## Quick start

Use Python 3.12 (the backend reference environment) or Python 3.13. The bundled real-data capture is located in `data/finrel_paper_capture/`. No live database, credentials, or separate data download is required.

### Windows (PowerShell)

```powershell
py -3.13 -m venv venv
.\venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements-paper.txt
.\venv\Scripts\python.exe reproduce.py --mode verify
.\venv\Scripts\python.exe reproduce.py --mode paper
```

### Linux/macOS

```sh
python3.12 -m venv venv
./venv/bin/python -m pip install -r requirements-paper.txt
./venv/bin/python reproduce.py --mode verify
./venv/bin/python reproduce.py --mode paper
```

## Reproduction modes

| Mode | Purpose |
|---|---|
| `verify` | Verify capture hashes, original manuscript evidence and recorded backend results without recomputing experiments. |
| `paper` | Execute source reconciliation, three maxT families, 32,300-version publication and five temporal query workloads using the bundled capture. |
| `full` | Execute the paper workflow, 600 correction trials per method and all 15 scaling configurations. |

Run the complete supported workload using the virtual environment's Python:

```sh
python reproduce.py --mode full --output runs/full_run
```

Use a fresh output directory for each execution. The full scaling workload can be memory- and CPU-intensive; a dedicated analysis machine is recommended. See [PAPER_REAL_DATA.md](PAPER_REAL_DATA.md) for individual experiment commands.

## Reference execution results

The December 2, 2026 backend capture provides the reference for offline re-execution.

| Experiment | Reference result |
|---|---|
| Candidate publication | 32,300 versions |
| Latest-window statistical validation | Zero significant discoveries in all three families at α = 0.05 |
| Temporal query verification | Five query counts and independent oracle checks passed |
| Correction replay | 600 trials per method; 7,144 intermediate and 264 exhaustive comparisons passed |
| Scaling | Numerical agreement of Numba and DuckDB SQL with NumPy in all 15 configurations |

Fresh execution summaries are compared with the bundled backend evidence using `verify_new_run.py`. Runtime measurements are host-specific. Floating-point comparisons near statistical decision boundaries require care; recorded and newly computed p-values are retained independently.

## Repository layout

| Path | Contents |
|---|---|
| `finrel_shadow/paper/` | Offline experiment engines |
| `data/finrel_paper_capture/` | Real adjusted and unadjusted OHLCV inputs and capture manifest |
| `paper_artifact/` | Submitted manuscript, 455-record claim ledger, Tables I–V, recorded measurements and figure scripts |
| `verification/backend_paper_20261202/` | Reference execution summaries, replay evidence and scaling reports |
| `reproduce.py` | Unified execution entry point |
| `verify_new_run.py` | Fresh-run summary verification |
| `runs/` | Locally generated experiment outputs |

## Reproducibility scope and data provenance

The artifact provides two complementary forms of evidence: the archived manuscript results and an executable reference experiment using a fixed, checksummed backend capture. The capture is a revised historical data vintage, rather than an authenticated copy of the original manuscript inputs. The publication schedule is reconstructed from eight source-observed dates. Nine of 21 source audit metrics and two maxT permutation summaries differ from the archived manuscript values; the three observed maximum correlations and latest-window significance conclusions agree. Matching publication counts do not establish individual candidate identity. The original Python-object baseline, large 6,786,800-row temporal fixture and original synthetic-validation workloads are archived evidence rather than fresh workloads in this runner. No synthetic market data are substituted in the real-data workflow.

The [operational replay](OPERATIONAL_REPLAY.md) documents a separate 60-session, three-lag deployment workload and is not part of the primary manuscript experiment.

See [data availability](DATA_AVAILABILITY.md) and [publishing instructions](PUBLISH.md) for provenance and redistribution conditions. The capture manifest designates the inputs as private until redistribution is authorized; confirm authorization before publishing the bundled market records.
