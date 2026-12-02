# Bounded replay experiment — executed 2026-11-23

Input: 2035 observed dates and 20 instruments, 2018-01-01 to 2026-11-13. The correction fixture adds +0.01 to one finite log-return cell; these are controlled injections, not historical source revisions. Parameters: W=120, L=5, min_obs=80, checkpoint interval 50. Each of 30 correction positions has 20 repetitions, yielding 600 timed trials per method.

| Method | Median (s) | p95 (s) | Trials | Median replayed sessions |
|---|---:|---:|---:|---:|
| Full recompute | 0.195728 | 0.214057 | 600 | 2035.0 |
| Checkpoint-suffix replay | 0.103087 | 0.197762 | 600 | 1035.0 |
| Bounded-window replay | 0.018495 | 0.022249 | 600 | 150.5 |

- Bounded vs full median speedup: 10.58×.
- Bounded vs checkpoint-suffix median speedup: 5.57×.
- Correctness: all comparisons passed; 7,144 intermediate snapshot comparisons and 264 exhaustive-reference comparisons.
- Maximum absolute correlation error at the sampled exhaustive-reference comparisons: 1.005e-14.

Bounded replay recomputes the impact interval through `d + W + L - 1`, starting from the checkpoint before the correction. It still needs to restore/replay the prefix from that checkpoint, so actual replayed sessions include checkpoint distance plus the finite impact interval. Timings exclude checkpoint construction, ingestion, downstream validation/publication, persistence, and crash recovery.