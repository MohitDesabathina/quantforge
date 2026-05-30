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


@pytest.mark.parametrize("fee,slip", [(0., 0.), (100., 100.), (3.5, 8.25)])
def test_reconstruct_cash_and_positions_independently(fee, slip):
    c = Config(seed=7, bars=1001, fee=fee, slip=slip)
    opens, closes = prices(c)
    out = backtest(c)
    cash, shares = CAPITAL, 0
    curve = [cash]
    for fold, part in zip(out["folds"], out["foldMetrics"], strict=True):
        assert part["opening"] == pytest.approx(curve[-1])
        for day in range(fold["testStart"], fold["testEnd"]+1):
            buy = closes[day-1] > closes[day-1-fold["window"]]
            if buy and not shares:
                cost = opens[day]*(1+slip/10000)*(1+fee/10000)
                shares = int(cash/cost)
                cash -= shares*cost
            elif shares and not buy:
                cash += shares*opens[day]*(1-slip/10000)*(1-fee/10000)
                shares = 0
            curve.append(cash+shares*closes[day])
        assert part["closing"] == pytest.approx(curve[-1])
        assert part["marketPnl"] - part["cost"] == pytest.approx(part["pnl"], abs=1e-7)
    np.testing.assert_allclose(out["curve"], curve, rtol=0, atol=1e-7)
    assert shares == out["shares"]
    assert sum(part["cost"] for part in out["foldMetrics"]) == pytest.approx(out["cost"])
    assert out["sensitivity"][0]["cost"] == 0
    assert out["sensitivity"][1]["net"] == out["net"]
    assert out["sensitivity"][1]["cost"] == out["cost"]
    json.dumps(out, allow_nan=False)


def test_flat_returns_and_affordability():
    bars = np.ones(500)
    result = backtest(Config(bars=500), (bars, bars))
    assert all(fold["fallback"] and fold["window"] == 5 for fold in result["folds"])
    assert result["annualSharpe"] is None and result["bootstrap"]["high"] == 0
    _, _, trades, _ = simulate([1., 2., CAPITAL+1, 4.], [1., 2., 3., 4.], 2, [1, 1], 0., 0., True)
    assert [t["day"] for t in trades] == [3]


def test_bootstrap_replay_matches_direct_circular_sampling():
    series = np.linspace(-0.015, 0.013, 23)
    rng = np.random.Generator(np.random.PCG64(9))
    starts = rng.integers(0, 23, size=(512, 2))
    last = rng.integers(0, 23, size=512)
    paths = []
    for (a, b), tail in zip(starts, last, strict=True):
        ids = np.r_[a:a+10, b:b+10, tail:tail+3] % 23
        paths.append(np.prod(1+series[ids])-1)
    stats = bootstrap(series, 9)
    assert stats == bootstrap(series, 9)
    assert stats["netStandardError"] == pytest.approx(np.std(paths, ddof=1))
    assert stats["netStandardError"] == bootstrap(series, 9)["netStandardError"]
    assert [stats[k] for k in ("low", "median", "high")] == pytest.approx(np.percentile(paths, [2.5, 50, 97.5]))

