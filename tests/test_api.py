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

def test_interrupted_transaction():
    db=Registry(Path(".runtime")/(uuid.uuid4().hex+".sqlite"))
    key=db.run(Config())["id"]
    code="""import os,sqlite3,sys
db=sqlite3.connect(sys.argv[1])
db.execute("UPDATE runs SET result='incomplete'")
os._exit(72)
"""
    result=subprocess.run([sys.executable,"-c",code,str(db.path)],timeout=10)
    assert result.returncode==72
    assert Registry(db.path).get(key)["config"]==Config().model_dump()

def test_vendor_corruption():
    folder=Path.cwd()/".runtime"/uuid.uuid4().hex
    folder.mkdir()
    script=folder/"setup.py"
    script.write_bytes((Path.cwd()/"setup.py").read_bytes())
    for expected in ("FileNotFoundError","checksum mismatch"):
        failed=subprocess.run([sys.executable,"-IB",str(script),"offline"],capture_output=True,text=True)
        assert failed.returncode and expected in failed.stderr
        if expected=="FileNotFoundError":
            (folder/".runtime/vendor/react.js").write_bytes(b"bad bytes")


