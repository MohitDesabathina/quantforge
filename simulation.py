"""Synthetic daily bars. Signals can read through the previous close only."""
from math import sqrt
from statistics import NormalDist
from typing import Literal
import numpy as np
from pydantic import BaseModel, ConfigDict, Field

from walk_metrics import CAVEATS, bootstrap, diagnostics, drawdown

VERSION = "2.0"
WINDOWS = (5, 10, 20, 40, 60)
CAPITAL = 100000.0

class Config(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    seed: int = Field(ge=0, le=2147483647, default=42)
    bars: int = Field(ge=500, le=5000, default=1000)
    market: Literal["noise","regime"] = "noise"
    fee: float = Field(ge=0, le=100, default=2)
    slip: float = Field(ge=0, le=100, default=3)

def prices(c):
    rng = np.random.Generator(np.random.PCG64(c.seed))
    gap = rng.normal(0,.004,c.bars)
    move = rng.normal(0,.012,c.bars)
    if c.market=="regime":
        for i in range(1,len(move)):
            move[i] += (.25 if i//150%2==0 else -.2)*move[i-1]
    close = 100*np.cumprod((1+gap)*(1+move))
    return np.r_[100.,close[:-1]]*(1+gap), close

def sharpe(returns):
    if len(returns)<2:
        return None
    sd = np.std(returns,ddof=1)
    return float(np.mean(returns)/sd) if sd>1e-12 else None

def deflated(returns,trials):
    sr = sharpe(returns)
    if sr is None or len(trials)<2 or any(t is None for t in trials):
        return None
    normal = NormalDist()
    n = len(trials)
    gamma = .5772156649015329
    threshold = np.std(trials,ddof=1)*((1-gamma)*normal.inv_cdf(1-1/n)+gamma*normal.inv_cdf(1-1/(n*np.e)))
    z = (returns-np.mean(returns))/np.std(returns)
    variance = 1-np.mean(z**3)*sr+(np.mean(z**4)-1)*sr**2/4
    if variance<=0:
        return None
    return normal.cdf((sr-threshold)*sqrt((len(returns)-1)/variance))

def _execute(opens, closes, start, signal, fee, slip, record=False):
    """Only position transitions need sequential cash accounting."""
    n = len(signal)
    cash, shares = CAPITAL, 0
    fills = []
    cash_delta = np.zeros(n)
    share_delta = np.zeros(n, dtype=np.int64)
    changes = np.flatnonzero(np.diff(signal, prepend=False)).tolist()
    for index in changes:
        long = bool(signal[index])
        if long == bool(shares):
            continue
        direction = 1 if long else -1
        # A zero-lot buy can become affordable later during the same long interval.
        while index < n and signal[index] == long:
            day = start + index
            opening = float(opens[day])
            px = opening * (1 + direction * slip / 10000)
            lots = int(cash / (px * (1 + fee / 10000))) if long else -shares
            if not lots:
                index += 1
                continue
            charge = abs(lots) * px * fee / 10000
            cash_delta[index] = -(lots * px + charge)
            share_delta[index] = lots
            cash += cash_delta[index].item()
            shares += lots
            if record:
                fills.append(dict(signal=day-1, day=day, qty=lots, price=px, commission=charge,
                                  slippage=abs(lots)*abs(px-opening), cash=cash))
            break
    date_cash = np.cumsum(np.r_[CAPITAL, cash_delta])
    date_cash[1:] += share_delta.cumsum() * closes[start:start+n]
    return np.diff(date_cash) / date_cash[:-1], date_cash, fills, shares


def simulate(opens, closes, start, windows, fee, slip, record=False):
    opens, closes = np.asarray(opens), np.asarray(closes)
    days = np.arange(start, start+len(windows))
    windows = np.asarray(windows, dtype=int)
    if np.any(windows <= 0) or np.any(days <= windows):
        raise ValueError("Insufficient history")
    signal = closes[days-1] > closes[days-1-windows]
    r, curve, fills, shares = _execute(opens, closes, start, signal, fee, slip, record)
    return r, curve.tolist(), fills, shares


def backtest(c, market=None):
    """Select on [start-250,start), hold on [start,start+100), then retrain.

    Each training candidate starts flat with identical capital. Ties go to
    the shortest lookback, including the explicitly flagged all-undefined case.
    Test capital and positions carry forward. No test metric enters selection.
    """
    opens, closes = prices(c) if market is None else market
    opens, closes = np.asarray(opens, dtype=float), np.asarray(closes, dtype=float)
    for bars in (opens, closes):
        if bars.shape != (c.bars,) or not np.all(np.isfinite(bars) & (bars > 0)):
            raise ValueError("Expected finite positive synthetic bars")
    first = 320
    signals = {}
    for w in WINDOWS:
        signal = np.zeros(c.bars, dtype=bool)
        signal[w+1:] = closes[w:-1] > closes[:-1-w]
        signals[w] = signal
    policy = np.empty(c.bars-first, dtype=bool)
    folds = []
    for start in range(first, c.bars, 100):
        scores = {}
        for w in WINDOWS:
            train = signals[w][start-250:start]
            r = _execute(opens, closes, start-250, train, c.fee, c.slip)[0]
            scores[w] = sharpe(r)
        usable = [w for w in WINDOWS if scores[w] is not None]
        selected = max(usable, key=scores.get) if usable else WINDOWS[0]
        end = min(c.bars, start+100)
        folds.append(dict(trainStart=start-250, trainEnd=start-1, testStart=start, testEnd=end-1,
                          window=selected, fallback=not usable,
                          scores=[dict(window=w, dailySharpe=scores[w]) for w in WINDOWS]))
        policy[start-first:end-first] = signals[selected][start:end]
    r, curve, fills, shares = _execute(opens, closes, first, policy, c.fee, c.slip, True)
    trials = [sharpe(_execute(opens, closes, first, signals[w][first:], c.fee, c.slip)[0])
              for w in WINDOWS]
    metrics, fold_metrics = diagnostics(opens, closes, first, r, curve, fills, folds, shares)
    scenarios = [("Frictionless", 0., 0.), ("Configured", c.fee, c.slip),
                 ("Fee +5 bp", c.fee+5, c.slip), ("Slip +5 bp", c.fee, c.slip+5),
                 ("Both +5 bp", c.fee+5, c.slip+5)]
    sensitivity = []
    for label, fee, slip in scenarios:
        if (fee, slip) == (c.fee, c.slip):
            marks, trades = curve, fills
        else:
            _, marks, trades, _ = _execute(opens, closes, first, policy, fee, slip, True)
        sensitivity.append(dict(label=label, fee=fee, slip=slip, net=float(marks[-1]/CAPITAL-1),
                                drawdown=drawdown(marks), trades=len(trades),
                                cost=sum(f["commission"] for f in trades)+sum(f["slippage"] for f in trades)))
    sensitivity[1]["cost"] = metrics["cost"]
    return dict(config=c.model_dump(), version=VERSION, curve=curve.tolist(), fills=fills, folds=folds,
                shares=shares, net=metrics["net"], drawdown=metrics["drawdown"], cost=metrics["cost"],
                annualSharpe=metrics["annualSharpe"], trialDailySharpe=trials, deflated=deflated(r,trials),
                metrics=metrics, foldMetrics=fold_metrics, sensitivity=sensitivity, caveats=list(CAVEATS),
                bootstrap=bootstrap(r, c.seed ^ 0x5146))
