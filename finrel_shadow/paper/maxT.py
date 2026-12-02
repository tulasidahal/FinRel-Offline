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


