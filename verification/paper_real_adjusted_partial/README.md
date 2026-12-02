# New real adjusted-price execution (not original paper measurements)

Executed against the supplied historical `livedata_adjusted` SQL export through 2026-11-13 (540,729 rows). The local runtime did not have the full unadjusted archive or a connection to Lagani Sutra's backend. No synthetic market data were used. The export has been parsed into canonical OHLCV rows; hashes authenticate the new capture only.

- Adjusted-raw maxT: 19,999 permutations, 1,900 finite hypotheses, 0 discoveries; observed maximum, q95 and minimum adjusted p match the submitted Table II.
- Adjusted market-residualized maxT: 19,999 permutations, 1,900 hypotheses, 0 discoveries; observed maximum matches, but q95 and minimum p differ (0.610704826 / 0.1413 versus 0.610775708 / 0.1430). This is a new reconstruction, not exact parity.
- A newly chosen eight-date publication schedule yielded 30,400 finite adjusted pair-lag/model/date versions. This confirms the feasibility of the count, not the identity of the original publication schedule or scores. No daywise rows were fabricated.
- One real correction position (one repetition) and one scaling configuration N=20, W=120, L=5 were executed as smoke checks. New timings are not comparable to original paper timings as exact reproductions.
- Full source reconciliation, original 32,300-version database, daywise maxT, all 600 new correction trials, all 15 new scaling runs, and the original 6.79M controlled fixture remain unverified in this run. Original evidence stays in `paper_artifact/`.

The residualized comparison and reconstructed schedule must remain visible in any public description. The two null-maxima CSVs are new aggregate distributions; they are not the original permutation files. No raw source rows or return panels are published here.
