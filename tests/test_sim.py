import json,os,sqlite3,time,uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import numpy as np
import pytest
from simulation import Config,backtest,deflated,prices,simulate,sharpe
from registry import Registry

def registry():
    return Registry(Path(".runtime")/(uuid.uuid4().hex+".sqlite"))

def test_open_and_costs():
    opens=np.array([90.,98.,110.,108.])
    closes=np.array([90.,100.,99.,100.])
    _,curve,fills,shares=simulate(opens,closes,2,[1,1],10,20,True)
    assert [x["day"] for x in fills]==[2,3]
    assert fills[0]["price"]==pytest.approx(110*1.002)
    assert fills[1]["price"]==pytest.approx(108*.998)
    assert shares==0 and curve[-1]==pytest.approx(100000+fills[0]["qty"]*(108*.998*.999-110*1.002*1.001))

def test_prefix():
    c=Config()
    a,b=prices(c)
    before=backtest(c,(a,b))
    b[515:]*=1.2
    after=backtest(c,(a,b))
    assert before["curve"][:196]==after["curve"][:196]
    assert [f for f in before["fills"] if f["day"]<=515]==[f for f in after["fills"] if f["day"]<=515]
    assert before["folds"][:2]==after["folds"][:2]
    assert all(f["trainEnd"]+1==f["testStart"] for f in after["folds"])

def test_stats():
    assert sharpe(np.ones(5)) is None
    assert deflated(np.ones(10),[.1,.2]) is None
    series=np.array([.01,-.01]*100)
    assert deflated(series,[-.2,.2])<deflated(series,[0.,0.])==.5

def test_replay():
    c=Config(bars=500,market="regime")
    reg=registry()
    out=reg.run(c)
    assert Registry(reg.path).get(out["id"])==out
    assert out["curve"]==backtest(c)["curve"]
    assert all(f["signal"]+1==f["day"] and f["cash"]>=-1e-8 for f in out["fills"])

def test_duplicate():
    reg=registry()
    with ThreadPoolExecutor(4) as pool:
        keys=[x["id"] for x in pool.map(reg.run,[Config()]*6)]
    assert len(set(keys))==len(reg.recent())==1

def test_integrity():
    reg=registry()
    row=reg.run(Config())
    with closing(reg.connect()) as db,db:
        db.execute("UPDATE runs SET result='{}'")
    with pytest.raises(sqlite3.DatabaseError):
        reg.get(row["id"])

def test_lock():
    reg=registry()
    with closing(reg.connect()) as db:
        db.execute("BEGIN IMMEDIATE")
        with pytest.raises(sqlite3.OperationalError,match="locked"):
            reg.run(Config())
        db.rollback()
    assert reg.recent()==[]
    assert reg.run(Config())["net"]<10

@pytest.mark.skipif(os.getenv("QUANTFORGE_SUITE")!="full",reason="full only")
def test_noise():
    raw=[]
    for seed in range(200):
        start=time.perf_counter_ns()
        out=backtest(Config(seed=seed,fee=0,slip=0))
        raw.append([seed,out["net"],time.perf_counter_ns()-start])
    _,net,ns=np.array(raw).T
    radius=1.96*net.std(ddof=1)/np.sqrt(len(net))
    result=dict(mean=net.mean(),low=net.mean()-radius,high=net.mean()+radius,
                ms=np.percentile(ns/1e6,[50,95,99]).tolist(),observations=raw)
    (Path(".runtime")/"noise.json").write_text(json.dumps(result,indent=2))
    assert result["low"]<=0<=result["high"]

