"""Numba-compiled six-sum rolling lead-lag state for scalability experiments.

The state layout is (lag, source_asset, target_asset, six sufficient statistics).
It is semantically equivalent to RollingLeadLagMiner but avoids Python objects
per directed pair/lag and large temporary pair-by-stat arrays on every update.
"""
from __future__ import annotations
import numpy as np
from numba import njit


@njit(cache=True)
def _update_six_sums(stats, history, t, window):
    n_assets=history.shape[1]
    max_lag=stats.shape[0]
    expired=t-window
    for lag_idx in range(max_lag):
        lag=lag_idx+1
        source_t=t-lag
        old_source_t=expired-lag
        for i in range(n_assets):
            x=np.nan
            x_old=np.nan
            if source_t>=0:
                x=history[source_t,i]
            if old_source_t>=0:
                x_old=history[old_source_t,i]
            x_ok=np.isfinite(x)
            x_old_ok=np.isfinite(x_old)
            for j in range(n_assets):
                if i==j:
                    continue
                y=history[t,j]
                if x_ok and np.isfinite(y):
                    st=stats[lag_idx,i,j]
                    st[0]+=1.0
                    st[1]+=x
                    st[2]+=y
                    st[3]+=x*x
                    st[4]+=y*y
                    st[5]+=x*y
                if expired>=0 and x_old_ok:
                    y_old=history[expired,j]
                    if np.isfinite(y_old):
                        st=stats[lag_idx,i,j]
                        st[0]-=1.0
                        st[1]-=x_old
                        st[2]-=y_old
                        st[3]-=x_old*x_old
                        st[4]-=y_old*y_old
                        st[5]-=x_old*y_old


class NumbaRollingLeadLagMiner:
    """Preallocated online six-sum miner; one row is appended per session."""
    def __init__(self,symbols:list[str],capacity:int,window:int=120,
                 max_lag:int=5,min_obs:int=80):
        if len(set(symbols))!=len(symbols) or len(symbols)<2:
            raise ValueError("Require at least two distinct symbols")
        if capacity<1 or window<3 or max_lag<1 or min_obs<3 or min_obs>window:
            raise ValueError("Invalid capacity/window/lag/min_obs")
        self.symbols=tuple(symbols)
        self.window=int(window); self.max_lag=int(max_lag); self.min_obs=int(min_obs)
        self.history=np.full((capacity,len(symbols)),np.nan,dtype=np.float64)
        self.stats=np.zeros((max_lag,len(symbols),len(symbols),6),dtype=np.float64)
        self.n_sessions=0

    def update_array(self,values):
        if self.n_sessions>=len(self.history):
            raise IndexError("Preallocated history capacity exceeded")
        row=np.asarray(values,dtype=np.float64)
        if row.shape!=(len(self.symbols),):
            raise ValueError("Input row width does not match symbol universe")
        self.history[self.n_sessions]=row
        _update_six_sums(self.stats,self.history,self.n_sessions,self.window)
        self.n_sessions+=1

    def current_arrays(self):
        st=self.stats
        n=np.rint(st[:,:,:,0]).astype(np.int32)
        sx,sy,sxx,syy,sxy=(st[:,:,:,i] for i in range(1,6))
        dx=n*sxx-sx*sx
        dy=n*syy-sy*sy
        den=np.sqrt(np.maximum(dx,0.0)*np.maximum(dy,0.0))
        with np.errstate(divide="ignore",invalid="ignore"):
            corr=(n*sxy-sx*sy)/den
        corr=np.clip(corr,-1.0,1.0)
        corr[(n<self.min_obs)|(den<=1e-12)]=np.nan
        for lag_idx in range(self.max_lag):
            np.fill_diagonal(corr[lag_idx],np.nan)
        return n,corr


def warmup_numba_kernel():
    """Compile the Numba specialization before timed benchmark runs."""
    symbols=3
    history=np.full((8,symbols),np.nan,dtype=np.float64)
    stats=np.zeros((2,symbols,symbols,6),dtype=np.float64)
    history[0]=np.array([0.1,0.2,0.3])
    _update_six_sums(stats,history,0,4)
    return True