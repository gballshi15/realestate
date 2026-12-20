"""Second example building: a terraced tower of stacked inverted cones with roof gardens.

`make_terraces(path)` writes an IFC4 model modelled on a rendering of a waterfront tower. All dimensions are
estimated from the image, not taken from drawings: a 46 x 32 m plate, a 5 m arcaded ground floor, ten typical
3.3 m floors and two set-back garden levels, about 48 m to the top of the upper garden.

Every typical floor is a slab ringed by inverted cones. Each cone's rim is a balcony at that floor and its tip
lands on the slab two floors down, and the ring shifts half a bay on alternate floors, so the cones interlock
like the facade in the image. Behind them sits a recessed glazed envelope around a stair and lift core. The top
two levels step back into planted bowls with trees.

Cones, columns and trees are faceted solids of revolution shared through IfcRepresentationMap, so the file and the
meshes the app draws stay small.
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np

from .samples import SLAB, _Builder, _envelope, _matrix

NAME = "Terraced Tower"
W, D = 46.0, 32.0  # floor plate, metres (estimated)
H = 3.3  # typical storey height
GROUND = 5.0
INSET = 3.5  # glazed line behind the cone ring
RING = 1.0  # cone centres sit this far inside the slab edge
BAY = 7.5  # cone spacing along the ring
RIM = 2.6  # cone rim radius
TYPICAL = 10  # Level 01 to Level 10

COLOURS = {
    "Sandstone": ((0.87, 0.74, 0.58), 0.0),
    "Terracotta": ((0.77, 0.55, 0.38), 0.0),
    "Glass": ((0.66, 0.74, 0.76), 0.55),
    "Soil": ((0.42, 0.33, 0.24), 0.0),
    "Foliage": ((0.38, 0.52, 0.27), 0.0),
    "Cypress": ((0.24, 0.38, 0.20), 0.0),
    "Bark": ((0.45, 0.36, 0.27), 0.0),
}


class _Tower(_Builder):
    def __init__(self):
        super().__init__(NAME)
        import ifcopenshell.api.style

        self.styles = {}
        for name, (rgb, transparency) in COLOURS.items():
            st = ifcopenshell.api.style.add_style(self.m, name=name)
            ifcopenshell.api.style.add_surface_style(
                self.m, style=st, ifc_class="IfcSurfaceStyleRendering",
                attributes={"SurfaceColour": {"Name": None, "Red": rgb[0], "Green": rgb[1], "Blue": rgb[2]},
                            "Transparency": transparency, "ReflectanceMethod": "NOTDEFINED"})
            self.styles[name] = st
        self.maps: dict = {}

    def paint(self, element, style: str):
        import ifcopenshell.api.style

        if element is not None:
            for rep in element.Representation.Representations:
                ifcopenshell.api.style.assign_representation_styles(self.m, shape_representation=rep,
                                                                    styles=[self.styles[style]])
        return element

    def _revolved(self, key, profile: list[tuple[float, float]], style: str, segments: int = 16):
        """A shared faceted solid of revolution about the local z axis; `profile` is (radius, height) points,
        counter-clockwise in the (radius, height) plane. Faceted rather than an IfcRevolvedAreaSolid so the
        polygon count stays low in the app."""
        if key in self.maps:
            return self.maps[key]
        import ifcopenshell.api.geometry
        import ifcopenshell.api.style

        verts: list[tuple[float, float, float]] = []
        rings = []
        for r, z in profile:
            if r <= 1e-6:
                verts.append((0.0, 0.0, float(z)))
                rings.append([len(verts) - 1] * segments)
            else:
                ring = []
                for j in range(segments):
                    a = 2 * math.pi * j / segments
                    verts.append((float(r * math.cos(a)), float(r * math.sin(a)), float(z)))
                    ring.append(len(verts) - 1)
                rings.append(ring)
        faces = []
        for i in range(len(rings)):
            a, b = rings[i], rings[(i + 1) % len(rings)]
            for j in range(segments):
                k = (j + 1) % segments
                quad = [a[j], b[j], b[k], a[k]]  # outward for a counter-clockwise profile
                poly = [v for n, v in enumerate(quad) if v not in quad[:n]]
                if len(poly) >= 3:
                    faces.append(poly)
        rep = ifcopenshell.api.geometry.add_mesh_representation(self.m, context=self.body, vertices=[verts],
                                                                faces=[faces])
        ifcopenshell.api.style.assign_representation_styles(self.m, shape_representation=rep,
                                                            styles=[self.styles[style]])
        m = self.m
        rmap = m.createIfcRepresentationMap(m.createIfcAxis2Placement3D(m.createIfcCartesianPoint((0.0, 0.0, 0.0))), rep)
        self.maps[key] = rmap
        return rmap

    def instance(self, cls: str, name: str, rmap, x: float, y: float, z: float):
        import ifcopenshell.api.geometry
        import ifcopenshell.api.root

        m = self.m
        e = ifcopenshell.api.root.create_entity(m, ifc_class=cls, name=name)
        op = m.createIfcCartesianTransformationOperator3D(None, None, m.createIfcCartesianPoint((0.0, 0.0, 0.0)), 1.0, None)
        rep = m.createIfcShapeRepresentation(self.body, "Body", "MappedRepresentation", [m.createIfcMappedItem(rmap, op)])
        e.Representation = m.createIfcProductDefinitionShape(None, None, [rep])
        ifcopenshell.api.geometry.edit_object_placement(m, product=e, matrix=_matrix(x, y, z))
        self.items.append(e)
        return e

    def cone(self, x, y, top_z, height):
        """Inverted cone, rim (a balcony with a low lip) at `top_z`, tip `height` below."""
        h = round(height, 2)
        rmap = self._revolved(("cone", h), [(0.0, 0.0), (0.32, 0.0), (RIM, h - 0.3), (RIM, h + 0.9),
                                            (RIM - 0.15, h + 0.9), (RIM - 0.15, h), (0.0, h)], "Sandstone")
        return self.instance("IfcColumn", "Cone balcony", rmap, x, y, top_z - h)

    def column(self, x, y, z, height):
        h = round(height, 2)
        rmap = self._revolved(("col", h), [(0.0, 0.0), (0.25, 0.0), (0.4, h), (0.0, h)], "Sandstone")
        return self.instance("IfcColumn", "Column", rmap, x, y, z)

    def tree(self, x, y, z, kind: str, scale: float = 1.0):
        s = round(scale, 1)
        if kind == "cypress":
            trunk = self._revolved(("trunk", s), [(0, 0), (0.15 * s, 0), (0.12 * s, 1.0 * s), (0, 1.0 * s)], "Bark")
            crown = self._revolved(("cypress", s), [(0, 0.6 * s), (0.7 * s, 1.6 * s), (0.75 * s, 3.5 * s),
                                                    (0.4 * s, 6.0 * s), (0, 7.0 * s)], "Cypress")
        else:
            trunk = self._revolved(("trunk2", s), [(0, 0), (0.2 * s, 0), (0.15 * s, 2.0 * s), (0, 2.0 * s)], "Bark")
            crown = self._revolved(("olive", s), [(0, 1.6 * s), (1.2 * s, 1.9 * s), (2.0 * s, 2.8 * s),
                                                  (1.9 * s, 3.7 * s), (1.1 * s, 4.4 * s), (0, 4.6 * s)], "Foliage")
        self.instance("IfcGeographicElement", "Tree trunk", trunk, x, y, z)
        self.instance("IfcGeographicElement", "Tree", crown, x, y, z)

    def bowl(self, name, cx, cy, z, w, d, h, taper=2.0):
        """A planted bowl: a rectangular frustum, wider at the top, with soil and a hedge of planting on top."""
        import ifcopenshell.api.geometry
        import ifcopenshell.api.root

        bw, bd = w - 2 * taper, d - 2 * taper
        verts = [(cx - bw / 2, cy - bd / 2, z), (cx + bw / 2, cy - bd / 2, z), (cx + bw / 2, cy + bd / 2, z),
                 (cx - bw / 2, cy + bd / 2, z), (cx - w / 2, cy - d / 2, z + h), (cx + w / 2, cy - d / 2, z + h),
                 (cx + w / 2, cy + d / 2, z + h), (cx - w / 2, cy + d / 2, z + h)]
        faces = [[3, 2, 1, 0], [4, 5, 6, 7], [0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7]]
        e = ifcopenshell.api.root.create_entity(self.m, ifc_class="IfcWall", name=f"{name} planter")
        rep = ifcopenshell.api.geometry.add_mesh_representation(self.m, context=self.body, vertices=[verts],
                                                                faces=[faces])
        ifcopenshell.api.geometry.assign_representation(self.m, product=e, representation=rep)
        ifcopenshell.api.geometry.edit_object_placement(self.m, product=e, matrix=_matrix())
        self.items.append(e)
        self.paint(e, "Sandstone")
        soil = self.box("IfcGeographicElement", f"{name} planting", cx - w / 2 + 0.4, cy - d / 2 + 0.4, z + h,
                        w - 0.8, d - 0.8, 0.5)
        self.paint(soil, "Foliage")


def _ring(w: float, d: float, shift: float, bay: float = BAY) -> list[tuple[float, float]]:
    """Points every `bay` metres along a w x d rectangle, starting `shift` bays along."""
    per = 2 * (w + d)
    n = max(4, round(per / bay))
    step = per / n
    out = []
    for k in range(n):
        t = (k + shift) * step % per
        if t < w:
            out.append((-w / 2 + t, -d / 2))
        elif t < w + d:
            out.append((w / 2, -d / 2 + t - w))
        elif t < 2 * w + d:
            out.append((w / 2 - (t - w - d), d / 2))
        else:
            out.append((-w / 2, d / 2 - (t - 2 * w - d)))
    return out


def _railing(b: _Tower, name: str, cx: float, cy: float, w: float, d: float, z: float):
    for x0, y0, x1, y1 in ((-w / 2, -d / 2, w / 2, -d / 2 + 0.05), (w / 2 - 0.05, -d / 2, w / 2, d / 2),
                           (-w / 2, d / 2 - 0.05, w / 2, d / 2), (-w / 2, -d / 2, -w / 2 + 0.05, d / 2)):
        b.paint(b.rect("IfcRailing", f"{name} glass balustrade", cx + x0, cy + y0, cx + x1, cy + y1, z, 1.1), "Glass")


def _floor(b: _Tower, name: str, z: float, cx: float, cy: float, w: float, d: float, shift: float,
           cone_h: float, envelope_h: float | None):
    """A cone-ringed plate: slab, balustrade, cones hanging below its edge, and a glazed floor above it."""
    b.slab(f"{name} slab", w, d, z, cx, cy)
    b.paint(b.items[-1], "Sandstone")
    _railing(b, name, cx, cy, w, d, z + SLAB)
    for x, y in _ring(w - 2 * RING, d - 2 * RING, shift):
        bottom = max(z - cone_h, 2.0)
        b.cone(cx + x, cy + y, z, z - bottom)
        if bottom < GROUND:  # cones of the lowest floors stand on slender columns in the arcade
            b.column(cx + x, cy + y, 0.0, bottom)
    if envelope_h:
        n = len(b.items)
        _envelope(b, name, w - 2 * INSET, d - 2 * INSET, z, envelope_h, "glazed", cx, cy)
        for e in b.items[n:]:  # warm reveals like the rendering; glazing keeps its glass colour
            if e.is_a("IfcWall") or e.is_a("IfcColumn"):
                b.paint(e, "Terracotta")
        core = b.rect("IfcWall", "Stair and lift core", cx - 5, cy - 3.5, cx + 5, cy + 3.5, z + SLAB, envelope_h - SLAB)
        b.paint(core, "Sandstone")


def make_terraces(path: Path) -> None:
    b = _Tower()

    # Basement: car park under the plate.
    s = b.storey("B1", -3.6)
    b.slab("B1 slab", W + 8, D + 8, -3.6)
    _envelope(b, "B1", W + 8, D + 8, -3.6, 3.6, "solid")
    b.contain(s)

    # Ground: a tall glazed lobby set back behind the cones' columns.
    s = b.storey("Level 00", 0.0)
    b.slab("Level 00 slab", W + 8, D + 8, 0.0)
    b.paint(b.items[-1], "Sandstone")
    n = len(b.items)
    _envelope(b, "Level 00", W - 2 * INSET, D - 2 * INSET, 0.0, GROUND, "glazed")
    for e in b.items[n:]:
        if not e.is_a("IfcWindow"):
            b.paint(e, "Sandstone")
    b.paint(b.rect("IfcWall", "Stair and lift core", -5, -3.5, 5, 3.5, SLAB, GROUND - SLAB), "Sandstone")
    for x in np.linspace(-W / 2 - 1, W / 2 + 1, 9):  # cypresses along the waterfront side
        b.tree(float(x), -D / 2 - 2.5, SLAB, "cypress", 1.2)
    b.contain(s)

    # Typical floors: Level 01 to Level 10.
    z = GROUND
    for i in range(1, TYPICAL + 1):
        name = f"Level {i:02d}"
        s = b.storey(name, z)
        _floor(b, name, z, 0.0, 0.0, W, D, 0.5 * (i % 2), 2 * H, H)
        b.contain(s)
        z += H

    # Level 11: roof deck of the tower, its rim of cones, a planted bowl on the west half and a set-back
    # glazed floor on the east half.
    s = b.storey("Level 11", z)
    _floor(b, "Level 11", z, 0.0, 0.0, W, D, 0.5 * (11 % 2), 2 * H, None)
    b.bowl("West garden", -11.5, 3.0, z + SLAB, 20.0, 20.0, 3.0)
    for x, y, k in ((-17, 9, "olive"), (-11, 10, "cypress"), (-5, 8, "olive"), (-16, -2, "olive"),
                    (-8, -3, "olive"), (-12, 3, "cypress")):
        b.tree(x, y, z + SLAB + 3.5, k, 1.0)
    for x, y in ((-20, -13), (-2, -13), (19, -13), (20, 12)):  # trees on the open deck
        b.tree(x, y, z + SLAB, "olive", 0.8)
    n = len(b.items)
    _envelope(b, "Level 11", 22.0, 18.0, z, H, "glazed", 9.0, 2.0)
    for e in b.items[n:]:
        if not e.is_a("IfcWindow"):
            b.paint(e, "Terracotta")
    b.contain(s)
    z += H

    # Level 12: upper garden on the set-back block, ringed by a short row of cones.
    s = b.storey("Level 12", z)
    b.slab("Level 12 slab", 28.0, 22.0, z, 9.0, 2.0)
    b.paint(b.items[-1], "Sandstone")
    for x, y in _ring(26.0, 20.0, 0.0):
        b.cone(9.0 + x, 2.0 + y, z, H - 0.2)
    b.bowl("Upper garden", 9.0, 2.0, z + SLAB, 26.0, 20.0, 3.0, taper=2.5)
    for x, y, k in ((0, 8, "olive"), (6, 9, "cypress"), (13, 8, "olive"), (19, 6, "olive"), (2, -4, "olive"),
                    (10, -5, "olive"), (17, -4, "cypress"), (9, 2, "olive")):
        b.tree(x, y, z + SLAB + 3.5, k, 1.1)
    b.contain(s)

    b.m.write(str(path))
