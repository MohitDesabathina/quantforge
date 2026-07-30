from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import hashlib
import json
import sqlite3

from fastapi.testclient import TestClient
import pytest

import registry
import server
from simulation import Config


def test_parallel_reuse_and_detached_results(tmp_path, monkeypatch):
    db = registry.Registry(tmp_path / "runs.db")
    original = registry.backtest
    calls = []

    def counted(c):
        calls.append(c)
        return original(c)

    monkeypatch.setattr(registry, "backtest", counted)
    c = Config(bars=500)
    with ThreadPoolExecutor(4) as pool:
        rows = list(pool.map(db.run, [c] * 6))
    assert calls == [c]
    rows[0]["curve"].clear()
    assert db.get(rows[1]["id"]) == rows[1]
    assert db.recent()[0]["tradeCount"] == len(rows[1]["fills"])







