"""Second example building: a terraced tower of balcony trays, inverted cones and roof gardens.

`make_terraces(path)` writes an IFC4 model of the taller tower in a rendering of a waterfront scheme. Everything is
estimated from that one image, not taken from drawings: a 46 x 32 m plate, a 5 m sandstone ground floor with arched
openings, ten 3.3 m floors and two set-back garden levels, about 50 m to the top of the crowning planter.

The facade follows the rendering from bottom to top:
- Level 01 to Level 06: shallow oval balcony trays around every floor, shifted half a bay on alternate floors, each
  carried by a tapered column that stands on the trays of the floor below. Glazing with terracotta piers behind.
- Level 07 to Level 10: the plate grows a metre on each side and the trays become large inverted cones, about one
  and a half storeys deep, some of them planted with a small tree, with straw parasols on many balconies.
- Level 11: the roof deck. A straight-sided planter box on the west half, a set-back block of cones on the east.
- Level 12: a giant round planter bowl crowning the set-back block, thick with planting and trees.

All repeated parts (trays, columns, cones, parasols, trees) are low-poly faceted solids of revolution shared through
IfcRepresentationMap, so the file and the meshes the app draws stay small.
"""
from __future__ import annotations

import math
import random
from pathlib import Path

import numpy as np

from .samples import SLAB, _Builder, _envelope, _matrix

NAME = "Terraced Tower"
W, D = 46.0, 32.0  # floor plate, metres (estimated)
H = 3.3  # typical storey height
GROUND = 5.0
BAY = 6.5  # tray and cone spacing along the facade
GLASS = 1.2  # glazing line, set back from the slab edge
TRAY_FLOORS = range(1, 7)  # Level 01 to Level 06; Level 07 to Level 10 carry cones
GROW = 1.0  # the cone floors' plate is this much wider on every side

COLOURS = {
    "Sandstone": ((0.87, 0.74, 0.58), 0.0),
    "Terracotta": ((0.72, 0.47, 0.30), 0.0),
    "Glass": ((0.90, 0.93, 0.93), 0.8),
    "Straw": ((0.85, 0.68, 0.40), 0.0),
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

    def revolved(self, key, profile: list[tuple[float, float]], style: str, segments: int = 16, squash: float = 1.0):
        """A shared faceted solid of revolution about the local z axis. `profile` is (radius, height) points,
        counter-clockwise in the (radius, height) plane; `squash` scales the y radius to make an oval."""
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
                    verts.append((float(r * math.cos(a)), float(squash * r * math.sin(a)), float(z)))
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

    def instance(self, cls: str, name: str, rmap, x: float, y: float, z: float, rot: float = 0.0):
        import ifcopenshell.api.geometry
        import ifcopenshell.api.root

        m = self.m
        e = ifcopenshell.api.root.create_entity(m, ifc_class=cls, name=name)
        op = m.createIfcCartesianTransformationOperator3D(None, None, m.createIfcCartesianPoint((0.0, 0.0, 0.0)), 1.0, None)
        rep = m.createIfcShapeRepresentation(self.body, "Body", "MappedRepresentation", [m.createIfcMappedItem(rmap, op)])
        e.Representation = m.createIfcProductDefinitionShape(None, None, [rep])
        ifcopenshell.api.geometry.edit_object_placement(m, product=e, matrix=_matrix(x, y, z, rot))
        self.items.append(e)
        return e

    # Facade parts. `z` is the balcony's floor level, `rot` the direction the facade runs.

    def tray(self, x, y, z, rot):
        """Oval balcony tray, about 6.2 x 3.4 m, flush with the floor, with a glass balustrade."""
        body = self.revolved("tray", [(0.0, -0.9), (2.45, -0.9), (3.1, 0.0), (0.0, 0.0)], "Sandstone", 20, 0.55)
        rail = self.revolved("tray rail", [(3.0, 0.0), (3.06, 0.0), (3.06, 1.05), (3.0, 1.05)], "Glass", 20, 0.55)
        self.instance("IfcSlab", "Balcony tray", body, x, y, z, rot)
        self.instance("IfcRailing", "Glass balustrade", rail, x, y, z, rot)

    def tray_column(self, x, y, z0, z1):
        h = round(z1 - z0, 2)
        rmap = self.revolved(("tcol", h), [(0.0, 0.0), (0.28, 0.0), (0.8, h), (0.0, h)], "Sandstone", 14)
        self.instance("IfcColumn", "Tapered column", rmap, x, y, z0)

    def cone(self, x, y, z, depth, rim=3.1, planted=False):
        """Inverted cone, its rim a round balcony at `z`, its tip `depth` below. Planted cones hold a small tree."""
        d = round(depth, 2)
        body = self.revolved(("cone", d, rim), [(0.0, -d), (0.3, -d), (rim, -0.25), (rim, 0.0), (0.0, 0.0)],
                             "Sandstone", 18)
        self.instance("IfcColumn", "Cone balcony", body, x, y, z)
        if planted:
            soil = self.revolved(("cone soil", rim), [(0.0, 0.0), (rim - 0.2, 0.0), (rim - 0.4, 0.6), (0.0, 0.8)],
                                 "Foliage", 14)
            self.instance("IfcGeographicElement", "Planting", soil, x, y, z)
            self.tree(x, y, z + 0.5, "olive", 0.7)
        else:
            rail = self.revolved(("cone rail", rim), [(rim - 0.08, 0.0), (rim, 0.0), (rim, 1.05), (rim - 0.08, 1.05)],
                                 "Glass", 18)
            self.instance("IfcRailing", "Glass balustrade", rail, x, y, z)

    def parasol(self, x, y, z):
        pole = self.revolved("parasol pole", [(0.0, 0.0), (0.04, 0.0), (0.04, 2.4), (0.0, 2.4)], "Bark", 6)
        top = self.revolved("parasol", [(0.0, 2.0), (1.2, 2.0), (0.0, 2.6)], "Straw", 10)
        self.instance("IfcFurniture", "Parasol pole", pole, x, y, z)
        self.instance("IfcFurniture", "Parasol", top, x, y, z)

    def tree(self, x, y, z, kind: str, scale: float = 1.0):
        s = round(scale, 1)
        if kind == "cypress":
            trunk = self.revolved(("trunk", s), [(0, 0), (0.15 * s, 0), (0.12 * s, 1.0 * s), (0, 1.0 * s)], "Bark", 6)
            crown = self.revolved(("cypress", s), [(0, 0.6 * s), (0.7 * s, 1.6 * s), (0.75 * s, 3.5 * s),
                                                   (0.4 * s, 6.0 * s), (0, 7.0 * s)], "Cypress", 10)
        else:
            trunk = self.revolved(("trunk2", s), [(0, 0), (0.2 * s, 0), (0.15 * s, 2.0 * s), (0, 2.0 * s)], "Bark", 6)
            crown = self.revolved(("olive", s), [(0, 1.6 * s), (1.2 * s, 1.9 * s), (2.0 * s, 2.8 * s),
                                                 (1.9 * s, 3.7 * s), (1.1 * s, 4.4 * s), (0, 4.6 * s)], "Foliage", 12)
        self.instance("IfcGeographicElement", "Tree trunk", trunk, x, y, z)
        self.instance("IfcGeographicElement", "Tree", crown, x, y, z)

    def shrubs(self, x, y, z):
        rmap = self.revolved("shrub", [(0.0, 0.0), (1.1, 0.2), (1.2, 0.8), (0.6, 1.4), (0.0, 1.5)], "Foliage", 10)
        self.instance("IfcGeographicElement", "Planting", rmap, x, y, z)

    def planter_box(self, name, cx, cy, z, w, d, h, taper=0.6):
        """A straight-sided planter, slightly wider at the top, with planting on it."""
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
        self.paint(self.box("IfcGeographicElement", f"{name} planting", cx - w / 2 + 0.3, cy - d / 2 + 0.3, z + h,
                            w - 0.6, d - 0.6, 0.4), "Foliage")

    def arcade(self, name, x, y, z, length, h, rot, opening=3.2, spring=3.0):
        """A 0.6 m sandstone wall `length` long with round-headed openings every bay, inside to its left."""
        import ifcopenshell.api.geometry
        import ifcopenshell.api.root

        m = self.m

        def poly(points):
            return m.createIfcPolyline([m.createIfcCartesianPoint((float(u), float(v))) for u, v in points + [points[0]]])

        n = max(1, round(length / BAY))
        step = length / n
        holes = []
        r = opening / 2
        for i in range(n):
            c = (i + 0.5) * step
            arc = [(c + r * math.cos(a), spring + r * math.sin(a)) for a in np.linspace(0, math.pi, 9)]
            holes.append(poly([(c - r, 0.0), (c + r, 0.0)] + arc))
        outer = poly([(0.0, 0.0), (length, 0.0), (length, h), (0.0, h)])
        profile = m.createIfcArbitraryProfileDefWithVoids("AREA", None, outer, holes)
        # Profile u runs along the wall and v up; extruded 0.6 m towards the wall's inside (+y).
        pos = m.createIfcAxis2Placement3D(m.createIfcCartesianPoint((0.0, 0.0, 0.0)),
                                          m.createIfcDirection((0.0, -1.0, 0.0)), m.createIfcDirection((1.0, 0.0, 0.0)))
        solid = m.createIfcExtrudedAreaSolid(profile, pos, m.createIfcDirection((0.0, 0.0, -1.0)), 0.6)
        rep = m.createIfcShapeRepresentation(self.body, "Body", "SweptSolid", [solid])
        e = ifcopenshell.api.root.create_entity(m, ifc_class="IfcWall", name=f"{name} arcade")
        ifcopenshell.api.geometry.assign_representation(m, product=e, representation=rep)
        ifcopenshell.api.geometry.edit_object_placement(m, product=e, matrix=_matrix(x, y, z, rot))
        self.items.append(e)
        self.paint(e, "Sandstone")


def _sides(w: float, d: float, cx: float = 0.0, cy: float = 0.0):
    """The four sides of a w x d rectangle, counter-clockwise, as (start x, start y, direction, length)."""
    return [(cx - w / 2, cy - d / 2, 0.0, w), (cx + w / 2, cy - d / 2, math.pi / 2, d),
            (cx + w / 2, cy + d / 2, math.pi, w), (cx - w / 2, cy + d / 2, -math.pi / 2, d)]


def _ring(w: float, d: float, shift: float, margin: float = 1.5):
    """(x, y, facade direction) about every BAY metres along each side of a w x d rectangle, `margin` clear of the
    corners. `shift` 0.5 moves the points half a bay, for the stagger between floors."""
    out = []
    for x0, y0, rot, length in _sides(w, d):
        n = max(1, round((length - 2 * margin) / BAY))
        step = (length - 2 * margin) / n
        k = 0
        while (t := margin + (k + 0.5 - shift) * step) <= length - margin + 1e-6:
            out.append((x0 + math.cos(rot) * t, y0 + math.sin(rot) * t, rot))
            k += 1
    return out


def _outward(x, y, rot, dist):
    """A point `dist` metres outside the facade from (x, y); the inside is to the left of `rot`."""
    return x + math.sin(rot) * dist, y - math.cos(rot) * dist


def _glazed(b: _Tower, name: str, w: float, d: float, z: float, h: float, cx=0.0, cy=0.0):
    n = len(b.items)
    _envelope(b, name, w, d, z, h, "glazed", cx, cy)
    for e in b.items[n:]:  # warm piers and spandrels like the rendering; glazing keeps its glass colour
        if not e.is_a("IfcWindow"):
            b.paint(e, "Terracotta")


def _core(b: _Tower, z: float, h: float):
    b.paint(b.rect("IfcWall", "Stair and lift core", -5, -3.5, 5, 3.5, z + SLAB, h - SLAB), "Sandstone")


def _slab(b: _Tower, name: str, w: float, d: float, z: float, cx=0.0, cy=0.0):
    b.slab(f"{name} slab", w, d, z, cx, cy)
    b.paint(b.items[-1], "Sandstone")


def make_terraces(path: Path) -> None:
    b = _Tower()
    rng = random.Random(7)  # fixed, so the planted cones and parasols land in the same places every time

    # Basement: car park under the plate.
    s = b.storey("B1", -3.6)
    b.slab("B1 slab", W + 8, D + 8, -3.6)
    _envelope(b, "B1", W + 8, D + 8, -3.6, 3.6, "solid")
    b.contain(s)

    # Ground: a sandstone base with round-headed openings, glazing set back behind it, cypresses outside.
    s = b.storey("Level 00", 0.0)
    _slab(b, "Level 00", W + 8, D + 8, 0.0)
    for x, y, rot, length in _sides(W - 2 * GLASS, D - 2 * GLASS):
        b.arcade("Level 00", x, y, SLAB, length, GROUND - SLAB, rot)
    _glazed(b, "Level 00", W - 2 * GLASS - 4.0, D - 2 * GLASS - 4.0, 0.0, GROUND)
    _core(b, 0.0, GROUND)
    for x in np.linspace(-W / 2 - 1, W / 2 + 1, 9):
        b.tree(float(x), -D / 2 - 3.0, SLAB, "cypress", 1.2)
    for x in (-W / 2 - 2.5, W / 2 + 2.5):
        b.tree(x, 4.0, SLAB, "olive", 1.0)
    b.contain(s)

    z = GROUND
    for i in range(1, 11):
        name = f"Level {i:02d}"
        s = b.storey(name, z)
        shift = 0.5 * (i % 2)
        if i in TRAY_FLOORS:
            _slab(b, name, W, D, z)
            for x, y, rot in _ring(W, D, shift):
                b.tray(x, y, z + SLAB, rot)
                if i > 1:  # stands on the trays of the floor below and widens up to this one
                    b.tray_column(x, y, z - H + SLAB, z - 0.9 + SLAB)
                if rng.random() < 0.25:
                    b.parasol(*_outward(x, y, rot, 0.9), z + SLAB)
        else:
            w, d = W + 2 * GROW, D + 2 * GROW
            _slab(b, name, w, d, z)
            for x, y, rot in _ring(w, d, shift):
                planted = rng.random() < 0.08
                b.cone(x, y, z + SLAB, 1.5 * H, planted=planted)
                if not planted and rng.random() < 0.35:
                    b.parasol(*_outward(x, y, rot, 1.4), z + SLAB)
        _glazed(b, name, W - 2 * GLASS, D - 2 * GLASS, z, H)
        _core(b, z, H)
        b.contain(s)
        z += H

    # Level 11: roof deck ringed by cones; a planter box on the west half, a set-back block on the east.
    s = b.storey("Level 11", z)
    w, d = W + 2 * GROW, D + 2 * GROW
    _slab(b, "Level 11", w, d, z)
    for x, y, rot in _ring(w, d, 0.5):
        b.cone(x, y, z + SLAB, 1.5 * H, planted=rng.random() < 0.1)
    b.planter_box("West garden", -13.0, 2.0, z + SLAB, 20.0, 22.0, 3.2)
    for x, y, k in ((-20, 10, "olive"), (-14, 11, "cypress"), (-7, 9, "olive"), (-19, -3, "olive"),
                    (-9, -4, "olive"), (-13, 3, "cypress"), (-21, 4, "olive")):
        b.tree(x, y, z + SLAB + 3.6, k, 1.0)
    for x, y in ((-17, -6), (-10, 6), (-5, 0), (-16, 7)):
        b.shrubs(x, y, z + SLAB + 3.6)
    _glazed(b, "Level 11", 24.0, 20.0, z, H, 10.0, 2.0)
    b.contain(s)
    z += H

    # Level 12: the set-back block's rim of cones, crowned by a giant round planter bowl.
    s = b.storey("Level 12", z)
    _slab(b, "Level 12", 30.0, 24.0, z, 10.0, 2.0)
    for x, y, rot in _ring(30.0, 24.0, 0.0):
        b.cone(10.0 + x, 2.0 + y, z + SLAB, H - 0.3, rim=2.6, planted=rng.random() < 0.3)
    bowl = b.revolved("crown bowl", [(0.0, 0.0), (8.0, 0.0), (10.5, 2.5), (12.0, 4.6), (12.0, 5.0), (0.0, 5.0)],
                      "Sandstone", 32, 0.75)
    b.instance("IfcWall", "Crowning planter", bowl, 10.0, 2.0, z + SLAB)
    top = b.revolved("crown planting", [(0.0, 0.0), (11.7, 0.0), (11.2, 0.8), (0.0, 1.0)], "Foliage", 32, 0.75)
    b.instance("IfcGeographicElement", "Roof planting", top, 10.0, 2.0, z + SLAB + 5.0)
    zt = z + SLAB + 5.6
    for x, y, k, sc in ((2, 8, "olive", 1.2), (9, 9, "olive", 1.0), (16, 8, "cypress", 1.0), (19, 2, "olive", 1.2),
                        (3, -3, "olive", 1.0), (11, -4, "olive", 1.1), (17, -4, "olive", 1.0),
                        (10, 3, "cypress", 1.1), (5, 3, "olive", 0.9)):
        b.tree(x, y, zt, k, sc)
    for x, y in ((0, 2), (7, -1), (14, 0), (12, 7), (6, 7), (18, -1)):
        b.shrubs(x, y, zt)
    b.contain(s)

    b.m.write(str(path))
