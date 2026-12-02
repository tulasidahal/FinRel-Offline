"""Bounded-window correction replay for the current rolling score state.

A corrected observation at session d can affect a lagged pair contribution only
when it is the source observation (target session d+lag) or the target
observation (target session d). To rebuild the current W-target-session score
state at final session T, retain target sessions [T-W+1,T] and their maximum-L
source context. Therefore replay starts at max(0,T-W+1-L), not at d.
"""
from __future__ import annotations
from typing import Mapping, Sequence
import numpy as np
import pandas as pd
from .core import RollingLeadLagMiner


def bounded_window_scores(
    rows: Sequence[Mapping[str, float]],
    *,
    symbols: list[str],
    window: int,
    max_lag: int,
    min_obs: int,
    correction_session_idx: int,
    correction_symbol: str,
    corrected_value: float,
) -> tuple[pd.DataFrame, int, int]:
    """Return final scores after a correction by rebuilding only the dependency tail.

    Returns (scores, replayed_session_count, absolute_start_index).
    This computes the *current* rolling score state. It is not a historical
    materialization of every intermediate score snapshot.
    """
    if not rows:
        raise ValueError("rows cannot be empty")
    if not 0 <= correction_session_idx < len(rows):
        raise IndexError("Invalid session index")
    if correction_symbol not in symbols:
        raise ValueError("Unknown symbol")
    corrected=[dict(row) for row in rows]
    corrected[correction_session_idx][correction_symbol]=float(corrected_value)

    final_idx=len(corrected)-1
    first_target=max(0, final_idx-window+1)
    start=max(0, first_target-max_lag)
    miner=RollingLeadLagMiner(symbols,window,max_lag,min_obs)
    for row in corrected[start:]:
        miner.update_fast(row)
    return miner.current_scores(), len(corrected)-start, start


def full_recompute_scores(rows, *, symbols, window, max_lag, min_obs,
                          correction_session_idx, correction_symbol, corrected_value):
    corrected=[dict(row) for row in rows]
    corrected[correction_session_idx][correction_symbol]=float(corrected_value)
    miner=RollingLeadLagMiner(symbols,window,max_lag,min_obs)
    for row in corrected:
        miner.update_fast(row)
    return miner.current_scores(),len(corrected),0


def score_frames_equal(left:pd.DataFrame,right:pd.DataFrame,atol=2e-10,rtol=2e-10):
    a=left.sort_values(["source","target","lag"]).reset_index(drop=True)
    b=right.sort_values(["source","target","lag"]).reset_index(drop=True)
    return (
        a[["source","target","lag","n"]].equals(b[["source","target","lag","n"]])
        and np.allclose(a["correlation"],b["correlation"],atol=atol,rtol=rtol,equal_nan=True)
    )


def replay_correction_from_checkpoint(
    checkpointed_miner,
    *,
    correction_session_idx:int,
    correction_symbol:str,
    corrected_value:float,
    stop_session_idx:int,
    capture_affected_snapshots:bool=False,
    capture_until_session_idx:int|None=None,
):
    """Replay from the latest checkpoint before d, stopping at d+W+L-1.

    The captured snapshots cover every rolling score state that can be affected
    by a one-cell correction at d. A source value at d contributes at target
    d+lag; a target value contributes at target d. The last possible affected
    target is d+W+L-1 for a W-target-session window and maximum lag L.
    """
    if not 0 <= correction_session_idx < len(checkpointed_miner.raw_rows):
        raise IndexError("Invalid session index")
    if correction_symbol not in checkpointed_miner.symbols:
        raise ValueError("Unknown symbol")
    final_idx=len(checkpointed_miner.raw_rows)-1
    if not correction_session_idx <= stop_session_idx <= final_idx:
        raise ValueError("stop_session_idx must be in [correction_session_idx, final]")
    checkpointed_miner.raw_rows[correction_session_idx][correction_symbol]=float(corrected_value)
    base_idx=max(i for i in checkpointed_miner.checkpoints if i<correction_session_idx)
    checkpointed_miner._restore(checkpointed_miner.checkpoints[base_idx])
    checkpointed_miner.miner.revision += 1
    snapshots={}
    replayed=0
    capture_end=stop_session_idx if capture_until_session_idx is None else capture_until_session_idx
    for idx in range(base_idx+1,stop_session_idx+1):
        checkpointed_miner.miner.update_fast(checkpointed_miner.raw_rows[idx])
        replayed+=1
        if capture_affected_snapshots and correction_session_idx<=idx<=capture_end:
            snapshots[idx]=checkpointed_miner.current_scores()
    checkpointed_miner.replay_sessions_last=replayed
    return snapshots,replayed,base_idx