"""Immutable, content-addressed simulation snapshots, including version 1 history."""
from contextlib import closing
from datetime import datetime
from functools import lru_cache
import hashlib
import json
import math
import sqlite3
from threading import Lock

from simulation import CAPITAL, WINDOWS, Config, VERSION, backtest


def _digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def _require(condition):
    if not condition:
        raise sqlite3.DatabaseError("Result integrity check failed")


def _finite(value):
    result = float(value)
    _require(math.isfinite(result))
    return result


def _verify_result(data, cfg):
    curve = data["curve"]
    _require(len(curve) == cfg.bars - 319 and curve[0] == CAPITAL)
    peak = CAPITAL
    drawdown = 0.0
    for value in curve:
        _require(value > 0)
        peak = max(value, peak)
        drawdown = min(drawdown, value / peak - 1)
    _require(math.isclose(data["net"], curve[-1] / CAPITAL - 1, abs_tol=1e-12))
    _require(math.isclose(data["drawdown"], drawdown, abs_tol=1e-12))

    for fold, start in zip(data["folds"], range(320, cfg.bars, 100), strict=True):
        _require(fold["trainStart"] == start - 250 and fold["trainEnd"] == start - 1)
        _require(fold["testStart"] == start and fold["testEnd"] == min(start + 100, cfg.bars) - 1)
        _require(fold["window"] in WINDOWS)

    previous, shares, cash, cost = 319, 0, CAPITAL, 0.0
    for trade in data["fills"]:
        day, qty, price = trade["day"], trade["qty"], trade["price"]
        _require(previous < day < cfg.bars and trade["signal"] == day - 1)
        _require(type(qty) is int and (qty == -shares if shares else qty > 0))
        _require(price > 0 and trade["slippage"] >= 0)
        _require(math.isclose(trade["commission"], abs(qty) * price * cfg.fee / 10000))
        cash -= qty * price + trade["commission"]
        _require(math.isclose(cash, trade["cash"], abs_tol=1e-7))
        cost += trade["commission"] + trade["slippage"]
        shares += qty
        previous = day
    _require(shares == data["shares"] and math.isclose(cost, data["cost"], abs_tol=1e-8))
    _require(data["annualSharpe"] is None or math.isfinite(data["annualSharpe"]))
    if data["version"] != "1.0":
        metrics = data["metrics"]
        _require(len(data["foldMetrics"]) == len(data["folds"]))
        _require(metrics["trades"] == len(data["fills"]) and metrics["reconciled"] is True)
        _require(math.isclose(metrics["closing"], curve[-1]))


def _decode(row):
    key, config, raw, digest, created = row
    try:
        datetime.strptime(created, "%Y-%m-%d %H:%M:%S")
        _require(_digest(raw) == digest)
        data = json.loads(raw, parse_constant=_finite, parse_float=_finite)
        _require("id" not in data and data["version"] in ("1.0", VERSION))
        cfg = Config.model_validate(data["config"])
        _require(cfg.model_dump() == data["config"])
        _require(json.dumps(data["config"], sort_keys=True) == config)
        _require(_digest(data["version"] + config) == key)
        _verify_result(data, cfg)
        return dict(id=key, **data)
    except (ValueError, KeyError, IndexError, TypeError, AttributeError, ArithmeticError, RecursionError) as exc:
        raise sqlite3.DatabaseError("Invalid snapshot") from exc


# Include all stored bytes in the cache key. Out-of-band edits must invalidate
# verification, and callers must never receive shared mutable result objects.
@lru_cache(maxsize=32)
def _summary(row):
    data = _decode(row)
    return (data["version"], data["net"], data["cost"], data["drawdown"],
            data["annualSharpe"], len(data["fills"]))


class Registry:
    def __init__(self, path):
        self.path = path
        self._gates = [Lock() for _ in range(32)]
        with closing(self.connect()) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("""CREATE TABLE IF NOT EXISTS runs(
              id TEXT PRIMARY KEY, config TEXT NOT NULL, result TEXT NOT NULL,
              digest TEXT NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP)""")

    def connect(self):
        return sqlite3.connect(self.path, timeout=2)

    @staticmethod
    def _lookup(db, key):
        row = db.execute("SELECT id,config,result,digest,created FROM runs WHERE id=?", (key,)).fetchone()
        return _decode(row) if row else None

    def get(self, key):
        with closing(self.connect()) as db:
            return self._lookup(db, key)

    def recent(self):
        with closing(self.connect()) as db:
            rows = db.execute("SELECT id,config,result,digest,created FROM runs ORDER BY rowid DESC LIMIT 25").fetchall()
        result = []
        for row in rows:
            version, net, cost, drawdown, sharpe, count = _summary(row)
            result.append(dict(id=row[0], config=json.loads(row[1]), created=row[4],
                               version=version, net=net, cost=cost, drawdown=drawdown,
                               annualSharpe=sharpe, tradeCount=count))
        return result

    def compare(self, base, candidate):
        with closing(self.connect()) as db:
            db.execute("BEGIN")
            a, b = self._lookup(db, base), self._lookup(db, candidate)
        if a is None or b is None:
            return None
        left, right = a["config"], b["config"]
        if a["version"] != b["version"] or any(left[k] != right[k] for k in ("seed", "market", "bars")):
            raise ValueError("Runs must share engine version, seed, market and bars.")
        sharpe = None
        if None not in (a["annualSharpe"], b["annualSharpe"]):
            sharpe = b["annualSharpe"] - a["annualSharpe"]
        return dict(base=base, candidate=candidate, netDelta=b["net"] - a["net"],
                    costDelta=b["cost"] - a["cost"], drawdownDelta=b["drawdown"] - a["drawdown"],
                    sharpeDelta=sharpe, changes={k: {"from": left[k], "to": right[k]}
                                                for k in left if left[k] != right[k]})

    def run(self, c):
        config = json.dumps(c.model_dump(), sort_keys=True)
        key = _digest(VERSION + config)
        # Collapse concurrent duplicate work without holding a database write
        # transaction during simulation. Other processes race only on INSERT.
        with self._gates[int(key[:2], 16) % len(self._gates)], closing(self.connect()) as db:
            old = self._lookup(db, key)
            if old:
                return old
            raw = json.dumps(backtest(c), allow_nan=False, separators=(",", ":"))
            with db:
                db.execute("INSERT INTO runs(id,config,result,digest) VALUES(?,?,?,?) ON CONFLICT(id) DO NOTHING",
                           (key, config, raw, _digest(raw)))
                return self._lookup(db, key)

