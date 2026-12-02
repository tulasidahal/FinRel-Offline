#!/usr/bin/env python3
"""Single-step max-statistic phase-randomization test for a directed lag family.

The null independently circularly shifts each instrument's complete return
series. This preserves each series' observed circular autocorrelation and
marginal values while breaking relative phase alignment across instruments.
It also breaks contemporaneous cross-sectional dependence; therefore this is
an explicit phase-independence null, not a universal financial null. For raw
returns with strong common factors, run market-residualized returns as well.

For every null replicate, the maximum absolute correlation across every
ordered pair and lag is retained. The adjusted p-value for each observed test
is (1 + # null maxima >= |observed statistic|)/(B + 1). This is a single-step
maxT family-wise procedure under the joint phase-randomization null. Strong
FWER control under arbitrary alternatives is not claimed without subset
pivotality. No BH correction is applied to these already family-wise adjusted
p-values.
"""
from __future__ import annotations
import argparse, json, time
from pathlib import Path
import numpy as np
import pandas as pd


def _corr_matrix_at_lag(panel: np.ndarray, lag: int, min_obs: int) -> np.ndarray:
    """Pairwise-complete correlation matrix: panel[t-lag] vs panel[t]."""
    x = panel[:-lag, :]
    y = panel[lag:, :]
    mx = np.isfinite(x).astype(np.float64)
    my = np.isfinite(y).astype(np.float64)
    xx = np.nan_to_num(x, nan=0.0)
    yy = np.nan_to_num(y, nan=0.0)
    count = mx.T @ my
    sx = xx.T @ my
    sy = mx.T @ yy
    sxx = (xx * xx).T @ my
    syy = mx.T @ (yy * yy)
    sxy = xx.T @ yy
    num = count * sxy - sx * sy
    vx = count * sxx - sx * sx
    vy = count * syy - sy * sy
    den = np.sqrt(np.maximum(vx, 0.0) * np.maximum(vy, 0.0))
    with np.errstate(divide="ignore", invalid="ignore"):
        corr = num / den
    corr[(count < min_obs) | (den <= 1e-14)] = np.nan
    np.fill_diagonal(corr, np.nan)
    return corr


def observed_family(panel: np.ndarray, max_lag: int, min_obs: int):
    mats = [_corr_matrix_at_lag(panel, lag, min_obs) for lag in range(1, max_lag + 1)]
    return mats


def maxT_phase_test(panel: np.ndarray, symbols: list[str], *, max_lag: int = 5,
                    min_obs: int = 80, permutations: int = 9999,
                    seed: int = 20261123, progress_every: int = 1000):
    panel = np.asarray(panel, dtype=np.float64)
    if panel.ndim != 2 or panel.shape[1] != len(symbols):
        raise ValueError("panel must be [time, symbol] and match symbols")
    if len(set(symbols)) != len(symbols):
        raise ValueError("symbols must be unique")
    n_time, n_assets = panel.shape
    if n_time <= 2 * max_lag + min_obs:
        raise ValueError("panel too short for requested lag/min_obs")
    if permutations < 99:
        raise ValueError("use at least 99 permutations for a useful diagnostic")

    obs_mats = observed_family(panel, max_lag, min_obs)
    records = []
    for lag, mat in enumerate(obs_mats, start=1):
        for i, src in enumerate(symbols):
            for j, tgt in enumerate(symbols):
                if i != j and np.isfinite(mat[i, j]):
                    records.append((src, tgt, lag, int((np.isfinite(panel[:-lag, i]) & np.isfinite(panel[lag:, j])).sum()), float(mat[i, j])))
    if not records:
        raise ValueError("no valid pair-lag hypotheses")
    observed_abs = np.asarray([abs(r[4]) for r in records], dtype=np.float64)

    rng = np.random.default_rng(seed)
    maxima = np.empty(permutations, dtype=np.float64)
    # Keep each series' temporal structure but randomize its phase relative to
    # every other series. Use the complete cyclic group, including zero and all near-zero shifts, to preserve randomization-test exchangeability.
    # Sample uniformly from the full cyclic-shift group, including identity and
    # all nonzero shifts. Excluding near-zero shifts breaks group exchangeability
    # and can make randomization p-values anti-conservative.
    lo, hi = 0, n_time - 1
    start = time.perf_counter()
    for b in range(permutations):
        shifts = rng.integers(lo, hi + 1, size=n_assets)
        permuted = np.column_stack([np.roll(panel[:, j], int(shifts[j]))
                                    for j in range(n_assets)])
        mmax = 0.0
        for lag in range(1, max_lag + 1):
            cm = _corr_matrix_at_lag(permuted, lag, min_obs)
            if np.isfinite(cm).any():
                mmax = max(mmax, float(np.nanmax(np.abs(cm))))
        maxima[b] = mmax
        if progress_every and (b + 1) % progress_every == 0:
            print(f"permutations={b+1}/{permutations} elapsed={time.perf_counter()-start:.1f}s", flush=True)

    # Family-wise adjusted p-values using the joint maximum distribution.
    adj = (1.0 + (maxima[:, None] >= observed_abs[None, :]).sum(axis=0)) / (permutations + 1.0)
    out = pd.DataFrame(records, columns=["source", "target", "lag", "n", "correlation"])
    out["maxT_fwer_p"] = adj
    out["null_method"] = "full_group_independent_circular_phase_shifts; single_step_maxT"
    out["permutations"] = permutations
    summary = {
        "method": "single_step_maxT_phase_randomization",
        "null": "independent uniform circular shifts per instrument over the full cyclic group (including identity); preserves each series circular autocorrelation and marginal values, breaks cross-series relative phase and contemporaneous cross-sectional dependence",
        "interpretation": "FWER-adjusted under the specified joint phase-randomization null; strong control under arbitrary alternatives is not asserted",
        "n_dates": int(n_time), "n_assets": int(n_assets), "max_lag": int(max_lag),
        "family_size": int(len(out)), "permutations": int(permutations),
        "minimum_adjusted_p_resolution": float(1.0/(permutations+1)),
        "maxT_fwer_significant_0_05": int((out.maxT_fwer_p <= .05).sum()),
        "minimum_maxT_fwer_p": float(out.maxT_fwer_p.min()),
        "maximum_null_statistic_median": float(np.median(maxima)),
        "maximum_null_statistic_q95": float(np.quantile(maxima, .95)),
        "maximum_null_statistic_q99": float(np.quantile(maxima, .99)),
        "runtime_seconds": float(time.perf_counter()-start),
        "seed": int(seed),
    }
    return out, summary, maxima


def synthetic_power_check_with_edge(repetitions=20, permutations=999, seed=77331):
    rng = np.random.default_rng(seed)
    n, p = 120, 20
    detected = 0
    planted_p = []
    any_false = 0
    for rep in range(repetitions):
        eps = rng.normal(size=(n, p))
        panel = np.zeros((n, p), dtype=float)
        for t in range(1, n):
            panel[t] = .25 * panel[t-1] + eps[t]
        panel[2:, 1] += 0.90 * panel[:-2, 0]
        out, summary, _ = maxT_phase_test(panel, [f"S{i:02d}" for i in range(p)],
                                            max_lag=5, min_obs=80,
                                            permutations=permutations,
                                            seed=seed + rep, progress_every=0)
        hit = out[(out.source == "S00") & (out.target == "S01") & (out.lag == 2)]
        pv = float(hit.maxT_fwer_p.iloc[0])
        planted_p.append(pv)
        detected += int(pv <= .05)
        any_false += int(summary["maxT_fwer_significant_0_05"] > 1)
    return {"label": "SYNTHETIC_PLANTED_DEPENDENCY_ONLY", "n_assets": 20,
            "n_dates": 120, "planted_edge": "S00 -> S01, lag=2, coefficient=0.90",
            "repetitions": repetitions, "permutations_per_rep": permutations,
            "detections_at_fwer_0_05": detected, "empirical_power": detected/repetitions,
            "planted_adjusted_p_median": float(np.median(planted_p)),
            "planted_adjusted_p_values": planted_p,
            "replicates_with_more_than_one_significant_edge": any_false,
            "seed": seed}



def synthetic_null_check(repetitions=20, permutations=999, seed=88117):
    """Global-null sanity check: independent AR(1) instruments, no cross-links."""
    rng = np.random.default_rng(seed)
    n, p = 120, 20
    family_rejections = 0
    max_significant_counts = []
    min_adjusted = []
    for rep in range(repetitions):
        eps = rng.normal(size=(n, p))
        panel = np.zeros((n, p), dtype=float)
        for t in range(1, n):
            panel[t] = .25 * panel[t-1] + eps[t]
        out, summary, _ = maxT_phase_test(panel, [f"S{i:02d}" for i in range(p)],
                                            max_lag=5, min_obs=80,
                                            permutations=permutations,
                                            seed=seed + rep, progress_every=0)
        count = int(summary["maxT_fwer_significant_0_05"])
        max_significant_counts.append(count)
        family_rejections += int(count > 0)
        min_adjusted.append(float(out.maxT_fwer_p.min()))
    return {"label": "SYNTHETIC_GLOBAL_NULL_ONLY", "n_assets": 20, "n_dates": 120,
            "repetitions": repetitions, "permutations_per_rep": permutations,
            "replicates_with_any_fwer_rejection": family_rejections,
            "empirical_familywise_rejection_rate": family_rejections/repetitions,
            "significant_hypothesis_counts": max_significant_counts,
            "minimum_adjusted_p_median": float(np.median(min_adjusted)),
            "seed": seed}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", type=Path, required=True, help="CSV with date column and one column per instrument")
    ap.add_argument("--date-column", default="observed_price_date")
    ap.add_argument("--window", type=int, default=120)
    ap.add_argument("--max-lag", type=int, default=5)
    ap.add_argument("--min-obs", type=int, default=80)
    ap.add_argument("--permutations", type=int, default=9999)
    ap.add_argument("--seed", type=int, default=20261123)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--synthetic-reps", type=int, default=20)
    ap.add_argument("--synthetic-permutations", type=int, default=999)
    ap.add_argument("--synthetic-null-reps", type=int, default=20)
    args = ap.parse_args()
    frame = pd.read_csv(args.input)
    if args.date_column in frame:
        frame = frame.drop(columns=[args.date_column])
    frame = frame.tail(args.window)
    symbols = list(frame.columns)
    panel = frame.to_numpy(dtype=float)
    results, summary, maxima = maxT_phase_test(panel, symbols, max_lag=args.max_lag,
                                                min_obs=args.min_obs,
                                                permutations=args.permutations,
                                                seed=args.seed)
    args.out.mkdir(parents=True, exist_ok=True)
    results.to_csv(args.out / "maxT_real_candidates.csv", index=False)
    (args.out / "maxT_real_summary.json").write_text(json.dumps(summary, indent=2))
    pd.DataFrame({"max_abs_correlation": maxima}).to_csv(args.out / "maxT_null_maxima.csv", index=False)
    synth = synthetic_power_check_with_edge(args.synthetic_reps,
                                             args.synthetic_permutations,
                                             args.seed + 1000)
    (args.out / "maxT_synthetic_power.json").write_text(json.dumps(synth, indent=2))
    nullcheck = synthetic_null_check(args.synthetic_null_reps, args.synthetic_permutations, args.seed + 2000)
    (args.out / "maxT_synthetic_null.json").write_text(json.dumps(nullcheck, indent=2))
    print("REAL DATA SUMMARY")
    print(json.dumps(summary, indent=2))
    print("SYNTHETIC POWER CHECK")
    print(json.dumps(synth, indent=2))
    print("SYNTHETIC GLOBAL-NULL CHECK")
    print(json.dumps(nullcheck, indent=2))

if __name__ == "__main__":
    main()