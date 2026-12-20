"""Generate test buildings: an IFC model with storeys, plus GLB and OBJ exports of the same geometry
without any storey information (to exercise slab-based floor detection).

Usage: python tests/fixtures/make_samples.py OUT_DIR
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import ifcopenshell
import ifcopenshell.api
import ifcopenshell.api.aggregate
import ifcopenshell.api.context
import ifcopenshell.api.geometry
import ifcopenshell.api.root
import ifcopenshell.api.spatial
import ifcopenshell.api.unit
import ifcopenshell.api.project
import trimesh

# (name, elevation m, height m, width m, depth m)
LEVELS = [
    ("B1", -3.6, 3.6, 36.0, 24.0),
    ("Level 00", 0.0, 5.0, 36.0, 24.0),
    ("Level 01", 5.0, 3.3, 36.0, 24.0),
    ("Level 02", 8.3, 3.3, 36.0, 24.0),
    ("Level 03", 11.6, 3.3, 24.0, 17.0),
    ("Level 04", 14.9, 3.3, 24.0, 17.0),
    ("Level 05", 18.2, 3.3, 24.0, 17.0),
    ("Level 06", 21.5, 3.3, 24.0, 17.0),
    ("Roof", 24.8, 3.0, 11.0, 8.0),
]
SLAB = 0.25
WALL = 0.3


def matrix(x=0.0, y=0.0, z=0.0, rot_z=0.0):
    m = np.eye(4)
    c, s = np.cos(rot_z), np.sin(rot_z)
    m[:3, :3] = [[c, -s, 0], [s, c, 0], [0, 0, 1]]
    m[:3, 3] = [x, y, z]
    return m


def make_ifc(path: Path) -> None:
    model = ifcopenshell.api.project.create_file(version="IFC4")
    project = ifcopenshell.api.root.create_entity(model, ifc_class="IfcProject", name="Sample Tower")
    length = ifcopenshell.api.unit.add_si_unit(model, unit_type="LENGTHUNIT")
    ifcopenshell.api.unit.assign_unit(model, units=[length])
    ctx = ifcopenshell.api.context.add_context(model, context_type="Model")
    body = ifcopenshell.api.context.add_context(
        model, context_type="Model", context_identifier="Body", target_view="MODEL_VIEW", parent=ctx
    )
    site = ifcopenshell.api.root.create_entity(model, ifc_class="IfcSite", name="Site")
    building = ifcopenshell.api.root.create_entity(model, ifc_class="IfcBuilding", name="Sample Tower")
    ifcopenshell.api.aggregate.assign_object(model, relating_object=project, products=[site])
    ifcopenshell.api.aggregate.assign_object(model, relating_object=site, products=[building])

    for name, elev, h, w, d in LEVELS:
        storey = ifcopenshell.api.root.create_entity(model, ifc_class="IfcBuildingStorey", name=name)
        storey.Elevation = elev
        ifcopenshell.api.geometry.edit_object_placement(model, product=storey, matrix=matrix(z=elev))
        ifcopenshell.api.aggregate.assign_object(model, relating_object=building, products=[storey])
        products = []

        slab = ifcopenshell.api.root.create_entity(model, ifc_class="IfcSlab", name=f"{name} slab")
        rep = ifcopenshell.api.geometry.add_slab_representation(
            model, context=body, depth=SLAB,
            polyline=[(-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2)],
        )
        ifcopenshell.api.geometry.assign_representation(model, product=slab, representation=rep)
        ifcopenshell.api.geometry.edit_object_placement(model, product=slab, matrix=matrix(z=elev))
        products.append(slab)

        wall_h = h - SLAB
        for (x, y, rot, length_) in [
            (-w / 2, -d / 2, 0.0, w), (w / 2, -d / 2, np.pi / 2, d),
            (w / 2, d / 2, np.pi, w), (-w / 2, d / 2, -np.pi / 2, d),
        ]:
            wall = ifcopenshell.api.root.create_entity(model, ifc_class="IfcWall", name=f"{name} wall")
            rep = ifcopenshell.api.geometry.add_wall_representation(
                model, context=body, length=length_, height=wall_h, thickness=WALL
            )
            ifcopenshell.api.geometry.assign_representation(model, product=wall, representation=rep)
            ifcopenshell.api.geometry.edit_object_placement(
                model, product=wall, matrix=matrix(x, y, elev + SLAB, rot)
            )
            products.append(wall)
        ifcopenshell.api.spatial.assign_container(model, relating_structure=storey, products=products)

    model.write(str(path))


def make_mesh(glb_path: Path, obj_path: Path) -> None:
    """Same massing as plain boxes in one unnamed mesh, Y-up, with slabs between floors."""
    parts = []
    for _name, elev, h, w, d in LEVELS:
        slab = trimesh.creation.box(extents=[w, SLAB, d])
        slab.apply_translation([0, elev + SLAB / 2, 0])
        parts.append(slab)
        wall_h = h - SLAB
        for ext, pos in [
            ([w, wall_h, WALL], [0, elev + SLAB + wall_h / 2, -d / 2]),
            ([w, wall_h, WALL], [0, elev + SLAB + wall_h / 2, d / 2]),
            ([WALL, wall_h, d], [-w / 2, elev + SLAB + wall_h / 2, 0]),
            ([WALL, wall_h, d], [w / 2, elev + SLAB + wall_h / 2, 0]),
        ]:
            b = trimesh.creation.box(extents=ext)
            b.apply_translation(pos)
            parts.append(b)
    top = LEVELS[-1]
    lid = trimesh.creation.box(extents=[top[3], SLAB, top[4]])
    lid.apply_translation([0, top[1] + top[2] + SLAB / 2, 0])
    parts.append(lid)
    mesh = trimesh.util.concatenate(parts)
    mesh.export(glb_path)
    mesh.export(obj_path)


if __name__ == "__main__":
    out = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
    out.mkdir(parents=True, exist_ok=True)
    make_ifc(out / "sample_tower.ifc")
    make_mesh(out / "sample_tower.glb", out / "sample_tower.obj")
    print("wrote", *sorted(p.name for p in out.iterdir()))
