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








