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


@pytest.mark.parametrize("field", ["config", "id", "net", "version", "created"])
def test_history_does_not_hide_corruption(tmp_path, field):
    db = registry.Registry(tmp_path / "runs.db")
    data = db.run(Config(bars=500))
    key = data.pop("id")
    assert db.recent()
    with closing(db.connect()) as conn, conn:
        if field == "config":
            conn.execute("UPDATE runs SET config='{}'")
        elif field == "id":
            key = "f" * 64
            conn.execute("UPDATE runs SET id=?", (key,))
        elif field == "created":
            conn.execute("UPDATE runs SET created=NULL")
        else:
            data[field] = 1234
            raw = json.dumps(data)
            conn.execute("UPDATE runs SET result=?,digest=?", (raw, hashlib.sha256(raw.encode()).hexdigest()))
    with pytest.raises(sqlite3.DatabaseError):
        db.get(key)
    with pytest.raises(sqlite3.DatabaseError):
        db.recent()





