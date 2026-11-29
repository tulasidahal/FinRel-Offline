import unittest,tempfile
from datetime import date, timedelta, datetime, timezone
import numpy as np
import pandas as pd
from finrel_shadow.engine import Engine,returns_from_rows
from finrel_shadow.reference import exhaustive_lag_scores
from finrel_shadow.store import publish,resume,select,load

class EngineTests(unittest.TestCase):
    def test_every_session_reference(self):
        rng=np.random.default_rng(41); data=rng.normal(0,.03,(100,5)); data[rng.random(data.shape)<.12]=np.nan
        symbols=list('ABCDE'); e=Engine(symbols,25,4,9)
        for k,row in enumerate(data):
            e.append(row); n,r=e.scores()
            ref=exhaustive_lag_scores(pd.DataFrame(data[:k+1],columns=symbols),25,4,9)
            for a in ref.itertuples():
                idx=(a.lag-1,symbols.index(a.source),symbols.index(a.target)); self.assertEqual(n[idx],a.n); np.testing.assert_allclose(r[idx],a.correlation,atol=1e-9,rtol=0,equal_nan=True)
            f=Engine(symbols,25,4,9).rebuild(data[:k+1]); np.testing.assert_array_equal(n,f.scores()[0]); np.testing.assert_allclose(r,f.scores()[1],atol=1e-9,rtol=0,equal_nan=True)
    def test_lag_direction(self):
        rng=np.random.default_rng(55); x=rng.normal(0,.02,150); y=np.r_[np.nan,np.nan,x[:-2]]+rng.normal(0,.001,150)
        e=Engine(['A','B'],120,4,40).rebuild(np.column_stack([x,y])); a=e.candidates(.7); self.assertEqual((a[0]['source'],a[0]['target'],a[0]['lag']),('A','B',2))
    def test_no_fill_duplicate(self):
        dates=[date(2026,1,1)+timedelta(days=i) for i in range(4)]; rows=[(dates[0],'A',100),(dates[2],'A',110),(dates[3],'A',121)]
        arr,missing=returns_from_rows(rows,dates,['A','B']); self.assertTrue(np.isnan(arr[:3,0]).all()); self.assertAlmostEqual(arr[3,0],np.log(1.1)); self.assertEqual(missing,5)
        with self.assertRaises(ValueError): returns_from_rows(rows+rows,dates,['A','B'])
    def test_checkpoint_revision_and_known_at(self):
        rng=np.random.default_rng(2); data=rng.normal(0,.02,(45,2)); ds=[date(2026,1,1)+timedelta(days=i) for i in range(45)]
        with tempfile.TemporaryDirectory() as p:
            cfg={'output_dir':p}; e=Engine(['A','B'],20,3,10).rebuild(data[:-1]); old=publish(cfg,ds[-2],{'kernel_signature':'a'},[],{},e,ds[-1-len(e.history):-1]); old_time=datetime.fromisoformat(load(old/'manifest.json')['recorded_at']); f=Engine(['A','B'],20,3,10); self.assertTrue(resume(cfg,ds[-2],f,data,ds,'a'))
            g=Engine(['A','B'],20,3,10).rebuild(data); np.testing.assert_allclose(f.scores()[1],g.scores()[1],atol=1e-9,rtol=0,equal_nan=True)
            data[-5,0]=.5; self.assertFalse(resume(cfg,ds[-2],f,data,ds,'a')); new=publish(cfg,ds[-2],{'kernel_signature':'a'},[],{}); self.assertEqual(select(cfg,ds[-2],old_time),old); self.assertEqual(select(cfg,ds[-2]),new)

if __name__=='__main__': unittest.main()
