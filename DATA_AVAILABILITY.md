# Data availability and redistribution

The public repository contains the paper's recorded aggregate evidence and source-code snapshots, plus the separate operational replay implementation. This combined distribution includes the December 2 real OHLCV capture in `data/finrel_paper_capture/`; it does not include the authenticated original research vintage, full source database, or all original experiment intermediates.

**Manuscript evidence:** the public `paper_artifact/` directory includes the 455-record claims ledger, recorded correction-replay trial CSV, corrected 15-configuration scaling CSV, machine-readable table exports, figure-reproduction and verification scripts, research-code snapshots, editable LaTeX, and the exact submitted PDF. Tables I, II, and IV are exports of the submitted-paper values cross-referenced to the ledger; they are not substitutes for absent raw source/query output files. The replay and scaling CSVs support direct aggregate recomputation and figure regeneration. The detailed 7,144 intermediate and 264 exhaustive-reference comparison logs are not included.

**Operational capture:** the uploaded November 2026 capture manifest explicitly classifies its inputs as `PRIVATE_PENDING_REDISTRIBUTION_REVIEW`. The 51 candidate-level reference files also contain symbol-level derived outputs. The public repository therefore excludes `inputs/` and `reference_outputs/`. Their SHA-256 receipts and non-sensitive per-session aggregate counts are preserved in `verification/`; the complete capture is retained only in the local reproduction archive. Obtain data-owner approval before publishing either directory.

Public accessibility of NEPSE financial records does not establish redistribution rights. The software license does not extend to third-party market data, source-call payloads, candidate-level outputs, or third-party dependencies. Confirm software copyright ownership and data rights before publication.

## Real-data paper-mode update

`PAPER_REAL_DATA.md` documents how to produce an authorized capture from both real source price models and execute the paper configuration. The new public evidence export is aggregate-only by default. Historical source identity and exact original snapshot schedule remain unverified; do not claim full parity based only on the 32,300 count.

The new backend evidence includes aggregate null maxima (not the original historical permutation arrays), timing trials without symbol labels, and summary JSON. The combined distribution includes both real OHLCV exports and their unchanged manifest, which classifies redistribution as private pending authorization. Full derived panels and live server code are not needed and are omitted; the offline workflow regenerates panels and candidate database.
