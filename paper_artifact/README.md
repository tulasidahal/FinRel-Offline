# FinRel — ICDE 2027 submitted-paper artifact

This directory contains the evidence package associated with the submitted six-page manuscript **FinRel: Versioned Financial Data Management for Incremental Discovery of Evolving Cross-Asset Dependencies**.

## Start here

- [`submitted/FinRel_ICDE2027_Industry_Final.pdf`](submitted/FinRel_ICDE2027_Industry_Final.pdf) — exact submitted PDF, preserved unchanged.
- [`SUBMITTED_PAPER_RECORD.md`](SUBMITTED_PAPER_RECORD.md) — relationship between the submitted PDF and editable TeX snapshots.
- [`CLAIMS_LEDGER.csv`](CLAIMS_LEDGER.csv) — 455-record claim ledger (indices 0–454).
- [`CLAIM_RECONCILIATION.md`](CLAIM_RECONCILIATION.md) — superseded values, experiment separation, and reproducibility boundaries.
- [`PAPER_CLAIM_MATRIX.csv`](PAPER_CLAIM_MATRIX.csv) — map from each major paper claim to its evidence file and verification level.
- [`evidence_exports/`](evidence_exports/README.md) — machine-readable exports of Tables I–V and other reported summaries.

## Manuscript configurations

The paper's research evaluation and the operational replay are different:

| Property | Submitted paper | Operational shadow replay |
|---|---|---|
| Rolling window | 120 observed dates (main evaluation) | 60 observed sessions |
| Maximum positive lag | 5 | 3 |
| Candidate population | 32,300 versions (30,400 adjusted + 1,900 daywise; zero validated) | 11,298 candidate records |
| Statistical family | 20-series panel; 1,900 directed pair-lag hypotheses | No maxT validation |
| Real-data maxT | 19,999 permutations per specification | Not run |
| Correction replay | 20 series, 2,035 observed dates, 30 correction positions × 20 repetitions | Separate captured production replay |

The 6,786,800-row temporal replay fixture is a controlled query workload and is separate from the 32,300-row production candidate table.

## Verify the paper evidence without market data

From the repository root:

```sh
python paper_artifact/verify_submission_claims.py
python paper_artifact/verify_and_plot.py --output-dir paper_artifact/generated
```

`verify_submission_claims.py` checks table exports against the ledger and recorded CSVs. `verify_and_plot.py` recomputes replay summaries, validates the 15 scaling configurations and selected ledger claims, and regenerates Fig. 2 and Fig. 3. The scripts do not rerun raw source reconciliation, maxT permutations, temporal database queries, or the original 661-date scaling run.

## Evidence included

- 455-row claim ledger and reconciliation note;
- 600 recorded correction-replay trials (30 correction positions × 20 repetitions);
- corrected 15-configuration scaling CSV and preserved original export;
- machine-readable exports for Tables I–V;
- ledger-derived price-basis, synthetic-suite, and temporal-fixture summaries;
- editable LaTeX, scaling table source, architecture TikZ, and exact submitted PDF;
- Fig. 1 PNG export from the submitted PDF; Fig. 2 and Fig. 3 regeneration scripts and PNGs;
- ten research-code snapshots, with [`research_scripts_reference/SCRIPT_INVENTORY.csv`](research_scripts_reference/SCRIPT_INVENTORY.csv).

Tables I, II, and IV are ledger-derived table exports, not the missing original raw query/source output files. Table III is recalculated from the recorded trial CSV. Table V is supported by the recorded scaling CSV. Full maxT null maxima, original market source inputs, raw temporal query samples, and some milestone dependencies are not included. This package supports selected aggregate verification and figure regeneration, not full source-level re-execution.

## Compile/edit

The editable TeX source is `FinRel_ICDE2027_Industry_Track.tex`; it is provided for future editing and is not asserted to reproduce the exact submitted PDF byte-for-byte. See `SUBMITTED_PAPER_RECORD.md`. Fig. 1 is drawn in TikZ in the TeX source. `scaling_table.tex` is the editable scaling table.

## Data and licensing

Original NEPSE market records, raw OHLCV, and source SQL dumps are excluded pending redistribution authorization. The operational capture's inputs and symbol-level reference outputs are also local-only. See `../DATA_AVAILABILITY.md` and `../LICENSE_SCOPE.md`.
