# Real-data paper experiment: W=120, L=5

This runnable path complements the archived paper evidence, which is unchanged. The previous 60-session, three-lag operational replay is retained for its separate workload; it is not used to claim paper parity. The manuscript is already submitted and has not been changed.

## 1. Bundled real capture

The real adjusted and unadjusted OHLCV records are included in `data/finrel_paper_capture/` with their original manifest and hashes. No server connection or data preparation is needed. The capture is through November 13, 2026, and preserves duplicate source records. Redistribution remains subject to authorization. No floorsheet/fundamental data are needed for the submitted experiments.

Use `python reproduce.py --mode paper` or `python reproduce.py --mode full --output runs/full_run` for the integrated workflow. The following commands are manual alternatives.

## 2. Install the standalone analysis dependencies

Use a separate environment for the paper, since its dependency versions differ from the earlier operational replay. Python 3.12 is recommended for the server-matched environment; the server used Python 3.12.3. On Windows PowerShell from the extracted public repository:

```powershell
py -3.12 -m venv ..\finrel-paper-venv
..\finrel-paper-venv\Scripts\Activate.ps1
python -m pip install -r requirements-paper.txt
$env:OPENBLAS_NUM_THREADS='1'
$env:OMP_NUM_THREADS='1'
```

On Linux, use `python3 -m venv ../finrel-paper-venv` and `source ../finrel-paper-venv/bin/activate`; set `OPENBLAS_NUM_THREADS=1` and `OMP_NUM_THREADS=1` for repeatable resource usage. These are fresh benchmark executions, not historical timing equivalence.

## 3. Run price reconciliation, three real maxT families and temporal publication/queries

Prefer the actual original pilot DuckDB if it contains `temporal_edge_versions`:

```powershell
python -m finrel_shadow.paper.run --inputs data/finrel_paper_capture --output ../paper_run --archive-db ../original_research.duckdb
```

If original publication dates are known, replace the archive option with `--snapshot-dates` followed by the eight actual dates. If not, run an **explicitly new** publication using the latest eight dates where core securities have observations:

```powershell
python -m finrel_shadow.paper.run --inputs data/finrel_paper_capture --output ../paper_run --reconstruct-eight-snapshots --allow-source-drift
```

This computes every finite directed pair-lag candidate (20 x 19 x 5), with no correlation threshold or best-lag collapse. Two adjusted models across eight dates plus daywise at the latest date yield 32,300 only when all 17 families have 1,900 finite scores. No padding, duplicated artificial rows or count normalization is allowed. The original schedule is not currently recovered; matching counts do not prove identical historical candidates. Fresh publication receives a new system timestamp. The three latest-window real maxT tests use 19,999 permutations, minimum 80 matches and fixed seed 20261123 by default. New adjusted source rows must match the archived source counts and reconciliation checks; source drift causes the script to stop unless `--allow-source-drift` explicitly permits a new, non-parity run.

The result directory includes private real panels and candidate scores, a reconstructed DuckDB when requested, an input/source audit, raw new query timings, a publication schedule, and a JSON comparison to Tables I, II and IV. An archive supplied via `--archive-db` is opened read-only. The reconstructed panel calendar and residualization are documented in the run report and have not been independently authenticated against the original panel files. The adjusted-raw maxT has already matched the paper from the supplied real SQL archive; the new residualized p-value differs from the original. The December 2 backend capture completed all three maxT families and the reconstructed 32,300-row publication; see the new backend evidence.

## 4. Run the paper's controlled replay and scaling workloads

The correction runner uses the exact recorded correction dates, symbols and positions (the ledger's original CSV), a 2,035-date/20-security real return panel, W=120, L=5, 80 matches, checkpoints every 50 positions, and +0.01 controlled log-return corrections. It checks all intermediate six-sum states and sampled independent exhaustive scores. Its implementation is the vectorized shadow engine, not the unavailable original Python-object implementation; timings are new, separately reported.

```powershell
python -m finrel_shadow.paper.replay --panel ../paper_run/replay_panel.csv --recorded-schedule paper_artifact/replay_30pos_20rep.trials.csv --output ../paper_replay
```

Default: 30 positions × 20 repetitions = 600 trials per method. For a real-data smoke check, add `--positions 1 --repetitions 1` and use a new output directory. No synthetic input panel is generated. The code rejects a missing recorded date/symbol or nonfinite correction cell.

Run all 15 Numba, NumPy and DuckDB scaling configurations from the captured adjusted returns (661 dates expected; N=20/50/100/250/479; W=60/120/250; L=5). These are compute-intensive local experiments; prefer a separate analysis machine, not the production API process. Four DuckDB threads and 2 GB DuckDB memory limit; 5 NumPy repetitions; 10 SQL repetitions for all configurations (as in the backend run). The original Python-object baseline is not reproduced by this adapted executable.

```powershell
foreach ($n in 20,50,100,250,479) {
    $reps = 10
    foreach ($w in 60,120,250) {
        python -m finrel_shadow.paper.scaling --panel ../paper_run/scaling_panel.csv --universe-dir ../paper_run/universes --out "../paper_scaling/N${n}_W${w}.json" --size $n --window $w --max-lag 5 --numpy-reps 5 --sql-reps $reps --threads 4 --skip-python
        if ($LASTEXITCODE -ne 0) { throw "Scaling failed for N=$n W=$w" }
    }
}
```

The recorded historical replay/scaling measurements stay in `paper_artifact/`; regenerated timing results must never overwrite them. A fresh run of the original 6.79M controlled replay fixture is not supplied, and the paper's separate synthetic validation results are kept as recorded evidence, not recreated with fabricated data.

## 5. Export the real-run evidence for GitHub

```powershell
python -m finrel_shadow.paper.export_public --run ../paper_run --replay-results ../paper_replay --scaling-results ../paper_scaling --output ../public_real_run_evidence
```

This exports an allowlist of aggregate counts, comparison reports, aggregate null-maxima, query timings, replay/scaling summaries and hashes. Review the export for rights and sensitive details, then copy it into a new `verification/` subdirectory. Private prices, returns, symbol-level scores and original inputs are excluded. The bundled capture may be publicly distributed only if redistribution is approved. Reviewers can use the standalone executable with the authorized bundled inputs. The existing paper consistency verification can still be run with `python verify_package.py` and `python paper_artifact/verify_submission_claims.py`. The completed backend execution is in `verification/backend_paper_20261202/`. The earlier local partial execution is documented in `verification/paper_real_adjusted_partial/`.

## 6. Compare fresh execution against the captured backend results

```sh
python verify_backend_evidence.py --capture data/finrel_paper_capture
python verify_new_run.py --run ../paper_run --replay ../paper_replay --scaling ../paper_scaling
```

The first command checks saved evidence and real capture hashes; the second compares selected fresh summary values against the December 2 backend reference. Omit `--replay` or `--scaling` only if those workloads have not been run. A difference is reported as failure, not silently corrected. New timing values are excluded from equality checks. Individual historical candidate identity is not authenticated.
