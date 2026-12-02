# Scalability experiment — executed 2026-11-23

The benchmark source is the user-confirmed adjusted `livedata_adjusted` series. It contains 540,729 rows, 479 symbols, and 6,642 distinct observed dates over 1997-07-20 to 2026-11-13. The benchmark filters to `session_date >= 2024-01-01`, leaving 217,118 rows across **661 distinct source-observed dates** from 2024-01-01 to 2026-11-13. These are observed source dates, not calendar days. Historical corporate-action factor vintages and source-publication/availability timestamps are not supplied; the benchmark is retrospective, not point-in-time certified.

The 479-series universe has 462 non-index security symbols plus 17 market/sector index series. Tested sizes are 20, 50, 100, 250, 479; windows are 60, 120, 250; maximum lag is 5; minimum observations are ceil(2W/3) = 40, 80, 167.

## Numba and NumPy

Numba 0.65.1 (`numba.njit(cache=True)`, llvmlite 0.47.0) compiles the six-sum update kernel to native CPU code through LLVM. JIT warmup is excluded. Numba p50/p95 are over all 661 update calls. NumPy is five repeated exhaustive recomputations of the latest snapshot; it is not a full-history run.

## DuckDB SQL

DuckDB uses a four-thread pair/lag self-join, pairwise `COUNT` and `CORR` aggregation with a 2 GB query memory limit. The SQL baseline recomputes the latest snapshot. Three repetitions were measured for N<=250; **ten independent query executions were measured for each N=479 window**. The p50/p95 values use all ten raw samples and remain local descriptive latency estimates, not production tail-latency guarantees.

The one-time long-form input preparation and DuckDB `CREATE TABLE ret` load were measured separately for N=479. This measures wide-panel-to-long-form preparation plus in-memory DuckDB table loading; it does not include parsing/importing the original SQL dump. Query latency excludes this one-time setup.

## Results

| N | W | Numba total 661 updates (s) | Numba p50/p95 per update (ms) | Numba peak RSS (MB) | NumPy latest snapshot p50/p95 (s) | NumPy total measured (s) | DuckDB SQL latest snapshot p50/p95 (s) | SQL total measured (s) | SQL peak RSS (MB) | SQL samples |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 20 | 60 | 0.0056 | 0.007/0.011 | 195.2 | 0.0004/0.0005 | 0.0018 | 0.0111/0.0117 | 0.0310 | 196.8 | 3 |
| 20 | 120 | 0.0049 | 0.007/0.009 | 195.3 | 0.0004/0.0005 | 0.0020 | 0.0117/0.0128 | 0.0359 | 196.9 | 3 |
| 20 | 250 | 0.0050 | 0.007/0.008 | 195.3 | 0.0006/0.0012 | 0.0034 | 0.0209/0.0218 | 0.0628 | 198.7 | 3 |
| 50 | 60 | 0.0356 | 0.043/0.064 | 196.2 | 0.0009/0.0010 | 0.0042 | 0.0337/0.0346 | 0.0970 | 208.4 | 3 |
| 50 | 120 | 0.0333 | 0.043/0.097 | 196.5 | 0.0026/0.0040 | 0.0124 | 0.0542/0.0571 | 0.1653 | 210.2 | 3 |
| 50 | 250 | 0.0286 | 0.043/0.060 | 196.4 | 0.0020/0.0020 | 0.0095 | 0.0981/0.1039 | 0.2994 | 210.8 | 3 |
| 100 | 60 | 0.1160 | 0.171/0.248 | 200.4 | 0.0018/0.0022 | 0.0096 | 0.1161/0.1171 | 0.3445 | 266.7 | 3 |
| 100 | 120 | 0.1089 | 0.170/0.231 | 200.4 | 0.0028/0.0036 | 0.0148 | 0.2024/0.2204 | 0.6269 | 279.4 | 3 |
| 100 | 250 | 0.1031 | 0.170/0.231 | 200.2 | 0.0053/0.0082 | 0.0295 | 0.4325/0.4376 | 1.2837 | 280.8 | 3 |
| 250 | 60 | 0.7314 | 1.126/1.367 | 224.8 | 0.0089/0.0159 | 0.0527 | 0.8185/0.9533 | 2.5025 | 510.8 | 3 |
| 250 | 120 | 0.6982 | 1.115/1.373 | 224.8 | 0.0128/0.0142 | 0.0655 | 1.4482/1.4494 | 4.2934 | 517.1 | 3 |
| 250 | 250 | 0.6115 | 1.085/1.295 | 224.9 | 0.0238/0.0248 | 0.1192 | 2.0800/2.1824 | 6.0242 | 612.2 | 3 |
| 479 | 60 | 1.8570 | 2.944/3.516 | 300.5 | 0.0311/0.0543 | 0.1825 | 7.3258/8.3637 | 74.1726 | 2069.0 | 10 |
| 479 | 120 | 2.0168 | 3.072/4.069 | 300.4 | 0.0532/0.0771 | 0.2950 | 16.5650/18.0939 | 167.8342 | 2060.2 | 10 |
| 479 | 250 | 1.8748 | 2.920/3.812 | 300.3 | 0.0927/0.0944 | 0.4618 | 24.3996/27.0949 | 246.3571 | 2100.3 | 10 |

All 15 Numba configurations matched exhaustive NumPy at the final state; all 15 DuckDB SQL configurations matched the exhaustive NumPy snapshot. The SQL output cardinality is N(N-1)L for all tested sizes.

## N=479 DuckDB setup cost

| W | Long-form DataFrame preparation (s) | DuckDB table load (s) | Total one-time build/load (s) | Median query (s) | First snapshot end-to-end (s) |
|---:|---:|---:|---:|---:|---:|
| 60 | 0.0220 | 0.0362 | 0.0582 | 7.3258 | 7.3840 |
| 120 | 0.0281 | 0.0660 | 0.0941 | 16.5650 | 16.6592 |
| 250 | 0.0304 | 0.0755 | 0.1059 | 24.3996 | 24.5055 |

Table preparation/load is a one-time connection setup, not a per-snapshot cost. It is small relative to the query time in this experiment. The table build uses the already materialized 661×479 wide return panel; it is not the full SQL source-ingestion pipeline.

## Python object reference versus Numba at W=120

| N | Python total (s) | Python p50/p95 (ms) | Numba total (s) | Numba p50/p95 (ms) | Python/Numba speedup |
|---:|---:|---:|---:|---:|---:|
| 20 | 0.0626 | 0.090/0.156 | 0.0049 | 0.007/0.009 | 12.76× |
| 50 | 0.2441 | 0.385/0.461 | 0.0333 | 0.043/0.097 | 7.32× |
| 100 | 2.2681 | 3.497/4.341 | 0.1089 | 0.170/0.231 | 20.83× |
| 250 | 16.6472 | 26.192/30.402 | 0.6982 | 1.115/1.373 | 23.84× |
| 479 | 57.2197 | 92.380/111.533 | 2.0168 | 3.072/4.069 | 28.37× |

The N=479 Python-object reference completed all 661 sessions in 57.22 seconds of measured update-call time (57.62 seconds wall time excluding panel read). Its Numba counterpart took 2.02 seconds, a measured 28.37× speedup. These are single-process local measurements, not deployment/SLA evidence.