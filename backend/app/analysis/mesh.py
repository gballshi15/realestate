"""GLB / GLTF / OBJ models: find floors from node names, else from horizontal slab surfaces,
then cut the original geometry into one GLB per floor band."""
from __future__ import annotations

import re
import tempfile
import zipfile
from pathlib import Path

import numpy as np
import trimesh

from .geom import convex_hull_2d, parse_level_label
from .types import Emit, LevelCandidate, SourceResult

LEVEL_NAME = re.compile(
    r"(level|lvl|floor|storey|story|etage|geschoss|basement|ground|roof|\bl\s?-?\d+\b|\bb\d+\b|\bgf\b|\bf\d+\b)", re.I
)


def _load(path: Path, mime: str | None) -> trimesh.Scene:
    if zipfile.is_zipfile(path):
        tmp = Path(tempfile.mkdtemp())
        with zipfile.ZipFile(path) as z:
            for n in z.namelist():
                target = (tmp / n).resolve()
                if tmp in target.parents and not n.endswith("/"):
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(z.read(n))
        main = next(p for p in tmp.rglob("*") if p.suffix.lower() in (".glb", ".gltf", ".obj"))
        return trimesh.load(str(main), force="scene")
    file_type = {"model/gltf-binary": "glb", "model/gltf+json": "gltf", "model/obj": "obj"}.get(mime or "", None)
    return trimesh.load(str(path), file_type=file_type, force="scene")


def _world_meshes(scene: trimesh.Scene) -> list[tuple[str, trimesh.Trimesh]]:
    out = []
    for node in scene.graph.nodes_geometry:
        transform, geom_name = scene.graph[node]
        geom = scene.geometry.get(geom_name)
        if not isinstance(geom, trimesh.Trimesh) or len(geom.faces) == 0:
            continue
        m = geom.copy()
        m.apply_transform(transform)
        out.append((str(node), m))
    return out


def _unit_scale(height: float) -> float:
    """Guess units from overall height: buildings are rarely taller than 1000 m."""
    if height > 20000:
        return 0.001  # millimetres
    if height > 1500:
        return 0.01  # centimetres
    if height > 400:
        return 0.3048 if height < 3000 else 0.001  # feet, most likely
    return 1.0


def slab_levels(meshes: list[trimesh.Trimesh], min_gap: float = 2.2) -> tuple[list[float], np.ndarray, np.ndarray]:
    """Heights of horizontal slab surfaces, found as peaks of upward-facing area by height."""
    normals = np.vstack([m.face_normals for m in meshes])
    areas = np.concatenate([m.area_faces for m in meshes])
    centers = np.vstack([m.triangles_center for m in meshes])
    up = normals[:, 1] > 0.95
    if not up.any():
        return [], np.array([]), np.array([])
    y = centers[up, 1]
    a = areas[up]
    lo, hi = float(centers[:, 1].min()), float(centers[:, 1].max())
    bins = np.arange(lo - 0.1, hi + 0.2, 0.1)
    hist, edges = np.histogram(y, bins=bins, weights=a)
    footprint = hist.max()
    threshold = footprint * 0.05
    peaks: list[float] = []
    for i in np.argsort(-hist):
        if hist[i] < threshold:
            break
        if (i > 0 and hist[i - 1] > hist[i]) or (i + 1 < len(hist) and hist[i + 1] > hist[i]):
            continue  # not a local maximum
        c = float((edges[i] + edges[i + 1]) / 2)
        near = np.abs(y - c) <= 0.15
        h = float(np.average(y[near], weights=a[near])) if near.any() else c
        if all(abs(h - p) >= min_gap for p in peaks):
            peaks.append(round(h, 3))
    return sorted(peaks), hist, edges


def analyse_mesh(path: Path, file_id: str, mime: str | None, out_dir: Path, emit: Emit) -> SourceResult:
    res = SourceResult(file_id=file_id, source_type="mesh", material="3d_model", complete=True)
    scene = _load(path, mime)
    meshes = _world_meshes(scene)
    if not meshes:
        res.status, res.complete, res.summary = "not_used", False, "No geometry found in the model"
        return res

    all_v = np.vstack([m.vertices for _, m in meshes])
    scale = _unit_scale(float(np.ptp(all_v[:, 1])))
    offset = np.array([(all_v[:, 0].min() + all_v[:, 0].max()) / 2, 0.0, (all_v[:, 2].min() + all_v[:, 2].max()) / 2])
    for _, m in meshes:
        m.apply_translation(-offset)
        if scale != 1.0:
            m.apply_scale(scale)
    all_v = np.vstack([m.vertices for _, m in meshes])
    ymin, ymax = float(all_v[:, 1].min()), float(all_v[:, 1].max())
    emit("identify", f"3D model: {len(meshes)} parts, {sum(len(m.faces) for _, m in meshes):,} triangles, "
         f"{ymax - ymin:.1f} m tall" + (f" (units scaled ×{scale})" if scale != 1.0 else ""), None)

    # 1) Named levels: nodes whose names look like storeys.
    named: dict[str, list[trimesh.Trimesh]] = {}
    for name, m in meshes:
        if LEVEL_NAME.search(name):
            named.setdefault(name, []).append(m)
    if len(named) >= 2 and sum(len(v) for v in named.values()) >= len(meshes) * 0.6:
        bands = []
        for name, ms in named.items():
            mesh = trimesh.util.concatenate(ms)
            bands.append((float(mesh.vertices[:, 1].min()), name, mesh))
        bands.sort(key=lambda b: b[0])
        for i, (y0, name, mesh) in enumerate(bands):
            kind, _ = parse_level_label(name)
            y1 = bands[i + 1][0] if i + 1 < len(bands) else float(mesh.vertices[:, 1].max())
            gp = str(out_dir / f"{file_id}_level_{i}.glb")
            mesh.export(gp)
            res.levels.append(LevelCandidate(
                order=y0, raw_label=name, kind=kind, elevation_m=round(y0, 3), height_m=round(max(y1 - y0, 0.5), 3),
                outline=convex_hull_2d(mesh.vertices[:, [0, 2]]), geometry_path=gp, method="mesh_node_name",
                detail=f"Model part named “{name}”", confidence=0.9, state="detected",
            ))
        res.summary = f"{len(bands)} levels from model part names"
        return res

    # 2) Slab surfaces.
    peaks, _, _ = slab_levels([m for _, m in meshes])
    if len(peaks) < 2:
        res.complete = False
        res.status = "used"
        res.summary = "No repeating floor slabs found; the model is shown whole as one level"
        whole = trimesh.util.concatenate([m for _, m in meshes])
        gp = str(out_dir / f"{file_id}_whole.glb")
        whole.export(gp)
        res.levels.append(LevelCandidate(
            order=ymin, raw_label=None, elevation_m=round(ymin, 3), height_m=round(ymax - ymin, 3),
            outline=convex_hull_2d(whole.vertices[:, [0, 2]]), geometry_path=gp, method="mesh_whole",
            detail="No slabs detected", confidence=0.3, state="estimated",
        ))
        return res

    # A slab top within 0.6 m of the very top is the roof surface, not a floor.
    if ymax - peaks[-1] < 0.6:
        roof_surface = peaks.pop()
        has_roof_level = False
    else:
        roof_surface = None
        has_roof_level = True  # geometry continues above the last slab (plant, parapet, penthouse)
    bounds = peaks + [roof_surface if roof_surface is not None else ymax]
    # Geometry below the first slab (footings, terrain) joins the first band.
    spacing = np.diff(bounds)
    regular = float(np.median(spacing)) if len(spacing) else 3.0
    emit("detect", f"Found {len(peaks)} slab levels, typical spacing {regular:.2f} m", None)

    for i in range(len(bounds) - 1):
        y0, y1 = bounds[i], bounds[i + 1]
        lo = ymin - 1 if i == 0 else y0
        parts = []
        for _, m in meshes:
            piece = m.slice_plane([0, lo, 0], [0, 1, 0], cap=False) if lo > m.vertices[:, 1].min() else m
            if piece is None or len(piece.faces) == 0:
                continue
            if i < len(bounds) - 2 and y1 < piece.vertices[:, 1].max():
                piece = piece.slice_plane([0, y1, 0], [0, -1, 0], cap=False)
            if piece is not None and len(piece.faces):
                parts.append(piece)
        if not parts:
            continue
        band = trimesh.util.concatenate(parts)
        gp = str(out_dir / f"{file_id}_band_{i}.glb")
        band.export(gp)
        h = y1 - y0
        is_roof = has_roof_level and i == len(bounds) - 2
        odd = abs(h - regular) > 0.6 and not is_roof
        if is_roof:
            res.levels.append(LevelCandidate(
                order=y0, raw_label="Roof", kind="roof", elevation_m=round(y0, 3), height_m=round(h, 3),
                outline=convex_hull_2d(band.vertices[:, [0, 2]]), geometry_path=gp, method="mesh_slab_histogram",
                detail=f"Geometry above the top slab ({h:.1f} m tall)", confidence=0.6, state="estimated",
            ))
            continue
        res.levels.append(LevelCandidate(
            order=y0, raw_label=None, elevation_m=round(y0, 3), height_m=round(h, 3),
            outline=convex_hull_2d(band.vertices[:, [0, 2]]), geometry_path=gp, method="mesh_slab_histogram",
            detail=f"Slab surface at {y0:+.2f} m, {h:.2f} m to the next" + (" (unusual height)" if odd else ""),
            confidence=0.8 if not odd else 0.65, state="detected",
        ))
    # A much smaller top level (plant room, penthouse box) is most likely a rooftop structure.
    if not has_roof_level and len(res.levels) >= 3 and res.levels[-1].outline and res.levels[-2].outline:
        top, below = res.levels[-1], res.levels[-2]
        if _area(top.outline) < 0.4 * _area(below.outline):
            top.kind, top.raw_label, top.state, top.confidence = "roof", "Roof", "estimated", 0.55
            top.detail += "; footprint under 40% of the level below, so treated as a rooftop structure"
    res.summary = f"{len(res.levels)} levels from slab surfaces in the model"
    res.notes.append("Ground level was not marked in the model; the lowest slab is treated as the ground floor "
                     "unless it is below 0 m.")
    return res


def _area(outline) -> float:
    pts = np.asarray(outline, dtype=float)
    x, y = pts[:, 0], pts[:, 1]
    return float(abs(np.dot(x, np.roll(y, 1)) - np.dot(y, np.roll(x, 1))) / 2)
