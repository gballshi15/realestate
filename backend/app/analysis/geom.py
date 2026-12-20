"""Small geometry helpers shared by analysers."""
from __future__ import annotations

import re

import numpy as np


def convex_hull_2d(points: np.ndarray, max_points: int = 64) -> list[list[float]]:
    """Monotone-chain convex hull of 2D points, returned as [[x, z], ...] rounded to cm."""
    pts = np.unique(np.round(np.asarray(points, dtype=float)[:, :2], 2), axis=0)
    if len(pts) < 3:
        return pts.tolist()
    pts = pts[np.lexsort((pts[:, 1], pts[:, 0]))]

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower: list = []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    upper: list = []
    for p in pts[::-1]:
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    hull = np.array(lower[:-1] + upper[:-1])
    if len(hull) > max_points:
        hull = hull[np.linspace(0, len(hull) - 1, max_points).astype(int)]
    return [[round(float(x), 2), round(float(z), 2)] for x, z in hull]


def rect_outline(width: float, depth: float) -> list[list[float]]:
    w, d = width / 2, depth / 2
    return [[-w, -d], [w, -d], [w, d], [-w, d]]


_ORDINALS = {
    "first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "sixth": 6, "seventh": 7, "eighth": 8,
    "ninth": 9, "tenth": 10, "eleventh": 11, "twelfth": 12,
}
_GENERIC = re.compile(
    r"^\s*(level|lvl|floor|fl|storey|story|etage|geschoss|og|ug|eg|piso|planta|niveau|basement|ground|roof|"
    r"b\d+|l\d+|\d+|[+-]?\d+(\.\d+)?\s*m?)\b",
    re.I,
)


def parse_level_label(label: str | None) -> tuple[str | None, int | None]:
    """Read a storey/sheet label. Returns (kind, index) where either may be None.

    Examples: "Level 03" -> (None, 3); "B1" -> ("basement", -1); "Ground Floor" -> ("ground", 0);
    "Roof Plan" -> ("roof", None); "Second Floor Plan" -> (None, 2) (US convention: first = ground is ambiguous,
    so ordinals are returned as-is and fusion orders by elevation/position when available).
    """
    if not label:
        return None, None
    s = label.strip().lower()
    if re.search(r"\b(roof|dach|toit|azotea|parapet)\b", s):
        return "roof", None
    if re.search(r"\b(ground|erdgeschoss|rez[- ]de[- ]chauss|planta baja|eg|g\.?f\.?)\b", s) or re.fullmatch(r"\s*(gf|g|00?|l0+|level 0+)\s*", s):
        return "ground", 0
    m = re.search(r"\b(?:basement|sous[- ]sol|untergeschoss|ug|sotano|b|p)\s*-?\s*(\d+)\b", s) or re.search(r"\bb(\d+)\b", s)
    if m and re.search(r"basement|sous|unterg|ug|sotano|\bb\d|\bb\s", s):
        return "basement", -int(m.group(1))
    if re.search(r"\bbasement\b", s):
        return "basement", -1
    if re.search(r"\b(mezz|mezzanine|zwischengeschoss)\b", s):
        return "mezzanine", None
    m = re.search(r"(-\s*\d+)\b", s)
    if m and re.search(r"level|storey|floor|lvl|ebene", s):
        return "basement", int(m.group(1).replace(" ", ""))
    for word, n in _ORDINALS.items():
        if re.search(rf"\b{word}\b", s):
            return None, n
    m = re.search(r"\b(\d{1,3})(?:st|nd|rd|th)?\b", s)
    if m:
        return None, int(m.group(1))
    return None, None


def is_generic_label(label: str | None) -> bool:
    return bool(label) and bool(_GENERIC.match(label or ""))
