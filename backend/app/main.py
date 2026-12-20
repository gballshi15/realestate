"""HTTP API."""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import shutil
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import select

from . import storage
from .analysis import vision
from .db import AnalysisRun, Building, Floor, SessionLocal, SourceFile, init_db
from .analysis.manual import manual_floors
from .pipeline import STAGES, Worker, write_floors

MAX_FILE_BYTES = int(os.environ.get("STOREY_MAX_FILE_MB", "200")) * 1024 * 1024
MAX_FILES = 20
CATEGORIES = ["unassigned", "residential", "commercial", "office", "hospitality", "parking", "common_areas", "other"]

worker: Worker | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global worker
    init_db()
    if os.environ.get("STOREY_INLINE_WORKER", "1") == "1":
        worker = Worker()
        worker.start()
    yield
    if worker:
        worker.stop()


app = FastAPI(title="Storey API", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get("STOREY_CORS", "http://localhost:5173").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)


def floor_json(f: Floor) -> dict:
    return {
        "id": f.id, "name": f.name, "level_index": f.level_index, "kind": f.kind, "category": f.category,
        "elevation_m": f.elevation_m, "height_m": f.height_m, "outline": f.outline, "rooms": f.rooms or [],
        "geometry_url": f"/api/files/{f.geometry_ref}" if f.geometry_ref else None,
        "geometry_kind": f.geometry_kind, "visible": f.visible, "state": f.state, "confidence": f.confidence,
        "source_label": f.source_label,
        "evidence": [{"source_file_id": e.source_file_id, "method": e.method, "detail": e.detail,
                      "raw_label": e.raw_label, "confidence": e.confidence} for e in f.evidence],
    }


def building_json(b: Building) -> dict:
    latest = max(b.runs, key=lambda r: r.created_at, default=None)
    return {
        "id": b.id, "name": b.name, "status": b.status, "summary": b.summary or {},
        "created_at": b.created_at.isoformat(),
        "latest_run_id": latest.id if latest else None,
        "files": [{"id": f.id, "filename": f.filename, "size": f.size, "detected_kind": f.detected_kind,
                   "material": f.material, "status": f.status, "notes": f.notes} for f in b.files],
        "floors": [floor_json(f) for f in sorted(b.floors, key=lambda f: f.level_index)],
    }


@app.get("/api/health")
def health():
    return {"ok": True, "vision_configured": vision.configured(), "vision_model": vision.MODEL}


@app.get("/api/buildings")
def list_buildings():
    with SessionLocal() as db:
        bs = db.scalars(select(Building).order_by(Building.created_at.desc()).limit(50)).all()
        return [{"id": b.id, "name": b.name, "status": b.status, "floors": len(b.floors),
                 "latest_run_id": max(b.runs, key=lambda r: r.created_at).id if b.runs else None,
                 "created_at": b.created_at.isoformat()} for b in bs]


@app.post("/api/buildings", status_code=201)
async def create_building(files: list[UploadFile] = File(...), name: str | None = Form(None)):
    if not files:
        raise HTTPException(400, "Add at least one file")
    if len(files) > MAX_FILES:
        raise HTTPException(400, f"At most {MAX_FILES} files per building")
    with SessionLocal() as db:
        guess = name or os.path.splitext(files[0].filename or "Building")[0].replace("_", " ").replace("-", " ").strip().title()
        b = Building(name=(guess or "Untitled building")[:80])
        db.add(b)
        db.flush()
        for up in files:
            key = storage.new_key(b.id, up.filename or "file")
            size = 0
            with storage.open_write(key) as out:
                while chunk := await up.read(1 << 20):
                    size += len(chunk)
                    if size > MAX_FILE_BYTES:
                        raise HTTPException(413, f"{up.filename} is larger than {MAX_FILE_BYTES // 2**20} MB")
                    out.write(chunk)
            db.add(SourceFile(building_id=b.id, filename=storage.safe_name(up.filename or "file"), storage_key=key, size=size))
        run = AnalysisRun(building_id=b.id)
        db.add(run)
        db.commit()
        return {"building_id": b.id, "run_id": run.id}


def _samples():
    from .samples import make_residence
    from .samples_terraces import make_terraces

    return {
        "residence": ("Harbour Residence", "harbour_residence.ifc", make_residence),
        "terraces": ("Terraced Tower", "terraced_tower.ifc", make_terraces),
    }


@app.post("/api/samples/{name}", status_code=201)
def create_sample(name: str):
    """An example building, analysed like any upload: `residence` (one fully laid-out floor, Level 03) or
    `terraces` (a tower of stacked inverted cones with roof gardens, dimensions estimated from a rendering)."""
    samples = _samples()
    if name not in samples:
        raise HTTPException(404, f"No example called {name}")
    title, filename, make = samples[name]
    with SessionLocal() as db:
        b = Building(name=title)
        db.add(b)
        db.flush()
        key = storage.new_key(b.id, filename)
        path = storage.path_for(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        make(path)
        db.add(SourceFile(building_id=b.id, filename=filename, storage_key=key, size=path.stat().st_size))
        run = AnalysisRun(building_id=b.id)
        db.add(run)
        db.commit()
        return {"building_id": b.id, "run_id": run.id}


@app.post("/api/buildings/{building_id}/files", status_code=201)
async def add_files(building_id: str, files: list[UploadFile] = File(...)):
    """Add material to an existing building and re-run fusion. User edits are kept."""
    with SessionLocal() as db:
        b = db.get(Building, building_id) or _404()
        if len(b.files) + len(files) > MAX_FILES:
            raise HTTPException(400, f"At most {MAX_FILES} files per building")
        # The same file uploaded twice would count as two agreeing sources; skip exact repeats.
        seen = {_sha256(storage.path_for(f.storage_key)): f.filename for f in b.files}
        added, repeats = 0, []
        for up in files:
            data = await up.read(MAX_FILE_BYTES + 1)
            if len(data) > MAX_FILE_BYTES:
                raise HTTPException(413, f"{up.filename} is too large")
            digest = hashlib.sha256(data).hexdigest()
            if digest in seen:
                repeats.append(up.filename or "file")
                continue
            seen[digest] = up.filename or "file"
            key = storage.new_key(b.id, up.filename or "file")
            storage.write_bytes(key, data)
            db.add(SourceFile(building_id=b.id, filename=storage.safe_name(up.filename or "file"), storage_key=key, size=len(data)))
            added += 1
        if not added:
            raise HTTPException(409, f"Already part of this building: {', '.join(repeats)}")
        run = AnalysisRun(building_id=b.id)
        db.add(run)
        b.status = "queued"
        db.commit()
        return {"building_id": b.id, "run_id": run.id}


def _sha256(path) -> str | None:
    h = hashlib.sha256()
    try:
        with open(path, "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)
    except OSError:
        return None
    return h.hexdigest()


def _404():
    raise HTTPException(404, "Not found")


@app.get("/api/buildings/{building_id}")
def get_building(building_id: str):
    with SessionLocal() as db:
        b = db.get(Building, building_id) or _404()
        return building_json(b)


class BuildingPatch(BaseModel):
    name: str | None = None


@app.patch("/api/buildings/{building_id}")
def patch_building(building_id: str, body: BuildingPatch):
    with SessionLocal() as db:
        b = db.get(Building, building_id) or _404()
        if body.name is not None and body.name.strip():
            b.name = body.name.strip()[:80]
        db.commit()
        return building_json(b)


class FloorPatch(BaseModel):
    name: str | None = None
    category: str | None = None
    visible: bool | None = None
    state: Literal["confirmed"] | None = None


@app.patch("/api/floors/{floor_id}")
def patch_floor(floor_id: str, body: FloorPatch):
    with SessionLocal() as db:
        f = db.get(Floor, floor_id) or _404()
        if body.name is not None:
            if not body.name.strip():
                raise HTTPException(400, "Name cannot be empty")
            f.name, f.name_edited = body.name.strip()[:60], True
        if body.category is not None:
            if body.category not in CATEGORIES:
                raise HTTPException(400, f"Unknown category {body.category}")
            f.category, f.category_edited = body.category, True
        if body.visible is not None:
            f.visible = body.visible
        if body.state == "confirmed":
            f.state = "confirmed"
        db.commit()
        return floor_json(f)


class ManualFloors(BaseModel):
    floors_above: int = Field(ge=1, le=200, description="Ground floor included")
    basements: int = Field(0, ge=0, le=20)
    roof: bool = True


@app.post("/api/buildings/{building_id}/manual-floors")
def set_manual_floors(building_id: str, body: ManualFloors):
    """Floors from the user's own count, for when no file could be read. Stored as confirmed, with placeholder geometry."""
    with SessionLocal() as db:
        b = db.get(Building, building_id) or _404()
        summary = {**(b.summary or {}), "base_source": "user", "needs_input": None, "needs_review": False,
                   "notes": ["Floor count entered by you. Heights and footprint are placeholders until a model, "
                             "drawing or readable photo is added."]}
    write_floors(building_id, manual_floors(body.floors_above, body.basements, body.roof), summary)
    with SessionLocal() as db:
        b = db.get(Building, building_id)
        b.status = "ready"
        db.commit()
        return building_json(b)


@app.delete("/api/buildings/{building_id}", status_code=204)
def delete_building(building_id: str):
    with SessionLocal() as db:
        b = db.get(Building, building_id) or _404()
        if b.status in ("queued", "analysing"):
            raise HTTPException(409, "This building is still being analysed")
        db.delete(b)
        db.commit()
    shutil.rmtree(storage.path_for(f"{building_id}/x").parent, ignore_errors=True)


@app.delete("/api/floors/{floor_id}", status_code=204)
def delete_floor(floor_id: str):
    """Used when the user rejects an estimated level."""
    with SessionLocal() as db:
        f = db.get(Floor, floor_id) or _404()
        db.delete(f)
        db.commit()


@app.get("/api/runs/{run_id}")
def get_run(run_id: str):
    with SessionLocal() as db:
        r = db.get(AnalysisRun, run_id) or _404()
        return {"id": r.id, "building_id": r.building_id, "status": r.status, "stage": r.stage,
                "events": r.events, "error": (r.error or "").split("\n")[0] or None, "stages": STAGES}


@app.get("/api/runs/{run_id}/events")
async def run_events(run_id: str):
    """Server-Sent Events: replays the run's event log, then streams new events until the run ends."""

    async def gen():
        sent = 0
        yield f"event: stages\ndata: {json.dumps(STAGES)}\n\n"
        while True:
            with SessionLocal() as db:
                r = db.get(AnalysisRun, run_id)
                if r is None:
                    yield "event: error\ndata: {\"message\": \"Run not found\"}\n\n"
                    return
                events, status = list(r.events or []), r.status
            for ev in events[sent:]:
                yield f"data: {json.dumps(ev)}\n\n"
            sent = len(events)
            if status in ("done", "failed", "needs_input"):
                yield f"event: end\ndata: {json.dumps({'status': status})}\n\n"
                return
            await asyncio.sleep(0.4)

    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@app.get("/api/files/{key:path}")
def get_file(key: str):
    try:
        p = storage.path_for(key)
    except ValueError:
        _404()
    if not p.is_file():
        _404()
    media = "model/gltf-binary" if p.suffix == ".glb" else None
    return FileResponse(p, media_type=media)


_dist = os.environ.get("STOREY_WEB_DIST")
if _dist and os.path.isdir(_dist):
    app.mount("/", StaticFiles(directory=_dist, html=True), name="web")
