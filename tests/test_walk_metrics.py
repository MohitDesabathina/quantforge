"""Independent ledger, chronology, and replay checks on synthetic runs."""
import json
import numpy as np
import pytest
from simulation import Config, CAPITAL, WINDOWS, backtest, prices, simulate, sharpe
from walk_metrics import bootstrap


def test_selection_prefix_and_training_boundary():
    c = Config(seed=99, bars=621, market="regime")
    opens, closes = prices(c)
    before = backtest(c, (opens, closes))
    for fold in before["folds"]:
        scores = []
        for w in WINDOWS:
            r = simulate(opens, closes, fold["trainStart"], [w]*250, c.fee, c.slip)[0]
            scores.append(sharpe(r))
        assert scores == [s["dailySharpe"] for s in fold["scores"]]
        assert fold["window"] == WINDOWS[int(np.argmax(scores))]
    closes[420:] *= 1.04
    opens[420:] *= 1.02
    after = backtest(c, (opens, closes))
    assert before["folds"][:2] == after["folds"][:2]
    assert before["foldMetrics"][0] == after["foldMetrics"][0]
    assert before["curve"][:101] == after["curve"][:101]
    assert before["foldMetrics"][-1]["bars"] == 1
    assert before["foldMetrics"][-1]["annualVol"] is None







