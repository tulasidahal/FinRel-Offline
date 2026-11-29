"""Live database access intentionally unavailable."""
def unavailable(*a,**kw): raise RuntimeError("Use replay.py; database access disabled")
prices=trade_context=fundamentals=preflight=unavailable
