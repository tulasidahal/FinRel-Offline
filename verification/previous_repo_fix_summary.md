# FinRel-Offline repository alignment summary

This update aligns the public artifact layout with the already-submitted six-page ICDE 2027 paper. The submitted PDF is archived unchanged at `paper_artifact/submitted/FinRel_ICDE2027_Industry_Final.pdf`.

## Added or corrected

- Added the exact submitted PDF and a checksum record.
- Added machine-readable exports for Tables I–V, plus price-basis, maxT design, correction-correctness, synthetic-suite, and temporal-fixture summaries.
- Added `PAPER_CLAIM_MATRIX.csv` mapping paper claims to evidence and reproducibility limits.
- Expanded `CLAIM_RECONCILIATION.md`, including the superseded maxT critical values (ledger rows 374/376) and the final values used in the submitted paper (rows 422/424/426).
- Added a 10-script inventory documenting research-code snapshot dependencies and missing source-level components.
- Added a non-sensitive summary of the separate 17-snapshot operational capture.
- Kept the manuscript research evaluation (120 dates, five lags, 32,300 candidate versions) separate from the operational replay (60 sessions, three lags, 11,298 candidate records).

## Verification performed

- 455 ledger records and indices 0–454 checked.
- Table I (11 rows), Table II (3 rows), Table III (600 recorded trials), Table IV (5 rows), and Table V (15 configurations) checked.
- Recorded replay medians and scaling metrics recalculated from the supplied CSVs.
- All 15 Numba and DuckDB SQL correctness flags checked against the scaling export.
- 17 operational snapshots / 11,298 candidate records checked against the uploaded reference outputs and preserved hash receipts.
- Four operational-engine unit tests passed.
- Exact submitted PDF SHA-256 verified in both archives.

## Distribution boundary

The GitHub-ready archive excludes `inputs/` and candidate-level `reference_outputs/` because the capture manifest marks the input as `PRIVATE_PENDING_REDISTRIBUTION_REVIEW`. The local full archive preserves both directories unchanged. Do not upload the local full archive to GitHub without data-owner clearance.

The paper's raw-market source reconciliation, full maxT permutation runs, temporal database queries, and original 661-date scaling experiment were not rerun in this packaging session. The public artifact verifies recorded evidence and regenerates figures; it does not claim complete source-level reproduction.

## Remote publication

The files are prepared locally. No commit or push to `github.com/tulasidahal/FinRel-Offline` has been performed or verified.
