# Publish FinRel-Offline

This combined ZIP includes real captured OHLCV data for direct local execution. The original capture manifest says PRIVATE until separately authorized. Do not publish those records without confirmed redistribution rights. MIT applies to software only.

Run `python reproduce.py --mode verify` and review the files before committing. Copy the tree into your existing Git checkout, preserving `.git/`. The data directory is ignored by default as a safety measure. To publish a directly executable GitHub checkout **only after authorization**, explicitly stage the three capture files:

```sh
git add .
git add -f data/finrel_paper_capture/adjusted.csv.gz data/finrel_paper_capture/raw.csv.gz data/finrel_paper_capture/manifest.json
git status --short
git diff --cached --stat
```

Review and commit/push yourself. Without this authorization, publish only code and aggregate evidence, and distribute the combined ZIP privately to authorized recipients. Keep generated runs, environments, live server code, and other private artifacts out of Git. The submitted PDF and recorded evidence must remain unchanged. `verify_public_scope.py` is the code-only release check and intentionally fails for this combined tree because real source data are included.
