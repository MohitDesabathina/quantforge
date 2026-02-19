"""Walk-forward diagnostics for synthetic paths, conditional on observed window choices.

The simulated account holds yesterday's shares through the overnight gap. Trades
at today's opening auction change the position for the open-to-close interval.
These two marks, less commission and adverse price movement, must equal the
change in account equity. Each fold starts at the preceding equity mark and
resets its own drawdown peak. Holdings carry across folds without liquidation.

Uncertainty uses circular 10-bar blocks of observed out-of-sample log returns.
A final short block keeps each of the 512 paths exactly the observed length.
Quantiles describe these resampled paths, without reselecting strategies.
"""
from math import fsum, isclose, sqrt

import numpy as np

CAVEATS = [
    "All observations are synthetic. Final holdings are marked at the last close without liquidation.",
    "Bootstrap percentiles condition on the realized strategy and assume local dependence within blocks. "
    "They exclude selection uncertainty and cannot forecast future returns.",
    "Cost scenarios keep selected windows fixed and resize whole lots at each simulated fill.",
    "Trial-adjusted Sharpe is exploratory. The five overlapping rules are correlated and the adjustment "
    "does not model repeated rolling selection.",
]


def bootstrap(returns, seed, block=10, draws=512):
    rng = np.random.Generator(np.random.PCG64(seed))
    n = len(returns)
    full, tail = divmod(n, block)
    # Prefix sums allow a block to cross the sample boundary without stitching paths in Python.
    logs = np.log1p(returns)
    prefix = np.r_[0., np.cumsum(np.r_[logs, logs[:block]])]
    starts = rng.integers(0, n, size=(draws, full))
    path = (prefix[starts + block] - prefix[starts]).sum(axis=1)
    if tail:
        last = rng.integers(0, n, size=draws)
        path += prefix[last + tail] - prefix[last]
    cumulative = np.expm1(path)
    low, median, high = np.percentile(cumulative, [2.5, 50, 97.5])
    return dict(seed=seed, block=block, draws=draws,
                netStandardError=float(np.std(cumulative, ddof=1)),
                standardErrorLabel="Bootstrap standard error of cumulative net return (sample SD across resampled paths)",
                low=float(low), median=float(median), high=float(high))


def drawdown(curve):
    return float(np.min(curve / np.maximum.accumulate(curve) - 1))


def diagnostics(opens, closes, start, returns, curve, fills, folds, shares):
    curve = np.asarray(curve)
    n = len(returns)
    changes = np.zeros(n, dtype=np.int64)
    commissions, slippage, traded = np.zeros((3, n))
    for fill in fills:
        i = fill["day"] - start
        changes[i] = fill["qty"]
        commissions[i] = fill["commission"]
        slippage[i] = fill["slippage"]
        traded[i] = abs(changes[i]) * fill["price"]
    position = changes.cumsum()
    overnight = (position - changes) * (opens[start:] - closes[start-1:-1])
    intraday = position * (closes[start:] - opens[start:])
    marks = overnight + intraday
    daily = marks - commissions - slippage
    # Equity is stored in floating point, so allow sub-cent representation noise only.
    if position[-1] != shares or np.any(position < 0) or not np.allclose(
            daily, np.diff(curve), rtol=0., atol=1e-7):
        raise ArithmeticError("Fill ledger failed daily reconciliation")

    def metrics(lo, hi):
        segment = slice(lo, hi)
        r = returns[segment]
        sd = float(np.std(r, ddof=1)) if len(r) > 1 else None
        opening, closing = float(curve[lo]), float(curve[hi])
        pnl = closing - opening
        commission = float(commissions[segment].sum())
        slip = float(slippage[segment].sum())
        market = float(marks[segment].sum())
        if not isclose(market - commission - slip, pnl, rel_tol=0., abs_tol=1e-6):
            raise ArithmeticError("Segment failed reconciliation")
        return dict(bars=len(r), opening=opening, closing=closing, pnl=pnl, net=closing / opening - 1,
                    drawdown=drawdown(curve[lo:hi+1]), annualVol=sd * sqrt(252) if sd is not None else None,
                    annualSharpe=float(r.mean()) / sd * sqrt(252) if sd and sd > 1e-12 else None,
                    trades=int(np.count_nonzero(changes[segment])), commission=commission,
                    slippage=slip, cost=commission+slip, marketPnl=market, reconciled=True,
                    turnover=float(traded[segment].sum() / opening),
                    exposure=float(np.mean(position[segment] > 0)), winRate=float(np.mean(r > 0)))

    aggregate = metrics(0, n)
    parts = [metrics(f["testStart"] - start, f["testEnd"] - start + 1) for f in folds]
    for key in ("bars", "trades", "pnl", "cost", "marketPnl"):
        if not isclose(fsum(part[key] for part in parts), aggregate[key], rel_tol=0., abs_tol=1e-6):
            raise ArithmeticError("Fold totals failed reconciliation")
    return aggregate, parts

