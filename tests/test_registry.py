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


def test_legacy_snapshot_retained(tmp_path):
    db = registry.Registry(tmp_path / "runs.db")
    c = Config(bars=500)
    data = registry.backtest(c)
    data["version"] = "1.0"
    for field in ("metrics", "foldMetrics", "bootstrap", "sensitivity", "caveats"):
        data.pop(field, None)
    for fold in data["folds"]:
        fold.pop("scores", None)
        fold.pop("fallback", None)
    raw = json.dumps(data)
    config = json.dumps(data["config"], sort_keys=True)
    key = hashlib.sha256(("1.0" + config).encode()).hexdigest()
    with closing(db.connect()) as conn, conn:
        conn.execute("INSERT INTO runs(id,config,result,digest) VALUES(?,?,?,?)",
                     (key, config, raw, hashlib.sha256(raw.encode()).hexdigest()))
    assert db.run(c)["id"] != key
    assert db.get(key) == dict(id=key, **data)


def test_comparison_api(tmp_path, monkeypatch):
    (tmp_path / ".runtime").mkdir()
    monkeypatch.setattr(server, "ROOT", tmp_path)
    with TestClient(server.app) as client:
        db = server.app.state.registry
        a = db.run(Config(bars=500, fee=1))
        b = db.run(Config(bars=500, fee=4))
        c = db.run(Config(bars=500, seed=9))
        params = dict(base=a["id"], candidate=b["id"])
        result = client.get("/compare", params=params).json()
        assert result["netDelta"] == b["net"] - a["net"]
        assert result["changes"] == {"fee": {"from": 1, "to": 4}}
        params["candidate"] = c["id"]
        assert client.get("/compare", params=params).status_code == 409
        params["candidate"] = "absent"
        assert client.get("/compare", params=params).status_code == 404

