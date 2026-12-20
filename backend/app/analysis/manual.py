"""Floors the user enters by hand when no file could be read (for example a photo with no AI service)."""
from __future__ import annotations

from .fusion import FloorSpec
from .geom import rect_outline

FLOOR_HEIGHT = 3.2
GROUND_HEIGHT = 4.2
# A placeholder footprint. It is drawn as estimated geometry, never presented as measured.
FOOTPRINT = rect_outline(24.0, 18.0)


def manual_floors(floors_above: int, basements: int, roof: bool) -> list[FloorSpec]:
    """Ground floor plus `floors_above - 1` upper floors, `basements` below, and an optional roof level."""
    specs: list[FloorSpec] = []

    def add(name: str, idx: int, kind: str, elev: float, h: float) -> None:
        specs.append(FloorSpec(
            name=name, level_index=idx, kind=kind, elevation_m=round(elev, 2), height_m=h,
            outline=FOOTPRINT, geometry_path=None, state="confirmed", confidence=1.0,
            source_label="Entered by you",
            evidence=[{"source_file_id": None, "method": "user_entered", "raw_label": None, "confidence": 1.0,
                       "detail": "Floor count entered by you; heights and footprint are placeholders"}],
        ))

    for b in range(basements, 0, -1):
        add(f"Basement {b:02d}", -b, "basement", -b * FLOOR_HEIGHT, FLOOR_HEIGHT)
    add("Ground Floor", 0, "ground", 0.0, GROUND_HEIGHT)
    elev = GROUND_HEIGHT
    for n in range(1, floors_above):
        add(f"Floor {n:02d}", n, "upper", elev, FLOOR_HEIGHT)
        elev += FLOOR_HEIGHT
    if roof:
        add("Roof", floors_above, "roof", elev, 1.2)
    return specs
