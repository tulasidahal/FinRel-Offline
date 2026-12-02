# Machine-readable exports for the submitted paper

These CSVs make the paper's printed tables and headline measurements easy to inspect without opening the PDF.

## Provenance classes

- **Recorded trial/configuration evidence:** Table III is calculated from the 600-row-per-method correction-replay CSV; Table V is a formatted view of the corrected 15-configuration scaling CSV.
- **Ledger-derived table exports:** Tables I, II, and IV are transcribed from the submitted PDF and cross-referenced to the 455-record claims ledger. They are not raw source-audit, permutation-maxima, or query-timing files.
- **Ledger-derived summaries:** Price-basis, synthetic-suite, maxT-design, correction-correctness, and temporal-fixture CSVs expose selected aggregates and corresponding ledger row references.

## Files

| File | Paper use | Provenance |
|---|---|---|
| `table_I_source_reconciliation.csv` | Table I, p. 2 | Submitted-paper values cross-referenced to ledger |
| `table_II_real_data_maxT.csv` | Table II, p. 4 | Submitted-paper values; final q95 values use later ledger rows 422–427 |
| `table_III_correction_replay.csv` | Table III, p. 4 | Recomputed from the recorded 600-trial CSV |
| `table_IV_temporal_queries.csv` | Table IV, p. 4 | Submitted-paper values cross-referenced to ledger |
| `table_V_scaling.csv` | Table V, p. 5 | Formatted from all 15 corrected scaling configurations; RSS column is Numba process RSS |
| `price_basis_summary.csv` | Price-basis results, pp. 1–2 | Ledger-derived |
| `synthetic_validation_suites.csv` | Synthetic validation, p. 4 | Ledger-derived; the two suites are explicitly separate |
| `real_data_maxT_design.csv` | Real-data maxT specification, p. 4 | Ledger-derived family size, permutation count, resolution, and FWER |
| `correction_correctness_summary.csv` | Correction correctness, p. 4 | Ledger-derived comparison counts and error; detailed comparison logs are not included |
| `temporal_query_fixture_summary.csv` | Temporal fixture results, p. 4 | Ledger-derived |

## Important limitation

The exports preserve the values reported in the submitted paper and provide traceability. They do not recreate absent raw source records, the full maxT permutation maxima, the raw temporal query timings, or the original experiment databases. `verify_submission_claims.py` checks consistency between these exports, the recorded replay/scaling CSVs, the final ledger records, and the submitted PDF's recorded checksum; it does not rerun those missing experiments.
