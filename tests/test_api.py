from pathlib import Path
import uuid,sys,subprocess,os
from fastapi.testclient import TestClient
from registry import Registry
from simulation import Config
from server import app

def test_api(monkeypatch):
    monkeypatch.setenv("QUANTFORGE_PROBE",uuid.uuid4().hex)
    with TestClient(app) as client:
        assert client.post("/runs",json={}).status_code==403
        for params in [{"bars":499},{"fee":-1},{"seed":True},{"market":"unknown"},{"bad":2}]:
            assert client.post("/runs",json=params,headers={"X-Lab":"local"}).status_code==422
        assert client.get("/runs/absent").status_code==404
        assert client.get("/runs").json()==[]




