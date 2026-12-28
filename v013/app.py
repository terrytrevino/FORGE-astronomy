"""Private, single-instance FORGE v0.13 transit workbench pilot."""
from __future__ import annotations
import asyncio
import io
import json
import re
import secrets
import time
from dataclasses import dataclass, field, fields
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from matplotlib.figure import Figure
import numpy as np
from webapp.transit_engine import Config, analyze, validate_uploads, read_image, sha, MAX_FILES, MAX_FILE, MAX_TOTAL, MIN_FRAMES

app = FastAPI(title="FORGE v0.13", docs_url=None, redoc_url=None, openapi_url=None)
STATIC = Path(__file__).parent / "static"
MAX_JOBS = 1
TTL = 3600

@dataclass
class Job:
    token: str
    touched: float = field(default_factory=time.monotonic)
    frames: list = field(default_factory=list)
    hashes: set = field(default_factory=set)
    names: set = field(default_factory=set)
    size: int = 0
    state: str = "uploading"
    progress: float = 0
    preview: bytes = b""
    summary: dict | None = None
    products: dict = field(default_factory=dict)
    archive: bytes = b""
    error: str = ""
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)

jobs: dict[str, Job] = {}
guard = asyncio.Lock()

@app.middleware("http")
async def headers(request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' blob:; style-src 'self'; script-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'"
    return response

def cleanup():
    for key, j in list(jobs.items()):
        if not j.lock.locked() and j.state not in ("running", "validating") and time.monotonic()-j.touched > TTL:
            del jobs[key]

def owned(key, request):
    cleanup()
    j = jobs.get(key)
    if j is None or not secrets.compare_digest(j.token.encode(), request.headers.get("X-Forge-Token", "").encode()):
        raise HTTPException(404, "Session not found or expired.")
    j.touched = time.monotonic()
    return j

async def bounded(request, limit):
    try:
        if int(request.headers.get("content-length", "0")) > limit:
            raise HTTPException(413, "Request exceeds upload limit.")
    except ValueError:
        raise HTTPException(400, "Invalid content length.")
    data = bytearray()
    async for chunk in request.stream():
        if len(data)+len(chunk)>limit:
            raise HTTPException(413, "Request exceeds upload limit.")
        data.extend(chunk)
    return bytes(data)

@app.get("/")
async def home():
    return FileResponse(STATIC / "index.html")

@app.get("/api/health")
async def health():
    return {"status":"ok","version":"0.13-pilot","max_files":MAX_FILES,"max_file_bytes":MAX_FILE,"max_total_bytes":MAX_TOTAL,"min_frames":MIN_FRAMES,"session_ttl_seconds":TTL}

@app.post("/api/jobs", status_code=201)
async def create():
    async with guard:
        cleanup()
        if len(jobs)>=MAX_JOBS:
            raise HTTPException(409, "Pilot session occupied. Finish/delete it or wait for expiration.")
        key=secrets.token_urlsafe(18)
        j=Job(secrets.token_urlsafe(32))
        jobs[key]=j
        return {"id":key,"token":j.token}

@app.put("/api/jobs/{key}/frames")
async def upload(key: str, request: Request):
    j=owned(key,request)
    async with j.lock:
        if j.state!="uploading":
            raise HTTPException(409,"Session does not accept uploads.")
        name=request.headers.get("X-FITS-Filename","")
        if not re.fullmatch(r"[A-Za-z0-9_. -]{1,180}\.(fit|fits|fts)",name,re.I) or name.startswith("."):
            raise HTTPException(400,"Use a plain FITS filename (ASCII).")
        if len(j.frames)>=MAX_FILES or j.size>=MAX_TOTAL:
            raise HTTPException(413,"Dataset limit reached.")
        raw=await bounded(request,min(MAX_FILE,MAX_TOTAL-j.size))
        if len(raw)<2880 or len(raw)%2880 or not raw.startswith(b"SIMPLE  ="):
            raise HTTPException(422,"Invalid primary FITS file.")
        digest=sha(raw)
        if digest in j.hashes or name.casefold() in j.names:
            raise HTTPException(409,"Duplicate FITS filename or content.")
        j.frames.append((name,raw)); j.hashes.add(digest); j.names.add(name.casefold()); j.size+=len(raw)
        return {"frames":len(j.frames),"bytes":j.size}

def render_preview(frames):
    records=validate_uploads(frames)
    image=read_image(records[0][2])
    low,high=np.percentile(image,[5,99.8])
    fig=Figure(figsize=(7,6),layout="constrained")
    ax=fig.subplots()
    ax.imshow(image,origin="lower",cmap="gray",vmin=low,vmax=high)
    ax.set(xlabel="x (zero-based pixel)",ylabel="y (zero-based pixel)",title="First chronological frame")
    out=io.BytesIO();fig.savefig(out,format="png",dpi=110)
    return out.getvalue()

@app.post("/api/jobs/{key}/preview")
async def preview(key: str,request: Request):
    j=owned(key,request)
    async with j.lock:
        if j.state!="uploading":
            raise HTTPException(409,"Session cannot be validated again.")
        j.state="validating"
        try:
            j.preview=await asyncio.to_thread(render_preview,j.frames)
        except Exception as e:
            j.state="failed";j.error=str(e)[:500]
            raise HTTPException(422,j.error) from e
        j.state="ready"
        return {"frames":len(j.frames),"state":j.state}

def parse_config(raw):
    data=json.loads(raw)
    if not isinstance(data,dict) or not isinstance(data.get("target"),str):
        raise ValueError("Provide a target and configuration.")
    known={f.name for f in fields(Config)}
    if set(data)-known:
        raise ValueError("Unknown scientific configuration field.")
    for k,v in data.items():
        if k=="target": continue
        if k=="positions":
            if not isinstance(v,list) or not 3<=len(v)<=10 or any(not isinstance(p,list) or len(p)!=2 or any(type(x) not in (int,float) for x in p) for p in v):
                raise ValueError("Supply target and 2–9 comparison pixel pairs.")
            data[k]=tuple(tuple(p) for p in v)
        elif k=="centroid_search_px":
            if type(v) is not int: raise ValueError("Centroid window must be an integer.")
        elif type(v) not in (int,float):
            raise ValueError("Scientific parameters must be numbers.")
    c=Config(**data);c.validate();return c

@app.post("/api/jobs/{key}/run")
async def run(key: str,request: Request):
    j=owned(key,request)
    async with j.lock:
        if j.state!="ready": raise HTTPException(409,"Validate the images first.")
        raw=await bounded(request,16384)
        try: c=parse_config(raw)
        except (ValueError,TypeError,OverflowError) as e: raise HTTPException(422,str(e)[:500]) from e
        j.state="running"
    def update(p): j.progress=float(p)
    work=asyncio.create_task(asyncio.to_thread(analyze,tuple(j.frames),c,progress=update))
    try:
        j.summary,j.products,j.archive=await asyncio.shield(work)
        j.progress=1.;j.state="complete"
        return {"state":j.state,"summary":j.summary}
    except asyncio.CancelledError:
        # Keep the session occupied until the scientific worker has stopped.
        try: await work
        except Exception: pass
        j.state="failed";j.error="Analysis request interrupted; start a new session."
        raise
    except Exception as e:
        j.state="failed";j.error=str(e)[:500]
        raise HTTPException(422,j.error) from e
    finally:
        j.touched=time.monotonic()
        j.frames.clear();j.hashes.clear();j.names.clear()

@app.get("/api/jobs/{key}/status")
async def status(key: str,request: Request):
    j=owned(key,request)
    return {"state":j.state,"progress":j.progress,"summary":j.summary,"error":j.error}

@app.get("/api/jobs/{key}/preview.png")
async def preview_image(key: str,request: Request):
    j=owned(key,request)
    if not j.preview: raise HTTPException(404,"Preview not available.")
    return Response(j.preview,media_type="image/png")

@app.get("/api/jobs/{key}/result.zip")
async def result(key: str,request: Request):
    j=owned(key,request)
    if j.state!="complete": raise HTTPException(409,"Analysis not complete.")
    return Response(j.archive,media_type="application/zip",headers={"Content-Disposition":'attachment; filename="forge-results.zip"'})

@app.get("/api/jobs/{key}/lightcurve.png")
async def lightcurve(key: str,request: Request):
    j=owned(key,request)
    if j.state!="complete": raise HTTPException(409,"Analysis not complete.")
    return Response(j.products["lightcurve.png"],media_type="image/png")

@app.delete("/api/jobs/{key}",status_code=204)
async def discard(key: str,request: Request):
    j=owned(key,request)
    async with j.lock:
        if j.state in ("running","validating"): raise HTTPException(409,"Analysis in progress.")
        jobs.pop(key,None)
    return Response(status_code=204)

app.mount("/static",StaticFiles(directory=STATIC),name="static")
