# FinRel operational replay — November 2026 capture

## Overview

FinRel is a temporal financial dependency discovery system developed within **Laganisutra**, a deployed financial analytics platform for the Nepal Stock Exchange (NEPSE).

The system identifies evolving relationships between financial assets through rolling-window analysis, directed lead–lag correlation, vectorized computation and incremental dependency maintenance.

This guide documents the separate operational replay, not the paper experiments. The local reproduction bundle includes captured financial inputs, original computation code, selected reference outputs and verification tools. The public code-only distribution excludes captured inputs and reference outputs pending redistribution approval. Obtain authorized copies and restore them to the repository root before running the replay.

No access to the production database, external API or another research repository is required.

## 1. Key Features

- Evolving cross-asset dependency discovery.
- Directed lead–lag correlation analysis.
- Rolling-window financial time-series processing.
- Integration of raw and adjusted market price histories.
- Missing-observation handling.
- Vectorized dependency computation.
- Incremental dependency maintenance.
- Full vectorized rebuild verification.
- Temporal candidate snapshots.
- Database-independent offline reproduction.
- SHA-256 input and computation-source integrity verification.
- Cross-platform numerical result verification.

The generated relationships represent exploratory statistical candidates rather than confirmed causal relationships or independently validated trading signals.

## 2. Dataset and Experimental Capture

The experimental inputs originate from publicly accessible financial market information associated with the Nepal Stock Exchange and captured during execution of the FinRel pipeline on the Laganisutra production infrastructure.

| Parameter | Description |
|---|---|
| Market | Nepal Stock Exchange (NEPSE) |
| Experimental period | November 2–26, 2026 |
| Capture date | November 29, 2026 |
| Newly computed sessions | 15 |
| Preserved prior snapshots | 2 |
| Total verified snapshots | 17 |
| Recorded source calls | 32 |
| Observed symbol universe | 478–480 |
| Rolling window | 60 observed sessions |
| Maximum lag | 3 |
| Minimum observations | 20 |
| Correlation threshold | 0.5 |
| Candidate records | 11,298 |

The recorded inputs preserve the values, ordering and relevant data types observed at the original computation boundary.

No synthetic data or fabricated experimental measurements are used in the captured experiment.

### Data Semantics

The captured price histories reflect revised-now market data rather than independently verified historical point-in-time data vintages.

The observed session calendar is derived from available raw market records and is not an authoritative exchange calendar.

For example, November 12, 2026 contains only 13 observed raw and adjusted price rows. Such limited-coverage sessions are retained as observed rather than silently removed or replaced.

The artifact preserves these source characteristics to reproduce the captured experiment faithfully.

## 3. System Architecture

The original production implementation retrieves financial information through read-only source adapters.

The offline artifact replaces live source access with recorded input playback while preserving the original computation logic.

The reproduction workflow consists of:

1. Verification of captured input data and computation-source integrity.
2. Restoration of captured prior state where applicable.
3. Recorded source-call playback.
4. Construction of rolling financial time-series windows.
5. Handling of missing market observations.
6. Vectorized directed lead–lag correlation computation.
7. Incremental dependency maintenance.
8. Candidate extraction using the configured threshold.
9. Verification against vectorized rebuild results.
10. Generation of temporal candidate snapshots.
11. Comparison against captured production reference outputs.

The captured experiment uses both vectorized rebuild and in-process incremental execution modes.

Vectorized rebuilds are performed when required by the computation state or changing kernel signature.

## 4. Repository Structure

    finrel_shadow/

    inputs/
        calls/
        prior/
        manifest.json

    reference_outputs/
    verification/

    replay.py
    verify_reproduction.py
    compare_outputs.py
    requirements.txt
    .python-version
    .gitignore
    README.md

| Component | Description |
|---|---|
| `finrel_shadow/` | Original FinRel computation package |
| `inputs/` | Recorded real-world inputs and applicable prior state |
| `reference_outputs/` | Selected original production reference results |
| `verification/` | Verification digests, receipts and validation records |
| `replay.py` | Offline experiment execution |
| `verify_reproduction.py` | Candidate and numerical result verification |
| `compare_outputs.py` | Original strict output comparison utility |
| `requirements.txt` | Required Python dependencies |

## 5. Installation

### Requirements

- Python 3.12
- Django 4.2
- NumPy 2.2.3
- Pandas 2.3.3
- pip
- Windows or Linux

No MySQL, ClickHouse, Docker, GPU or external database service is required for offline reproduction.

### Windows PowerShell

    py -3.12 -m venv .venv
    .\.venv\Scripts\Activate.ps1
    python -m pip install -r requirements.txt

### Linux

    python3.12 -m venv .venv
    source .venv/bin/activate
    python -m pip install -r requirements.txt

The specified dependencies are intended for an isolated research reproduction environment rather than a publicly accessible Django web service.

## 6. Reproducing the Experiment

### Step 1 — Verify Input Integrity

    python replay.py --inputs inputs --verify-only

Expected output:

    Verified input and computation code hashes: finrel_shadow 32 source calls

This step verifies the captured input files and original computation-source hashes before execution.

### Step 2 — Execute Offline Replay

    python replay.py --inputs inputs --output replayed

The experiment reconstructs the temporal dependency snapshots using captured real-world financial inputs.

Example principal result fields for November 26, 2026:

    {
      "status": "observed_candidate_snapshot",
      "mode": "incremental_in_process",
      "symbols": 480,
      "window": 60,
      "max_lag": 3,
      "min_obs": 20,
      "threshold": 0.5,
      "tested_directed_lag_slots": 689760,
      "finite_directed_lag_scores": 367481,
      "candidate_count": 862,
      "verification": "vectorized_rebuild_agreement",
      "statistical_validation": "not_performed",
      "data_semantics": "revised_now_not_point_in_time"
    }

Execution times, run identifiers and machine-specific output paths may differ between runs.

Use a fresh output directory for each experiment execution.

### Step 3 — Verify Reproduced Results

    python verify_reproduction.py --replayed replayed

Observed verification output on the validated Windows environment:

    MATCH context.json 17 artifacts
    MATCH manifest.json 17 artifacts
    NUMERICAL MATCH {
      "absolute_tolerance": 1e-12,
      "candidate_rows": 11298,
      "maximum_absolute_difference": 2.886579864025407e-15,
      "nonidentical_scores": 132,
      "order_checked": false,
      "snapshots": 17
    }
    PASS: selected captured server results reproduced; production timing and historical paper parity are not tested.

The number of non-identical floating-point scores and maximum numerical difference may vary across supported numerical environments.

## 7. Experimental Results

### Daily Dependency Discovery

| Trading Date | Symbols | Tested Directed Lag Slots | Finite Scores | Candidates |
|---|---:|---:|---:|---:|
| 2026-11-02 | 478 | 684,018 | 363,877 | 699 |
| 2026-11-03 | 478 | 684,018 | 363,901 | 635 |
| 2026-11-04 | 478 | 684,018 | 362,991 | 623 |
| 2026-11-05 | 478 | 684,018 | 364,347 | 637 |
| 2026-11-06 | 478 | 684,018 | 365,343 | 637 |
| 2026-11-12 | 478 | 684,018 | 365,338 | 683 |
| 2026-11-13 | 478 | 684,018 | 364,347 | 696 |
| 2026-11-17 | 479 | 686,886 | 363,674 | 711 |
| 2026-11-18 | 479 | 686,886 | 363,005 | 773 |
| 2026-11-19 | 479 | 686,886 | 363,000 | 813 |
| 2026-11-20 | 480 | 689,760 | 364,350 | 857 |
| 2026-11-23 | 480 | 689,760 | 365,391 | 902 |
| 2026-11-24 | 480 | 689,760 | 367,039 | 894 |
| 2026-11-25 | 480 | 689,760 | 367,097 | 876 |
| 2026-11-26 | 480 | 689,760 | 367,481 | 862 |
| **Total candidates** | | | | **11,298** |

The candidate total represents accumulated candidate records across the newly computed temporal snapshots, rather than 11,298 unique cross-asset relationships.

### Computation Modes

| Computation Mode | Sessions |
|---|---:|
| Vectorized rebuild | 3 |
| Incremental in-process | 12 |
| **Total** | **15** |

Vectorized rebuilds occurred on November 2, November 17 and November 20, 2026.

All 15 newly computed sessions reported vectorized rebuild agreement.

## 8. Cross-Platform Reproducibility

The FinRel artifact was successfully validated in a native Windows environment on November 29, 2026.

### Validated Environment

| Component | Version |
|---|---|
| Operating system | Windows |
| Machine architecture | AMD64 |
| Python | 3.12.10 |
| Django | 4.2 |
| NumPy | 2.2.3 |
| Pandas | 2.3.3 |

### Numerical Verification Results

| Metric | Observed Result |
|---|---:|
| Verified snapshots | 17 |
| Context artifacts matched | 17 |
| Selected manifest artifacts matched | 17 |
| Candidate records compared | 11,298 |
| Identical correlation scores | 11,166 |
| Non-identical correlation scores | 132 |
| Maximum absolute difference | 2.886579864025407e-15 |
| Absolute tolerance | 1e-12 |
| Ranking order checked | No |
| Overall verification | PASS |

The numerical differences are consistent with floating-point variation across numerical computation environments.

The observed maximum absolute difference is below the configured numerical acceptance threshold.

Numerical equivalence is explicitly distinguished from bitwise identity.

Candidate identity and other compared non-correlation fields must match according to the verifier. Correlation scores are compared using the stated absolute numerical tolerance.

Candidate ordering is not independently verified, and exact ranking equivalence is therefore not claimed.

No original computation algorithms, captured inputs or production reference values were modified to obtain numerical agreement.

Linux-based local replay validation was also performed during artifact preparation using a minimal Django command-harness substitute.

The subsequent native Windows execution verified the reproduction workflow using the installed Django, NumPy and Pandas dependencies.

## 9. Reproducibility and Data Integrity

The artifact preserves:

- Original captured financial input values.
- Recorded source-call ordering.
- Relevant input data types and numerical precision.
- Original dependency computation algorithms.
- Rolling-window and lag configuration.
- Applicable prior temporal snapshots.
- Selected production reference outputs.
- Input and computation-source SHA-256 hashes.
- Original experiment completion and result-hash receipts.

The verification mechanism evaluates the selected context artifacts, manifest fields, candidate identities and numerical correlation scores.

Machine-dependent execution metadata, local runtime measurements and generated run identifiers are excluded from deterministic comparisons where appropriate.

Original capture receipts are retained for provenance. They do not imply that every intermediate production output is distributed.

No production benchmark measurements have been fabricated, modified or substituted.

## 10. Data Availability

The experimental inputs are derived from publicly accessible financial market information associated with the Nepal Stock Exchange.

The local bundle includes the captured input datasets and selected reference results required to reproduce the operational experiment. The public distribution excludes these directories; obtain them separately only with redistribution authorization.

Production database credentials, private configuration files and full internal server logs are not required for offline execution.

Original capture metadata is retained for provenance. Historical capture classifications relate to the original export workflow.

Public accessibility of the underlying financial information is distinct from applicable licensing and redistribution terms.

## 11. Scope and Limitations

The artifact verifies the captured FinRel experiment covering November 2–26, 2026.

Offline verification covers dependency computation, incremental maintenance, selected context and manifest fields, candidate identity and numerical correlation agreement.

The following limitations apply:

- Captured financial histories are revised-now data rather than independently verified historical point-in-time data.
- The observed session calendar is not an authoritative exchange calendar.
- Market coverage varies across observed sessions.
- Candidate ranking order is not independently verified.
- Statistical significance validation was not performed in the captured experiment.
- Correlation candidates do not establish causality.
- Predictive profitability and trading strategy performance are not established.
- The supplied capture does not independently verify experiments performed on other historical periods.
- Offline replay does not reproduce production database latency, network throughput, infrastructure resource consumption or production availability.

Local execution times must not be interpreted as original production benchmark measurements.

## 12. Research Context

FinRel was developed as part of ongoing research into temporal dependency discovery, incremental financial analytics, scalable time-series processing and evolving cross-asset relationships.

This repository accompanies research prepared for the **IEEE International Conference on Data Engineering (ICDE 2027), Industry and Application Track**.

This is separate operational evidence. For manuscript-specific experiments and aggregate verification see [paper_artifact/README.md](paper_artifact/README.md).

## 13. Citation

If you use this repository or its methodology in academic research, please cite the associated research paper when its final bibliographic information becomes available.

## 14. License

See [LICENSE](LICENSE) for authorized original software and [DATA_AVAILABILITY.md](DATA_AVAILABILITY.md) for the distinct restrictions on data. License ownership must be confirmed by the maintainer before publication.

## 15. Acknowledgments

This work utilizes financial market information associated with the Nepal Stock Exchange and the financial data processing infrastructure developed within Laganisutra.