import os
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent / "fixtures"))
import make_samples  # noqa: E402

from app.analysis.drawing import analyse_pdf  # noqa: E402
from app.analysis.fusion import fuse  # noqa: E402
from app.analysis.geom import parse_level_label  # noqa: E402
from app.analysis.identify import identify  # noqa: E402
from app.analysis.ifc import analyse_ifc  # noqa: E402
from app.analysis.mesh import analyse_mesh  # noqa: E402
from app.analysis.types import LevelCandidate, SourceResult  # noqa: E402

noop = lambda *a: None  # noqa: E731


@pytest.fixture(scope="session")
def samples(tmp_path_factory):
    d = tmp_path_factory.mktemp("samples")
    make_samples.make_ifc(d / "tower.ifc")
    make_samples.make_mesh(d / "tower.glb", d / "tower.obj")
    import pymupdf as fitz

    doc = fitz.open()
    for title in ["BASEMENT PLAN", "GROUND FLOOR PLAN", "FIRST FLOOR PLAN", "SECOND FLOOR PLAN", "ROOF PLAN"]:
        doc.new_page().insert_text((72, 72), f"PROJECT TOWER A\n{title}\nSCALE 1:100")
    doc.new_page().insert_text((72, 72), "SECTION A-A\nLEVEL 02 +8.300\nLEVEL 01 +5.000\nGROUND FLOOR +0.000")
    doc.save(d / "drawings.pdf")
    (d / "notes.txt").write_text("hello")
    return d


def test_identify_by_content(samples, tmp_path):
    renamed = tmp_path / "model.dat"
    renamed.write_bytes((samples / "tower.ifc").read_bytes())
    assert identify(renamed)[0] == "ifc"
    assert identify(samples / "tower.glb")[0] == "mesh"
    assert identify(samples / "tower.obj")[0] == "mesh"
    assert identify(samples / "drawings.pdf")[0] == "pdf"
    assert identify(samples / "notes.txt")[0] == "unsupported"


@pytest.mark.parametrize("label,expected", [
    ("Level 03", (None, 3)), ("B1", ("basement", -1)), ("Ground Floor", ("ground", 0)), ("Roof Plan", ("roof", None)),
    ("Second Floor Plan", (None, 2)), ("Basement 2", ("basement", -2)), ("Mezzanine", ("mezzanine", None)),
])
def test_parse_level_label(label, expected):
    assert parse_level_label(label) == expected


def test_ifc_storeys_and_geometry(samples, tmp_path):
    res = analyse_ifc(samples / "tower.ifc", "f", tmp_path, noop)
    assert [c.raw_label for c in res.levels] == [l[0] for l in make_samples.LEVELS]
    assert [c.elevation_m for c in res.levels] == [l[1] for l in make_samples.LEVELS]
    assert all(c.state == "detected" and Path(c.geometry_path).stat().st_size > 0 for c in res.levels)
    tower = res.levels[4].outline
    assert max(x for x, _ in tower) == pytest.approx(12.0, abs=0.2)  # tower is narrower than the podium


@pytest.mark.parametrize("name,mime", [("tower.glb", "model/gltf-binary"), ("tower.obj", "model/obj")])
def test_mesh_slab_detection(samples, tmp_path, name, mime):
    res = analyse_mesh(samples / name, "f", mime, tmp_path, noop)
    assert len(res.levels) == len(make_samples.LEVELS)
    expected = [l[1] + make_samples.SLAB for l in make_samples.LEVELS]  # slab top surfaces
    assert [c.elevation_m for c in res.levels] == pytest.approx(expected, abs=0.05)


def test_fusion_ifc_names_and_kinds(samples, tmp_path):
    fused = fuse([analyse_ifc(samples / "tower.ifc", "f", tmp_path, noop)])
    names = [f.name for f in fused.floors]
    assert names == ["Basement 01", "Ground Floor", "Floor 01", "Floor 02", "Floor 03", "Floor 04", "Floor 05",
                     "Floor 06", "Roof"]
    assert [f.level_index for f in fused.floors] == list(range(-1, 8))
    assert not fused.needs_review


def test_fusion_mesh_ground_from_elevation(samples, tmp_path):
    fused = fuse([analyse_mesh(samples / "tower.glb", "f", "model/gltf-binary", tmp_path, noop)])
    assert fused.floors[0].kind == "basement" and fused.floors[1].kind == "ground"


def test_fusion_photo_adds_estimated_roof_and_reports_conflict(samples, tmp_path):
    ifc = analyse_ifc(samples / "tower.ifc", "a", tmp_path, noop)
    ifc.levels = [c for c in ifc.levels if c.raw_label != "Roof"]
    photo = SourceResult(file_id="p", source_type="photo", floors_above_best=9, floors_above_range=(8, 10),
                         roof_level=True, levels=[LevelCandidate(order=30, raw_label="Roof", kind="roof", confidence=0.6)])
    fused = fuse([ifc, photo])
    assert fused.floors[-1].kind == "roof" and fused.floors[-1].state == "estimated"
    assert any("photo suggests 8–10" in c for c in fused.conflicts)
    assert fused.needs_review


def test_pdf_labels_without_ai(samples):
    res = analyse_pdf(samples / "drawings.pdf", "d", noop)
    labels = [c.raw_label for c in res.levels]
    assert "Basement" in labels and "Roof" in labels
    fused = fuse([res])
    assert [f.kind for f in fused.floors] == ["basement", "ground", "upper", "upper", "roof"]


def test_api_end_to_end(samples, tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path}/t.db")
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path / "files"))
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    import importlib

    import app.db
    import app.storage
    import app.pipeline
    import app.main
    for m in (app.db, app.storage, app.pipeline, app.main):
        importlib.reload(m)
    from fastapi.testclient import TestClient

    from tests_helpers import tiny_jpeg

    with TestClient(app.main.app) as client:
        assert client.get("/api/health").json()["vision_configured"] is False
        files = [("files", ("tower.ifc", (samples / "tower.ifc").read_bytes())),
                 ("files", ("facade.jpg", tiny_jpeg()))]
        r = client.post("/api/buildings", files=files, data={"name": "Tower A"})
        assert r.status_code == 201
        run_id, bid = r.json()["run_id"], r.json()["building_id"]
        for _ in range(200):
            run = client.get(f"/api/runs/{run_id}").json()
            if run["status"] in ("done", "failed"):
                break
            time.sleep(0.1)
        assert run["status"] == "done", run
        stages = [e["stage"] for e in run["events"] if e["kind"] == "stage_done"]
        assert stages == ["files", "structure", "levels", "extract", "visualize"]
        b = client.get(f"/api/buildings/{bid}").json()
        assert len(b["floors"]) == 9
        photo = next(f for f in b["files"] if f["filename"] == "facade.jpg")
        assert photo["status"] == "unavailable" and "not configured" in photo["notes"]
        f0 = b["floors"][3]
        assert client.get(f0["geometry_url"]).status_code == 200
        p = client.patch(f"/api/floors/{f0['id']}", json={"category": "residential", "name": "Sky Lobby"}).json()
        assert p["category"] == "residential" and p["name"] == "Sky Lobby"
        assert client.patch(f"/api/floors/{f0['id']}", json={"category": "castle"}).status_code == 400
        with client.stream("GET", f"/api/runs/{run_id}/events") as s:
            body = "".join(s.iter_text())
        assert "event: end" in body and "Analysis complete" in body

        # Adding a file later re-analyses the building and keeps the user's edits.
        r = client.post(f"/api/buildings/{bid}/files",
                        files=[("files", ("tower.glb", (samples / "tower.glb").read_bytes()))])
        assert r.status_code == 201, r.text
        run2 = r.json()["run_id"]
        for _ in range(200):
            run = client.get(f"/api/runs/{run2}").json()
            if run["status"] in ("done", "failed"):
                break
            time.sleep(0.1)
        assert run["status"] == "done", run
        b = client.get(f"/api/buildings/{bid}").json()
        assert len(b["files"]) == 3 and len(b["floors"]) == 9
        kept = next(f for f in b["floors"] if f["level_index"] == f0["level_index"])
        assert kept["name"] == "Sky Lobby" and kept["category"] == "residential"
        # The storey still carries its source evidence after the rebuild.
        assert len({e["source_file_id"] for e in kept["evidence"]}) >= 1
        # The same file again is refused rather than counted as a second source.
        r = client.post(f"/api/buildings/{bid}/files",
                        files=[("files", ("copy.glb", (samples / "tower.glb").read_bytes()))])
        assert r.status_code == 409 and "Already part" in r.json()["detail"]


def test_photo_without_key_asks_for_floor_count(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path}/t.db")
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path / "files"))
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    import importlib

    import app.db
    import app.storage
    import app.pipeline
    import app.main
    for m in (app.db, app.storage, app.pipeline, app.main):
        importlib.reload(m)
    from fastapi.testclient import TestClient

    from tests_helpers import tiny_jpeg

    with TestClient(app.main.app) as client:
        r = client.post("/api/buildings", files=[("files", ("towers.jpg", tiny_jpeg()))])
        run_id, bid = r.json()["run_id"], r.json()["building_id"]
        for _ in range(200):
            run = client.get(f"/api/runs/{run_id}").json()
            if run["status"] not in ("queued", "running"):
                break
            time.sleep(0.1)
        assert run["status"] == "needs_input", run
        assert any(e["kind"] == "needs_input" and "API key" in e["message"] for e in run["events"])
        b = client.get(f"/api/buildings/{bid}").json()
        assert b["status"] == "needs_input" and b["floors"] == []
        listed = next(x for x in client.get("/api/buildings").json() if x["id"] == bid)
        assert listed["latest_run_id"] == run_id

        assert client.post(f"/api/buildings/{bid}/manual-floors", json={"floors_above": 0}).status_code == 422
        b = client.post(f"/api/buildings/{bid}/manual-floors",
                        json={"floors_above": 25, "basements": 2, "roof": True}).json()
        assert b["status"] == "ready"
        names = [f["name"] for f in b["floors"]]
        assert names[:3] == ["Basement 02", "Basement 01", "Ground Floor"] and names[-1] == "Roof"
        assert len(names) == 28 and names[-2] == "Floor 24"
        assert all(f["state"] == "confirmed" and f["geometry_kind"] == "reconstructed" for f in b["floors"])

        assert client.delete(f"/api/buildings/{bid}").status_code == 204
        assert client.get(f"/api/buildings/{bid}").status_code == 404
        assert not (tmp_path / "files" / bid).exists()


def test_sample_residence_has_a_fitted_floor(tmp_path):
    from app.analysis.ifc import analyse_ifc
    from app.samples import make_residence

    p = tmp_path / "res.ifc"
    make_residence(p)
    out = tmp_path / "out"
    out.mkdir()
    res = analyse_ifc(p, "f", out, lambda *a: None)
    assert [lv.raw_label for lv in res.levels][:2] == ["B1", "Level 00"] and len(res.levels) == 9
    fitted = next(lv for lv in res.levels if lv.raw_label == "Level 03")
    names = {r["name"] for r in fitted.rooms}
    assert {"3.01 Bedroom", "3.04 Living · Kitchen", "Corridor", "Lift lobby"} <= names and len(names) == 15
    bath = next(r for r in fitted.rooms if r["name"] == "3.01 Bathroom")
    assert bath["area_m2"] == 6.0 and bath["x"] < 0 and bath["z"] < 0  # north-west in plan (IFC +y is plan -z)
    assert all(not lv.rooms for lv in res.levels if lv.raw_label != "Level 03")
    assert not res.notes  # every element sits on a storey


def test_sample_terraces_has_real_storeys(tmp_path):
    from app.analysis.ifc import analyse_ifc
    from app.samples_terraces import make_terraces

    p = tmp_path / "t.ifc"
    make_terraces(p)
    out = tmp_path / "out"
    out.mkdir()
    res = analyse_ifc(p, "f", out, lambda *a: None)
    labels = [lv.raw_label for lv in res.levels]
    assert labels[:3] == ["B1", "Level 00", "Level 01"] and labels[-1] == "Level 12" and len(labels) == 14
    assert all(lv.geometry_path for lv in res.levels) and not res.notes
    assert [lv.elevation_m for lv in res.levels][2:4] == [5.0, 8.3]


def test_unknown_sample_is_404():
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as client:
        assert client.post("/api/samples/nope").status_code == 404
