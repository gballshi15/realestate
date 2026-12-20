"""The analysis job: five stages, each reporting real progress events that the web app streams."""
from __future__ import annotations

import logging
import shutil
import tempfile
import threading
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select, update
from sqlalchemy.orm.attributes import flag_modified

from . import storage
from .analysis import vision
from .analysis.drawing import analyse_drawing_image, analyse_pdf
from .analysis.fusion import fuse
from .analysis.identify import identify
from .analysis.ifc import analyse_ifc
from .analysis.mesh import analyse_mesh
from .analysis.photo import analyse_photo
from .analysis.types import SourceResult
from .db import AnalysisRun, Building, Floor, FloorEvidence, SessionLocal, SourceFile

log = logging.getLogger("storey.pipeline")

STAGES = [
    ("files", "Analysing uploaded files"),
    ("structure", "Identifying building structure"),
    ("levels", "Detecting floor levels"),
    ("extract", "Extracting architectural information"),
    ("visualize", "Generating building visualization"),
]


class NeedsInput(Exception):
    """No file gave floors, but the user can still supply them (e.g. a photo while the AI service is off)."""


class Run:
    def __init__(self, run_id: str):
        self.run_id = run_id
        self.started = time.monotonic()

    def event(self, stage: str, kind: str, message: str, data: dict | None = None) -> None:
        with SessionLocal() as db:
            run = db.get(AnalysisRun, self.run_id)
            run.events = list(run.events or []) + [{
                "t": round(time.monotonic() - self.started, 2), "stage": stage, "kind": kind,
                "message": message, "data": data or {},
            }]
            if kind == "stage_start":
                run.stage = stage
            flag_modified(run, "events")
            db.commit()

    def start(self, stage: str) -> None:
        self.event(stage, "stage_start", dict(STAGES)[stage])

    def done(self, stage: str, message: str) -> None:
        self.event(stage, "stage_done", message)

    def info(self, stage: str, message: str, data: dict | None = None) -> None:
        self.event(stage, "info", message, data)


def run_analysis(run_id: str) -> None:
    r = Run(run_id)
    with SessionLocal() as db:
        run = db.get(AnalysisRun, run_id)
        run.status = "running"
        building = db.get(Building, run.building_id)
        building.status = "analysing"
        db.commit()
        building_id = building.id
        files = [(f.id, f.filename, f.storage_key) for f in building.files]
    try:
        _run(r, building_id, files)
        # Log the closing event before the status flips, so a client that sees the final status also sees it.
        r.event("visualize", "complete", "Analysis complete")
        with SessionLocal() as db:
            run = db.get(AnalysisRun, run_id)
            run.status, run.finished_at = "done", datetime.now(timezone.utc)
            db.get(Building, building_id).status = "ready"
            db.commit()
    except NeedsInput as e:
        r.event("levels", "needs_input", str(e))
        with SessionLocal() as db:
            run = db.get(AnalysisRun, run_id)
            run.status, run.error, run.finished_at = "needs_input", str(e), datetime.now(timezone.utc)
            b = db.get(Building, building_id)
            b.status = "needs_input"
            b.summary = {**(b.summary or {}), "needs_input": str(e), "vision_configured": vision.configured()}
            db.commit()
    except Exception as e:  # noqa: BLE001 - surface every failure to the user
        log.exception("analysis failed")
        with SessionLocal() as db:
            run = db.get(AnalysisRun, run_id)
            run.status, run.error, run.finished_at = "failed", f"{e}\n{traceback.format_exc()[-2000:]}", datetime.now(timezone.utc)
            db.get(Building, building_id).status = "failed"
            db.commit()
        r.event(run.stage or "files", "error", f"Analysis failed: {e}")


def _set_file(file_id: str, **fields) -> None:
    with SessionLocal() as db:
        f = db.get(SourceFile, file_id)
        for k, v in fields.items():
            setattr(f, k, v)
        db.commit()


def _run(r: Run, building_id: str, files: list[tuple[str, str, str]]) -> None:
    work = Path(tempfile.mkdtemp(prefix="storey_"))
    emit_stage = {"v": "files"}

    def emit(stage_hint: str, message: str, data: dict | None) -> None:
        r.info(emit_stage["v"], message, data)

    # 1. Identify each file by content.
    r.start("files")
    kinds: list[tuple[str, str, Path, str, str | None]] = []
    for fid, name, key in files:
        path = storage.path_for(key)
        kind, mime = identify(path)
        _set_file(fid, detected_kind=kind, mime=mime)
        label = {"ifc": "IFC building model", "mesh": "3D model", "pdf": "PDF document", "image": "image",
                 "unsupported": "not a supported format"}[kind]
        r.info("files", f"{name}: {label}", {"file_id": fid, "kind": kind})
        if kind == "unsupported":
            _set_file(fid, status="not_used", notes="Not a supported format")
        kinds.append((fid, name, path, kind, mime))
    images = [k for k in kinds if k[3] == "image"]
    readings: dict[str, vision.VisionReading] = {}
    if images:
        for fid, name, path, _, _ in images:
            try:
                readings[fid] = vision.read_image(path.read_bytes())
                m = readings[fid].material.replace("_", " ")
                _set_file(fid, material=readings[fid].material)
                r.info("files", f"{name}: {m}", {"file_id": fid, "material": readings[fid].material})
            except vision.VisionUnavailable as e:
                _set_file(fid, status="unavailable", notes=str(e))
                r.info("files", f"{name}: skipped, {e}", {"file_id": fid, "unavailable": True})
    r.done("files", f"{len(kinds)} file{'s' if len(kinds) != 1 else ''} identified")

    # 2. Structure: run each analyser.
    r.start("structure")
    emit_stage["v"] = "structure"
    results: list[SourceResult] = []
    for fid, name, path, kind, mime in kinds:
        try:
            if kind == "ifc":
                res = analyse_ifc(path, fid, work, emit)
            elif kind == "mesh":
                res = analyse_mesh(path, fid, mime, work, emit)
            elif kind == "pdf":
                res = analyse_pdf(path, fid, emit)
            elif kind == "image" and fid in readings:
                rd = readings[fid]
                if rd.material in ("photo_exterior", "rendering"):
                    emit_stage["v"] = "levels"
                    res = analyse_photo(path.read_bytes(), fid, emit, rd)
                    emit_stage["v"] = "structure"
                elif rd.material in ("floor_plan", "section", "elevation"):
                    res = analyse_drawing_image(rd, fid)
                else:
                    _set_file(fid, status="not_used", notes=f"Image shows {rd.material.replace('_', ' ')}")
                    continue
            else:
                continue
        except vision.VisionUnavailable as e:
            _set_file(fid, status="unavailable", notes=str(e))
            continue
        except Exception as e:  # noqa: BLE001 - one bad file must not sink the others
            log.exception("analyser failed for %s", name)
            _set_file(fid, status="failed", notes=f"Could not read this file: {e}")
            r.info("structure", f"{name}: could not be read ({e})", {"file_id": fid, "failed": True})
            continue
        _set_file(fid, status=res.status, notes=res.summary + ("" if not res.notes else " · " + " ".join(res.notes[:2])),
                  material=res.material)
        r.info("structure", f"{name}: {res.summary}", {"file_id": fid})
        results.append(res)
    r.done("structure", f"{len(results)} source{'s' if len(results) != 1 else ''} analysed")

    # 3. Levels: fuse.
    r.start("levels")
    fused = fuse(results)
    if not fused.floors:
        r.done("levels", "No floors could be detected")
        if not vision.configured() and images:
            raise NeedsInput("Photos and scanned drawings are read by the AI service, which is not set up. "
                             "Add an API key, or enter the number of floors yourself.")
        raise NeedsInput("None of the files showed enough to find floors. Add another file of this building, "
                         "or enter the number of floors yourself.")
    det = sum(1 for f in fused.floors if f.state == "detected")
    est = len(fused.floors) - det
    r.done("levels", f"{len(fused.floors)} levels: {det} detected" + (f", {est} estimated" if est else ""))
    for c in fused.conflicts:
        r.info("levels", c, {"conflict": True})

    # 4. Extract: names, elevations, outlines.
    r.start("extract")
    elevs = [f.elevation_m for f in fused.floors if f.elevation_m is not None]
    msg = f"Levels {fused.floors[0].name} to {fused.floors[-1].name}"
    if elevs:
        msg += f", elevations {min(elevs):+.2f} m to {max(elevs):+.2f} m"
    r.done("extract", msg)

    # 5. Visualize: store per-floor geometry and write floors, keeping the user's edits.
    r.start("visualize")
    n_geom = write_floors(building_id, fused.floors, {
        "base_source": fused.base_source, "notes": fused.notes, "conflicts": fused.conflicts,
        "needs_review": fused.needs_review, "vision_configured": vision.configured(),
    })
    r.done("visualize", f"{n_geom} floors with source geometry, {len(fused.floors) - n_geom} reconstructed")
    shutil.rmtree(work, ignore_errors=True)


def write_floors(building_id: str, floors: list, summary: dict) -> int:
    """Replace a building's floors, keeping names, categories and confirmations the user set. Returns geometry count."""
    with SessionLocal() as db:
        building = db.get(Building, building_id)
        previous = {(f.level_index, f.kind): f for f in building.floors}
        for f in list(building.floors):
            db.delete(f)
        db.flush()
        n_geom = 0
        for spec in floors:
            geom_key = None
            if spec.geometry_path:
                geom_key = storage.new_key(building_id, f"level_{spec.level_index}.glb", folder="geometry")
                dest = storage.path_for(geom_key)
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(spec.geometry_path, dest)
                n_geom += 1
            old = previous.get((spec.level_index, spec.kind))
            floor = Floor(
                building_id=building_id, name=old.name if old and old.name_edited else spec.name,
                name_edited=bool(old and old.name_edited), level_index=spec.level_index, kind=spec.kind,
                category=old.category if old else "unassigned", category_edited=bool(old and old.category_edited),
                elevation_m=spec.elevation_m, height_m=spec.height_m, outline=spec.outline, geometry_ref=geom_key,
                geometry_kind="source" if geom_key else "reconstructed",
                state="confirmed" if (old and old.state == "confirmed" and spec.state == "estimated") else spec.state,
                confidence=spec.confidence, source_label=spec.source_label,
                rooms=getattr(spec, "rooms", None),
            )
            floor.evidence = [FloorEvidence(**e) for e in spec.evidence]
            db.add(floor)
        building.summary = summary
        db.commit()
    return n_geom


class Worker(threading.Thread):
    """Polls for queued runs. Runs inside the API process for development; `python -m app.worker` runs it alone."""

    def __init__(self, poll: float = 0.5):
        super().__init__(daemon=True, name="storey-worker")
        self.poll = poll
        self._stop = threading.Event()

    def run(self) -> None:
        with SessionLocal() as db:  # runs interrupted by a restart start again
            for run in db.scalars(select(AnalysisRun).where(AnalysisRun.status == "running")):
                run.status, run.events = "queued", []
            db.commit()
        while not self._stop.is_set():
            with SessionLocal() as db:
                run = db.scalars(select(AnalysisRun).where(AnalysisRun.status == "queued")
                                 .order_by(AnalysisRun.created_at)).first()
                run_id = run.id if run else None
            if run_id:
                with SessionLocal() as db:  # claim it, so two workers never run the same job
                    claimed = db.execute(update(AnalysisRun).where(AnalysisRun.id == run_id, AnalysisRun.status == "queued")
                                         .values(status="running")).rowcount
                    db.commit()
                if claimed:
                    run_analysis(run_id)
            else:
                self._stop.wait(self.poll)

    def stop(self) -> None:
        self._stop.set()
