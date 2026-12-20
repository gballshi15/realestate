"""IFC models: storeys come straight from IfcBuildingStorey, geometry is exported per storey."""
from __future__ import annotations

import multiprocessing
import tempfile
import zipfile
from collections import defaultdict
from pathlib import Path

import numpy as np
import trimesh

from .geom import convex_hull_2d, parse_level_label
from .types import Emit, LevelCandidate, SourceResult

SKIP_CLASSES = {"IfcSpace", "IfcOpeningElement", "IfcVirtualElement", "IfcAnnotation", "IfcGrid", "IfcSite"}


def _open(path: Path):
    import ifcopenshell

    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            name = next(n for n in z.namelist() if n.lower().endswith(".ifc"))
            tmp = Path(tempfile.mkdtemp()) / "model.ifc"
            tmp.write_bytes(z.read(name))
            return ifcopenshell.open(str(tmp))
    return ifcopenshell.open(str(path))


def _storey_of(element, cache: dict):
    import ifcopenshell.util.element as ue

    if element.id() in cache:
        return cache[element.id()]
    node, result = element, None
    for _ in range(8):
        container = ue.get_container(node) or ue.get_aggregate(node)
        if container is None:
            break
        if container.is_a("IfcBuildingStorey"):
            result = container
            break
        node = container
    cache[element.id()] = result
    return result


def analyse_ifc(path: Path, file_id: str, out_dir: Path, emit: Emit) -> SourceResult:
    import ifcopenshell.geom
    import ifcopenshell.util.unit

    model = _open(path)
    scale = ifcopenshell.util.unit.calculate_unit_scale(model)
    storeys = list(model.by_type("IfcBuildingStorey"))
    res = SourceResult(file_id=file_id, source_type="ifc", material="bim_model", complete=True)
    if not storeys:
        res.status = "not_used"
        res.summary = "IFC model has no building storeys"
        res.complete = False
        return res
    emit("identify", f"IFC {model.schema}: {len(storeys)} storeys, {len(model.by_type('IfcProduct'))} products", None)

    # Geometry, grouped per storey, converted from IFC Z-up to glTF Y-up: (x, y, z) -> (x, z, -y)
    settings = ifcopenshell.geom.settings()
    settings.set("use-world-coords", True)
    groups: dict[int, list[trimesh.Trimesh]] = defaultdict(list)
    unassigned = 0
    cache: dict = {}
    it = ifcopenshell.geom.iterator(settings, model, max(1, multiprocessing.cpu_count() - 1))
    if it.initialize():
        while True:
            shape = it.get()
            element = model.by_id(shape.id)
            if element.is_a() not in SKIP_CLASSES:
                g = shape.geometry
                verts = np.asarray(g.verts, dtype=np.float64).reshape(-1, 3)
                faces = np.asarray(g.faces, dtype=np.int64).reshape(-1, 3)
                if len(faces):
                    verts = np.column_stack([verts[:, 0], verts[:, 2], -verts[:, 1]])
                    colors = np.full((len(faces), 4), _default_colour(element), dtype=np.uint8)
                    mats, ids = g.materials, np.asarray(g.material_ids)
                    for i, mat in enumerate(mats):
                        try:
                            if mat.name == element.is_a() or mat.name.startswith("surface-style-"):
                                continue  # IfcOpenShell's placeholder, not a style the author set
                            d = mat.diffuse
                            alpha = 1.0 - float(mat.transparency or 0.0) if mat.has_transparency else 1.0
                            colors[ids == i] = [int(d.r() * 255), int(d.g() * 255), int(d.b() * 255), int(alpha * 255)]
                        except Exception:  # noqa: BLE001 - colour is cosmetic
                            pass
                    mesh = trimesh.Trimesh(vertices=verts, faces=faces, face_colors=colors, process=False)
                    mesh.metadata["ifc_class"] = element.is_a()
                    storey = _storey_of(element, cache)
                    if storey is None:
                        unassigned += 1
                    else:
                        groups[storey.id()].append(mesh)
            if not it.next():
                break

    # Centre the model on its plan bounding box; keep heights as authored.
    all_v = [m.vertices for ms in groups.values() for m in ms]
    offset = np.zeros(3)
    if all_v:
        v = np.vstack(all_v)
        offset = np.array([(v[:, 0].min() + v[:, 0].max()) / 2, 0.0, (v[:, 2].min() + v[:, 2].max()) / 2])

    rows = []
    for s in storeys:
        elev = s.Elevation
        if elev is None and s.ObjectPlacement is not None:
            import ifcopenshell.util.placement as up

            elev = float(up.get_local_placement(s.ObjectPlacement)[2, 3]) / scale if scale else 0.0
        elev_m = float(elev or 0.0) * scale
        meshes = groups.get(s.id(), [])
        rows.append((elev_m, s, meshes))
    rows.sort(key=lambda r: r[0])

    for i, (elev_m, s, meshes) in enumerate(rows):
        label = s.Name or s.LongName or f"Storey {i + 1}"
        kind, _ = parse_level_label(label)
        geom_path = None
        outline = None
        top = None
        if meshes:
            mesh = trimesh.util.concatenate(meshes)
            mesh.apply_translation(-offset)
            outline = convex_hull_2d(mesh.vertices[:, [0, 2]])
            top = float(mesh.vertices[:, 1].max())
            geom_path = str(out_dir / f"{file_id}_storey_{s.id()}.glb")
            mesh.unmerge_vertices()  # flat shading: IFC solids have hard edges
            mesh.export(geom_path)
        nxt = rows[i + 1][0] if i + 1 < len(rows) else None
        height = (nxt - elev_m) if nxt is not None else (max(top - elev_m, 2.5) if top is not None else 3.0)
        n_elems = len(meshes)
        if kind != "roof" and nxt is None and meshes:
            # A top storey that only holds roof elements is the roof level.
            names = {m.metadata.get("ifc_class") for m in meshes}
            if names == {"IfcRoof"}:
                kind = "roof"
        res.levels.append(
            LevelCandidate(
                order=elev_m,
                raw_label=label,
                kind=kind,  # basement/ground decided by fusion from elevation when None
                elevation_m=round(elev_m, 3),
                height_m=round(float(height), 3),
                outline=outline,
                geometry_path=geom_path,
                method="ifc_storey",
                detail=f"IfcBuildingStorey “{label}”, elevation {elev_m:+.2f} m, {n_elems} elements",
                confidence=0.98 if meshes else 0.85,
                state="detected",
            )
        )
    if unassigned:
        res.notes.append(f"{unassigned} elements are not assigned to a storey and are not shown.")
    res.summary = f"{len(storeys)} storeys read from {model.schema}"
    return res


# Neutral architectural palette for elements the model gives no surface style.
_PALETTE = {
    "IfcSlab": (232, 228, 220, 255),
    "IfcRoof": (226, 222, 214, 255),
    "IfcWall": (245, 243, 238, 255),
    "IfcWallStandardCase": (245, 243, 238, 255),
    "IfcCurtainWall": (190, 203, 212, 170),
    "IfcWindow": (190, 203, 212, 150),
    "IfcPlate": (190, 203, 212, 170),
    "IfcDoor": (205, 196, 182, 255),
    "IfcColumn": (238, 236, 231, 255),
    "IfcBeam": (238, 236, 231, 255),
    "IfcStair": (225, 221, 213, 255),
    "IfcRailing": (120, 118, 114, 255),
}


def _default_colour(element) -> tuple[int, int, int, int]:
    return _PALETTE.get(element.is_a(), (236, 233, 227, 255))
