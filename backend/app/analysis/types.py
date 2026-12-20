"""Shared types for the analysis pipeline. Analysers emit evidence; fusion decides the floor list."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Literal

State = Literal["detected", "estimated"]
Kind = Literal["basement", "ground", "upper", "mezzanine", "roof"]

# Higher rank wins when sources disagree.
SOURCE_RANK = {"ifc": 4, "drawing": 3, "mesh": 2, "photo": 1}


@dataclass
class LevelCandidate:
    """One level as one source sees it."""

    order: float  # sort key: elevation in metres when known, otherwise a relative index
    raw_label: str | None
    kind: Kind | None = None  # None = decide from order relative to ground
    elevation_m: float | None = None
    height_m: float | None = None
    outline: list[list[float]] | None = None  # plan polygon in metres, [[x, z], ...]
    geometry_path: str | None = None  # local path of a per-level GLB extracted from the source
    method: str = ""
    detail: str = ""
    confidence: float = 0.5
    state: State = "estimated"
    rooms: list[dict] | None = None  # named spaces on this level: {"name", "x", "z", "area_m2"}


@dataclass
class SourceResult:
    """Everything one file contributed."""

    file_id: str
    source_type: str  # ifc | mesh | drawing | photo
    material: str | None = None
    levels: list[LevelCandidate] = field(default_factory=list)
    complete: bool = False  # True when the levels list is this source's full view of the building
    status: str = "used"  # used | unavailable | not_used | failed
    summary: str = ""
    notes: list[str] = field(default_factory=list)
    # Photo-only hints used for fusion and reconstruction
    floors_above_range: tuple[int, int] | None = None
    floors_above_best: int | None = None
    basements: int | None = None
    roof_level: bool | None = None
    podium_floors: int | None = None
    footprint: tuple[float, float] | None = None  # width, depth in metres
    plan_for_label: str | None = None  # a floor plan that belongs to one level


Emit = Callable[[str, str, dict | None], None]  # (stage, message, data)
