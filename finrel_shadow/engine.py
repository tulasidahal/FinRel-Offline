"""Vectorized sufficient statistics, same target-session convention as reference.py."""
import numpy as np
import pandas as pd


def returns_from_rows(rows, sessions, symbols):
    df = pd.DataFrame(rows, columns=['date','symbol','close'])
    if df.duplicated(['date','symbol']).any():
        raise ValueError('Duplicate price keys; resolve source revisions before mining')
    close = df.pivot(index='date', columns='symbol', values='close').reindex(index=sessions, columns=symbols).astype(float)
    close = close.where(np.isfinite(close) & (close > 0))
    return np.log(close).diff().to_numpy(), int(close.isna().sum().sum())


def cross(x, y):
    mx, my = np.isfinite(x), np.isfinite(y)
    x, y = np.where(mx,x,0.), np.where(my,y,0.)
    a, b = mx.astype(float), my.astype(float)
    return np.stack([np.outer(a,b),np.outer(x,b),np.outer(a,y),np.outer(x*x,b),np.outer(a,y*y),np.outer(x,y)])


class Engine:
    def __init__(self, symbols, window=60, lag=3, min_obs=20):
        if len(symbols)<2 or len(set(symbols))!=len(symbols) or not 3<=min_obs<=window or lag<1:
            raise ValueError('Invalid universe/window/lag/min_obs')
        self.symbols = list(symbols); self.w=window; self.l=lag; self.min_obs=min_obs
        self.stats=np.zeros((lag,6,len(symbols),len(symbols)))
        self.history=np.empty((0,len(symbols)))

    def rebuild(self, rows):
        self.history=np.asarray(rows,dtype=float)[-(self.w+self.l):].copy()
        if self.history.ndim!=2 or self.history.shape[1]!=len(self.symbols):
            raise ValueError('Invalid return matrix')
        self.stats.fill(0)
        t=len(self.history)
        for lag in range(1,self.l+1):
            start=max(lag,t-self.w)
            if start>=t: continue
            x,y=self.history[start-lag:t-lag],self.history[start:t]
            a,b=np.isfinite(x).astype(float),np.isfinite(y).astype(float)
            x,y=np.where(a,x,0.),np.where(b,y,0.)
            self.stats[lag-1]=np.stack([a.T@b,x.T@b,a.T@y,(x*x).T@b,a.T@(y*y),x.T@y])
        return self

    def append(self,row):
        row=np.asarray(row,dtype=float)
        if row.shape!=(len(self.symbols),): raise ValueError('Invalid row')
        h=self.history; t=len(h)
        for lag in range(1,self.l+1):
            expired=t-self.w
            if expired>=lag: self.stats[lag-1]-=cross(h[expired-lag],h[expired])
            if t>=lag: self.stats[lag-1]+=cross(h[t-lag],row)
        self.history=np.concatenate([h,row[None,:]])[-(self.w+self.l):]
        return self

    def scores(self):
        n,sx,sy,sxx,syy,sxy=np.moveaxis(self.stats,1,0)
        dx=n*sxx-sx*sx; dy=n*syy-sy*sy
        valid=(n>=self.min_obs)&(dx>1e-12)&(dy>1e-12)
        r=np.full(n.shape,np.nan)
        np.divide(n*sxy-sx*sy,np.sqrt(np.maximum(dx,0)*np.maximum(dy,0)),out=r,where=valid)
        return n.round().astype(int),np.clip(r,-1,1)

    def candidates(self, threshold):
        n,r=self.scores(); best={}
        for k,i,j in np.argwhere(np.isfinite(r)&(np.abs(r)>=threshold)):
            if i==j: continue
            key=(int(i),int(j)); v=float(r[k,i,j]); old=best.get(key)
            if old is None or abs(v)>abs(old['correlation']):
                best[key]={'source':self.symbols[i],'target':self.symbols[j],'lag':int(k+1),'n':int(n[k,i,j]),'correlation':v,'status':'unvalidated_candidate'}
        return sorted(best.values(),key=lambda x:(-abs(x['correlation']),x['source'],x['target'],x['lag']))
