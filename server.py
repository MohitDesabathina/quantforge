import os,re,socket,sqlite3
from pathlib import Path
from contextlib import asynccontextmanager
import uvicorn
from fastapi import FastAPI,HTTPException,Header
from fastapi.responses import FileResponse,JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
from simulation import Config
from registry import Registry

ROOT=Path(__file__).resolve().parent

@asynccontextmanager
async def lifespan(app):
    tag=os.getenv("QUANTFORGE_PROBE","")
    if tag and not re.fullmatch("[a-f0-9]{32}",tag):
        raise RuntimeError("Invalid probe ID")
    app.state.registry=Registry(ROOT/".runtime"/(tag+"runs.sqlite"))
    yield

app=FastAPI(lifespan=lifespan,docs_url=None,redoc_url=None)
app.add_middleware(TrustedHostMiddleware,allowed_hosts=["127.0.0.1","localhost","testserver"])
app.mount("/static",StaticFiles(directory=ROOT/"static"))
app.mount("/vendor",StaticFiles(directory=ROOT/".runtime/vendor"))

@app.exception_handler(sqlite3.DatabaseError)
async def storage(request,exc):
    return JSONResponse(status_code=503,content={"detail":"Storage unavailable. Check lock and registry integrity."})

@app.middleware("http")
async def local_response(request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Content-Security-Policy"] = "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'; object-src 'none'; base-uri 'none'"
    response.headers["Cache-Control"] = "no-store"
    return response

@app.get("/compare")
def compare(base: str, candidate: str):
    try:
        result = app.state.registry.compare(base, candidate)
    except ValueError as exc:
        raise HTTPException(409, detail=str(exc)) from exc
    if result is None:
        raise HTTPException(404)
    return result

@app.get("/")
def home():
    return FileResponse(ROOT/"static/index.html")

@app.get("/runs")
def recent():
    return app.state.registry.recent()

@app.get("/runs/{key}")
def fetch(key:str):
    row=app.state.registry.get(key)
    if not row:
        raise HTTPException(404)
    return row

@app.post("/runs")
def run(config:Config,x_lab:str=Header("")):
    if x_lab!="local":
        raise HTTPException(403)
    return app.state.registry.run(config)

if __name__=="__main__":
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        print(f"QuantForge http://127.0.0.1:{sock.getsockname()[1]}",flush=True)
        service = uvicorn.Server(uvicorn.Config(app,access_log=False))
        marker = os.environ.get("QUANTFORGE_PROBE","")
        if re.fullmatch("[a-f0-9]{32}",marker):
            import threading,time
            def watch():
                path=ROOT/".runtime"/(marker+("1" if os.getenv("QUANTFORGE_STOP")=="1" else "0"))
                for _ in range(900):
                    if path.exists():
                        break
                    time.sleep(.1)
                service.should_exit=True
            threading.Thread(target=watch,daemon=True).start()
        service.run(sockets=[sock])
