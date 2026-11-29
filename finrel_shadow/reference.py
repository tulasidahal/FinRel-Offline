"""Reference exact rolling Pearson correlation maintenance for positive integer lags.

This module implements a verifiable research baseline only. Correlation estimates
are exploratory associations, NOT statistical evidence, causality or trading signals.
"""
from __future__ import annotations

from dataclasses import dataclass
from itertools import permutations
from typing import Mapping
import numpy as np
import pandas as pd


def _finite(value: float) -> bool:
    return bool(np.isfinite(value))


def _correlation(stat: np.ndarray, min_obs: int) -> float:
    n, sx, sy, sxx, syy, sxy = stat
    if n < min_obs:
        return float('nan')
    den_x = n * sxx - sx * sx
    den_y = n * syy - sy * sy
    if den_x <= 1e-12 or den_y <= 1e-12:
        return float('nan')
    numerator = n * sxy - sx * sy
    return float(np.clip(numerator / np.sqrt(den_x * den_y), -1.0, 1.0))


@dataclass(frozen=True)
class LagScore:
    source: str
    target: str
    lag: int
    n: int
    correlation: float


class RollingLeadLagMiner:
    """Maintains full directed ordered pair-by-lag stats, O(N^2 L) per session.

    Positions represent EXCHANGE SESSIONS (not calendar days). Missing input
    values remain NaN; matched-pair deletion/addition respects these masks.
    The demo keeps all raw rows in memory to permit simple correction replay.
    """

    def __init__(self, symbols: list[str], window: int = 60,
                 max_lag: int = 3, min_obs: int = 20):
        if len(set(symbols)) != len(symbols) or len(symbols) < 2:
            raise ValueError('Require at least two distinct symbols')
        if window < 3 or max_lag < 1 or min_obs < 3 or min_obs > window:
            raise ValueError('Require window >=3, lag >=1, and 3 <= min_obs <= window')
        self.symbols = tuple(symbols)
        self.window = window
        self.max_lag = max_lag
        self.min_obs = min_obs
        self.history: list[dict[str, float]] = []
        self.stats = {(i, j, lag): np.zeros(6, dtype=np.float64)
                      for i, j in permutations(self.symbols, 2)
                      for lag in range(1, max_lag + 1)}
        self.revision = 0

    def _point(self, idx: int, symbol: str) -> float:
        if idx < 0 or idx >= len(self.history):
            return float('nan')
        return self.history[idx][symbol]

    def _update_stat(self, key: tuple[str, str, int], s: int,
                     sign: int) -> None:
        source, target, lag = key
        x = self._point(s - lag, source)
        y = self._point(s, target)
        if not (_finite(x) and _finite(y)):
            return
        self.stats[key] += sign * np.array([1., x, y, x*x, y*y, x*y])

    def update(self, values: Mapping[str, float]) -> pd.DataFrame:
        unexpected = set(values).difference(self.symbols)
        if unexpected:
            raise ValueError(f'Unknown symbols: {unexpected}')
        self.history.append({s: float(values.get(s, np.nan)) for s in self.symbols})
        t = len(self.history) - 1
        for key in self.stats:
            expired = t - self.window
            if expired >= 0:
                self._update_stat(key, expired, -1)
            self._update_stat(key, t, +1)
        return self.current_scores()

    def current_scores(self) -> pd.DataFrame:
        rows = [LagScore(i, j, lag, int(round(a[0])),
                         _correlation(a, self.min_obs)).__dict__
                for (i, j, lag), a in self.stats.items()]
        return pd.DataFrame(rows)

    def correct_and_replay(self, session_idx: int, symbol: str,
                           value: float) -> pd.DataFrame:
        """Correct history and RECOMPUTE from origin for MVP correctness.

        Deliberately not a checkpoint-based optimized replay algorithm.
        """
        if not (0 <= session_idx < len(self.history)):
            raise IndexError('Invalid session index')
        if symbol not in self.symbols:
            raise ValueError('Unknown symbol')
        source_rows = [x.copy() for x in self.history]
        source_rows[session_idx][symbol] = float(value)
        self.history = []
        for stat in self.stats.values():
            stat[:] = 0.0
        self.revision += 1
        for row in source_rows:
            self.update(row)
        return self.current_scores()


def exhaustive_lag_scores(returns: pd.DataFrame, window: int,
                          max_lag: int, min_obs: int = 20) -> pd.DataFrame:
    """Independent full-window reference using aligned target-session pairs."""
    if returns.empty:
        raise ValueError('Dataframe cannot be empty')
    symbols = list(returns.columns)
    data = returns.to_numpy(dtype=float)
    t = len(returns) - 1
    rows = []
    for src_idx, src in enumerate(symbols):
        for tgt_idx, tgt in enumerate(symbols):
            if src == tgt:
                continue
            for lag in range(1, max_lag + 1):
                pairs = []
                for s in range(max(0, t - window + 1), t + 1):
                    if s - lag < 0:
                        continue
                    x, y = data[s-lag, src_idx], data[s, tgt_idx]
                    if _finite(x) and _finite(y):
                        pairs.append((x, y))
                stat = np.zeros(6, dtype=float)
                if pairs:
                    z = np.asarray(pairs, dtype=float)
                    x, y = z[:, 0], z[:, 1]
                    stat = np.asarray([len(z), x.sum(), y.sum(),
                                       (x*x).sum(), (y*y).sum(), (x*y).sum()],
                                      dtype=float)
                rows.append(LagScore(src, tgt, lag, int(stat[0]),
                                     _correlation(stat, min_obs)).__dict__)
    return pd.DataFrame(rows)
