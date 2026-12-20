"""Example building with one fitted-out floor, so a new user can try the whole app without files of their own.

`make_residence(path)` writes an IFC4 model: a basement and lobby podium, a seven-storey tower with a glazed
facade, and a roof. Level 03 is fully laid out: four apartments off a central corridor, a stair and lift core,
interior walls with door openings, bathrooms, furniture and named rooms (IfcSpace). The model goes through the
normal analysis pipeline like any upload.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

SLAB = 0.25
EXT = 0.3  # exterior wall thickness
INT = 0.12  # interior partition thickness
FITTED = "Level 03"

# name, elevation, storey height, width (x), depth (y), kind of envelope
LEVELS = [
    ("B1", -3.6, 3.6, 36.0, 24.0, "solid"),
    ("Level 00", 0.0, 4.5, 36.0, 24.0, "glazed"),
    ("Level 01", 4.5, 3.3, 24.0, 17.0, "glazed"),
    ("Level 02", 7.8, 3.3, 24.0, 17.0, "glazed"),
    ("Level 03", 11.1, 3.3, 24.0, 17.0, "glazed"),
    ("Level 04", 14.4, 3.3, 24.0, 17.0, "glazed"),
    ("Level 05", 17.7, 3.3, 24.0, 17.0, "glazed"),
    ("Level 06", 21.0, 3.3, 24.0, 17.0, "glazed"),
    ("Roof", 24.3, 1.4, 24.0, 17.0, "parapet"),
]


def _matrix(x=0.0, y=0.0, z=0.0, rot=0.0):
    m = np.eye(4)
    c, s = np.cos(rot), np.sin(rot)
    m[:3, :3] = [[c, -s, 0], [s, c, 0], [0, 0, 1]]
    m[:3, 3] = [x, y, z]
    return m


class _Builder:
    def __init__(self, name: str):
        import ifcopenshell.api.aggregate
        import ifcopenshell.api.context
        import ifcopenshell.api.project
        import ifcopenshell.api.root
        import ifcopenshell.api.unit

        api = ifcopenshell.api
        self.m = api.project.create_file(version="IFC4")
        project = api.root.create_entity(self.m, ifc_class="IfcProject", name=name)
        api.unit.assign_unit(self.m, units=[api.unit.add_si_unit(self.m, unit_type="LENGTHUNIT")])
        ctx = api.context.add_context(self.m, context_type="Model")
        self.body = api.context.add_context(self.m, context_type="Model", context_identifier="Body",
                                            target_view="MODEL_VIEW", parent=ctx)
        site = api.root.create_entity(self.m, ifc_class="IfcSite", name="Site")
        self.building = api.root.create_entity(self.m, ifc_class="IfcBuilding", name=name)
        api.aggregate.assign_object(self.m, relating_object=project, products=[site])
        api.aggregate.assign_object(self.m, relating_object=site, products=[self.building])
        self.items: list = []

    def storey(self, name: str, elev: float):
        import ifcopenshell.api.aggregate
        import ifcopenshell.api.geometry
        import ifcopenshell.api.root

        s = ifcopenshell.api.root.create_entity(self.m, ifc_class="IfcBuildingStorey", name=name)
        s.Elevation = elev
        ifcopenshell.api.geometry.edit_object_placement(self.m, product=s, matrix=_matrix(z=elev))
        ifcopenshell.api.aggregate.assign_object(self.m, relating_object=self.building, products=[s])
        return s

    def box(self, cls: str, name: str, x: float, y: float, z: float, lx: float, ly: float, h: float, rot=0.0):
        """A box `lx` long along the placement's x axis, `ly` deep to its left, `h` high, from (x, y, z)."""
        import ifcopenshell.api.geometry
        import ifcopenshell.api.root

        if lx <= 0.01 or ly <= 0.005 or h <= 0.005:
            return None
        e = ifcopenshell.api.root.create_entity(self.m, ifc_class=cls, name=name)
        rep = ifcopenshell.api.geometry.add_wall_representation(self.m, context=self.body, length=lx, height=h,
                                                                thickness=ly)
        ifcopenshell.api.geometry.assign_representation(self.m, product=e, representation=rep)
        ifcopenshell.api.geometry.edit_object_placement(self.m, product=e, matrix=_matrix(x, y, z, rot))
        self.items.append(e)
        return e

    def rect(self, cls: str, name: str, x0: float, y0: float, x1: float, y1: float, z: float, h: float):
        return self.box(cls, name, min(x0, x1), min(y0, y1), z, abs(x1 - x0), abs(y1 - y0), h)

    def slab(self, name: str, w: float, d: float, z: float, cx: float = 0.0, cy: float = 0.0):
        import ifcopenshell.api.geometry
        import ifcopenshell.api.root

        e = ifcopenshell.api.root.create_entity(self.m, ifc_class="IfcSlab", name=name)
        rep = ifcopenshell.api.geometry.add_slab_representation(
            self.m, context=self.body, depth=SLAB,
            polyline=[(-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2)])
        ifcopenshell.api.geometry.assign_representation(self.m, product=e, representation=rep)
        ifcopenshell.api.geometry.edit_object_placement(self.m, product=e, matrix=_matrix(cx, cy, z))
        self.items.append(e)

    def space(self, storey, name: str, x0: float, y0: float, x1: float, y1: float, z: float):
        import ifcopenshell.api.aggregate
        import ifcopenshell.api.geometry
        import ifcopenshell.api.root

        e = ifcopenshell.api.root.create_entity(self.m, ifc_class="IfcSpace", name=name)
        e.LongName = name
        rep = ifcopenshell.api.geometry.add_wall_representation(self.m, context=self.body, length=abs(x1 - x0),
                                                                height=2.6, thickness=abs(y1 - y0))
        ifcopenshell.api.geometry.assign_representation(self.m, product=e, representation=rep)
        ifcopenshell.api.geometry.edit_object_placement(self.m, product=e, matrix=_matrix(min(x0, x1), min(y0, y1), z))
        ifcopenshell.api.aggregate.assign_object(self.m, relating_object=storey, products=[e])

    def contain(self, storey):
        import ifcopenshell.api.spatial

        if self.items:
            ifcopenshell.api.spatial.assign_container(self.m, relating_structure=storey, products=self.items)
        self.items = []


def _envelope(b: _Builder, name: str, w: float, d: float, z: float, h: float, kind: str,
              cx: float = 0.0, cy: float = 0.0) -> None:
    """Four sides, counter-clockwise, so each side's inside is to its left. Centred on (cx, cy)."""
    wall_h = h - SLAB if kind != "parapet" else h
    sides = [(cx - w / 2, cy - d / 2, 0.0, w), (cx + w / 2, cy - d / 2, np.pi / 2, d),
             (cx + w / 2, cy + d / 2, np.pi, w), (cx - w / 2, cy + d / 2, -np.pi / 2, d)]
    for x, y, rot, length in sides:
        c, s = np.cos(rot), np.sin(rot)

        def at(t: float):  # point `t` metres along this side
            return x + c * t, y + s * t

        if kind in ("solid", "parapet"):
            b.box("IfcWall", f"{name} wall", x, y, z, length, EXT, wall_h, rot)
            continue
        sill, head = 0.9, min(2.75, wall_h - 0.25)
        b.box("IfcWall", f"{name} spandrel", x, y, z, length, EXT, sill, rot)
        b.box("IfcWall", f"{name} header", x, y, z + head, length, EXT, wall_h - head, rot)
        bays = max(1, round(length / 3.0))
        bay = length / bays
        for i in range(bays + 1):
            t = min(max(i * bay - 0.2, 0.0), length - 0.4)
            px, py = at(t)
            b.box("IfcColumn", f"{name} mullion", px, py, z + sill, 0.4, EXT, head - sill, rot)
            if i < bays:
                gx, gy = at(t + 0.4)
                ix, iy = gx - s * (EXT / 2 - 0.03), gy + c * (EXT / 2 - 0.03)
                b.box("IfcWindow", f"{name} glazing", ix, iy, z + sill, bay - 0.4, 0.06, head - sill, rot)


def _wall_x(b, x, y0, y1, z, h, gaps=()):
    """Partition along y at a fixed x, with door openings `gaps` as (y_from, y_to)."""
    edges = [y0] + [v for g in sorted(gaps) for v in g] + [y1]
    for a, c in zip(edges[0::2], edges[1::2]):
        b.rect("IfcWall", "Partition", x - INT / 2, a, x + INT / 2, c, z, h)


def _wall_y(b, y, x0, x1, z, h, gaps=()):
    edges = [x0] + [v for g in sorted(gaps) for v in g] + [x1]
    for a, c in zip(edges[0::2], edges[1::2]):
        b.rect("IfcWall", "Partition", a, y - INT / 2, c, y + INT / 2, z, h)


def _fit_out(b: _Builder, storey, z: float, h: float) -> None:
    """Level 03: four apartments, a corridor and a stair/lift core. Plan: x from -11.7 to 11.7, y from -8.2 to 8.2."""
    wh = h - SLAB
    f = z + SLAB  # finished floor level

    # Corridor (y -1..1), party wall in the north, core walls in the south.
    _wall_y(b, 1.0, -11.7, 11.7, f, wh, gaps=[(-1.2, -0.2), (0.2, 1.2)])
    _wall_y(b, -1.0, -11.7, 11.7, f, wh, gaps=[(-4.4, -3.4), (-2.3, 2.3), (3.4, 4.4)])
    _wall_x(b, 0.0, 1.0, 8.2, f, wh)
    _wall_x(b, -2.5, -8.2, -1.0, f, wh)
    _wall_x(b, 2.5, -8.2, -1.0, f, wh)
    _wall_x(b, 0.0, -8.2, -3.6, f, wh)

    def furniture(cls, name, x0, y0, x1, y1, height, mirror):
        sx = -1 if mirror else 1
        b.rect(cls, name, sx * x0, y0, sx * x1, y1, f, height)

    for mirror, apt in ((False, "3.01"), (True, "3.02")):  # north apartments, 3.02 mirrors 3.01
        sx = -1 if mirror else 1
        _wall_x(b, sx * -7.0, 1.0, 8.2, f, wh, gaps=[(4.0, 4.9)])  # bedroom
        _wall_x(b, sx * -4.5, 1.0, 3.4, f, wh)  # bathroom
        _wall_y(b, 3.4, *sorted((sx * -7.0, sx * -4.5)), f, wh,
                gaps=[tuple(sorted((sx * -6.0, sx * -5.2)))])
        furniture("IfcFurniture", "Bed", -11.0, 5.9, -9.4, 8.0, 0.5, mirror)
        furniture("IfcFurniture", "Wardrobe", -11.7, 1.2, -11.1, 3.6, 2.1, mirror)
        furniture("IfcSanitaryTerminal", "Shower", -6.9, 1.1, -6.0, 2.0, 0.1, mirror)
        furniture("IfcSanitaryTerminal", "WC", -5.2, 1.1, -4.8, 1.8, 0.4, mirror)
        furniture("IfcSanitaryTerminal", "Basin", -6.9, 2.5, -6.45, 3.2, 0.85, mirror)
        furniture("IfcFurniture", "Kitchen", -4.3, 1.1, -1.5, 1.7, 0.9, mirror)
        furniture("IfcFurniture", "Dining table", -3.6, 3.0, -1.8, 3.9, 0.75, mirror)
        furniture("IfcCovering", "Rug", -6.7, 5.4, -3.9, 7.1, 0.01, mirror)
        furniture("IfcFurniture", "Sofa", -6.6, 7.25, -4.2, 8.1, 0.8, mirror)
        furniture("IfcFurniture", "Coffee table", -5.9, 6.0, -4.9, 6.6, 0.4, mirror)
        rooms = [("Bedroom", -11.7, 1.0, -7.0, 8.2), ("Bathroom", -7.0, 1.0, -4.5, 3.4),
                 ("Living · Kitchen", -7.0, 3.4, 0.0, 8.2)]
        for room, x0, y0, x1, y1 in rooms:
            b.space(storey, f"{apt} {room}", sx * x0, y0, sx * x1, y1, f)

    for mirror, apt in ((False, "3.03"), (True, "3.04")):  # south apartments either side of the core
        sx = -1 if mirror else 1
        _wall_x(b, sx * -7.5, -8.2, -1.0, f, wh, gaps=[(-2.9, -2.0)])  # bedroom
        _wall_x(b, sx * -5.0, -3.4, -1.0, f, wh)  # bathroom
        _wall_y(b, -3.4, *sorted((sx * -7.5, sx * -5.0)), f, wh,
                gaps=[tuple(sorted((sx * -6.6, sx * -5.8)))])
        furniture("IfcFurniture", "Bed", -11.0, -8.1, -9.4, -6.0, 0.5, mirror)
        furniture("IfcFurniture", "Wardrobe", -11.7, -3.6, -11.1, -1.2, 2.1, mirror)
        furniture("IfcSanitaryTerminal", "Shower", -7.4, -2.0, -6.5, -1.1, 0.1, mirror)
        furniture("IfcSanitaryTerminal", "WC", -5.6, -1.8, -5.2, -1.1, 0.4, mirror)
        furniture("IfcSanitaryTerminal", "Basin", -7.4, -3.3, -6.95, -2.6, 0.85, mirror)
        furniture("IfcFurniture", "Kitchen", -3.2, -7.8, -2.6, -4.6, 0.9, mirror)
        furniture("IfcFurniture", "Dining table", -4.6, -6.6, -3.7, -4.8, 0.75, mirror)
        furniture("IfcCovering", "Rug", -7.2, -7.9, -5.0, -5.1, 0.01, mirror)
        furniture("IfcFurniture", "Sofa", -7.35, -7.6, -6.5, -5.4, 0.8, mirror)
        furniture("IfcFurniture", "Coffee table", -6.0, -7.0, -5.4, -6.0, 0.4, mirror)
        rooms = [("Bedroom", -11.7, -8.2, -7.5, -1.0), ("Bathroom", -7.5, -3.4, -5.0, -1.0),
                 ("Living · Kitchen", -7.5, -8.2, -2.5, -3.4)]
        for room, x0, y0, x1, y1 in rooms:
            b.space(storey, f"{apt} {room}", sx * x0, y0, sx * x1, y1, f)

    # Core: a straight stair rising north, and a lift.
    for i in range(12):
        y0 = -8.0 + i * 0.3
        b.rect("IfcStair", "Stair step", -2.3, y0, -0.2, y0 + 0.3, f, 0.18 * (i + 1))
    b.rect("IfcTransportElement", "Lift car", 0.3, -8.0, 2.2, -5.9, f, 2.4)
    b.space(storey, "Corridor", -11.7, -1.0, 11.7, 1.0, f)
    b.space(storey, "Stair", -2.5, -8.2, 0.0, -3.6, f)
    b.space(storey, "Lift lobby", 0.0, -8.2, 2.5, -1.0, f)


def make_residence(path: Path) -> None:
    b = _Builder("Harbour Residence")
    for name, elev, h, w, d, kind in LEVELS:
        storey = b.storey(name, elev)
        b.slab(f"{name} slab", w, d, elev)
        _envelope(b, name, w, d, elev + (SLAB if kind == "parapet" else 0.0), h, kind)
        if name == FITTED:
            _fit_out(b, storey, elev, h)
        elif kind != "parapet":
            # The other floors keep the stair and lift core walls, so the tower reads as one building.
            for x in (-2.5, 2.5):
                b.rect("IfcWall", "Core wall", x - INT / 2, -8.2, x + INT / 2, -1.0, elev + SLAB, h - SLAB)
        else:
            b.rect("IfcBuildingElementProxy", "Plant room", -3.0, -2.0, 3.0, 2.0, elev + SLAB, 2.6)
        b.contain(storey)
    b.m.write(str(path))
