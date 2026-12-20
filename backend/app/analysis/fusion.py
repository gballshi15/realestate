"""Fusion: merge level evidence from every file into one ordered floor list.

Sources are ranked (IFC > drawings > 3D mesh > photo). The best complete source sets the floors; the others add
evidence, an estimated roof level, or a stated conflict. Nothing here invents a floor that no source shows."""
from __future__ import annotations

from dataclasses import dataclass, field

from .geom import is_generic_label, parse_level_label, rect_outline
from .types import SOURCE_RANK, LevelCandidate, SourceResult


@dataclass
class FloorSpec:
    name: str
    level_index: int
    kind: str
    elevation_m: float | None
    height_m: float | None
    outline: list | None
    geometry_path: str | None
    state: str
    confidence: float
    source_label: str | None
    evidence: list[dict] = field(default_factory=list)
    rooms: list[dict] | None = None


@dataclass
class FusionResult:
    floors: list[FloorSpec]
    base_source: str | None
    notes: list[str]
    conflicts: list[str]
    needs_review: bool


def _ev(src: SourceResult, c: LevelCandidate) -> dict:
    return {"source_file_id": src.file_id, "method": c.method, "detail": c.detail, "raw_label": c.raw_label,
            "confidence": c.confidence}


def _assign_kinds(levels: list[LevelCandidate], have_elevations: bool) -> list[str]:
    kinds: list[str | None] = [c.kind for c in levels]
    # Ground floor: an explicit label wins, else the first level at or above 0 m, else the lowest non-basement.
    if "ground" not in kinds:
        g = None
        if have_elevations:
            g = next((i for i, c in enumerate(levels)
                      if c.elevation_m is not None and c.elevation_m >= -0.6 and kinds[i] not in ("roof", "basement")), None)
        if g is None:
            g = next((i for i, k in enumerate(kinds) if k not in ("basement", "roof")), None)
        if g is not None:
            kinds[g] = "ground"
    gi = kinds.index("ground") if "ground" in kinds else 0
    out = []
    for i, k in enumerate(kinds):
        if k in ("roof", "mezzanine", "ground"):
            out.append(k)
        elif i < gi or k == "basement":
            out.append("basement")
        else:
            out.append("upper")
    return out


def fuse(results: list[SourceResult]) -> FusionResult:
    notes: list[str] = []
    conflicts: list[str] = []
    usable = [r for r in results if r.levels]
    if not usable:
        return FusionResult([], None, ["No source contained enough information to detect floors."], [], True)

    usable.sort(key=lambda r: (r.complete, SOURCE_RANK.get(r.source_type, 0), len(r.levels),
                               max(c.confidence for c in r.levels)), reverse=True)
    base = usable[0]
    levels = sorted(base.levels, key=lambda c: c.order)
    have_elev = all(c.elevation_m is not None for c in levels)
    kinds = _assign_kinds(levels, have_elev)

    # Fill missing heights from elevations, missing outlines from neighbours.
    for i, c in enumerate(levels):
        if c.height_m is None:
            nxt = levels[i + 1].elevation_m if i + 1 < len(levels) else None
            if c.elevation_m is not None and nxt is not None:
                c.height_m = round(nxt - c.elevation_m, 3)
    known = [c.outline for c in levels if c.outline]
    for c in levels:
        if not c.outline:
            c.outline = known[0] if known else rect_outline(24.0, 17.0)

    # Indexes and names.
    gi = kinds.index("ground") if "ground" in kinds else 0
    specs: list[FloorSpec] = []
    upper_n = 0
    for i, (c, kind) in enumerate(zip(levels, kinds)):
        idx = i - gi
        if kind == "basement":
            name = f"Basement {gi - i:02d}"
        elif kind == "ground":
            name = "Ground Floor"
        elif kind == "roof":
            name = "Roof"
        elif kind == "mezzanine":
            name = "Mezzanine"
        else:
            upper_n += 1
            name = f"Floor {upper_n:02d}"
        if c.raw_label and not is_generic_label(c.raw_label) and kind not in ("roof",):
            name = c.raw_label.strip()[:60]
        specs.append(FloorSpec(
            name=name, level_index=idx, kind=kind, elevation_m=c.elevation_m, height_m=c.height_m, outline=c.outline,
            geometry_path=c.geometry_path, state=c.state, confidence=round(c.confidence, 3), source_label=c.raw_label,
            evidence=[_ev(base, c)], rooms=c.rooms,
        ))

    # Evidence from the other sources.
    for src in results:
        if src is base:
            continue
        if src.source_type == "photo" and src.floors_above_best is not None and base.source_type != "photo":
            lo, hi = src.floors_above_range or (src.floors_above_best, src.floors_above_best)
            above = sum(1 for s in specs if s.kind in ("ground", "upper"))
            if lo <= above <= hi:
                notes.append(f"The photo agrees: about {src.floors_above_best} floors above ground.")
                for s in specs:
                    if s.kind in ("ground", "upper"):
                        s.confidence = round(min(0.99, s.confidence + 0.01), 3)
            else:
                conflicts.append(
                    f"The photo suggests {lo}–{hi} floors above ground; the {base.source_type.upper()} source has {above}. "
                    f"Floors follow the {base.source_type.upper()} source."
                )
            if src.roof_level and not any(s.kind == "roof" for s in specs):
                top = specs[-1]
                elev = (top.elevation_m or 0.0) + (top.height_m or 3.2) if top.elevation_m is not None else None
                outline = [[x * 0.45, z * 0.45] for x, z in (top.outline or rect_outline(24, 17))]
                rc = next((c for c in src.levels if c.kind == "roof"), None)
                specs.append(FloorSpec(
                    name="Roof", level_index=top.level_index + 1, kind="roof", elevation_m=elev, height_m=3.0,
                    outline=outline, geometry_path=None, state="estimated",
                    confidence=rc.confidence if rc else 0.5, source_label=None,
                    evidence=[{"source_file_id": src.file_id, "method": "vision",
                               "detail": "Roof level visible in the photo but not in the "
                                         f"{base.source_type.upper()} source", "raw_label": None,
                               "confidence": rc.confidence if rc else 0.5}],
                ))
                notes.append("Added an estimated Roof level seen in the photo.")
        elif src.source_type == "drawing":
            for c in src.levels:
                kind, idx = parse_level_label(c.raw_label)
                match = None
                if kind == "roof":
                    match = next((s for s in specs if s.kind == "roof"), None)
                elif kind == "ground":
                    match = next((s for s in specs if s.kind == "ground"), None)
                elif kind == "basement" and idx is not None:
                    match = next((s for s in specs if s.level_index == idx), None)
                elif c.elevation_m is not None:
                    match = min((s for s in specs if s.elevation_m is not None),
                                key=lambda s: abs(s.elevation_m - c.elevation_m), default=None)
                    if match and abs(match.elevation_m - c.elevation_m) > 0.6:
                        match = None
                elif idx is not None:
                    match = next((s for s in specs if s.level_index == idx and s.kind in ("upper", "ground")), None)
                if match:
                    match.evidence.append(_ev(src, c))
                else:
                    notes.append(f"Drawing label “{c.raw_label}” does not match a detected level.")
        elif src.levels:
            n = len(src.levels)
            if n != len(specs):
                conflicts.append(f"A {src.source_type} source shows {n} levels; floors follow the "
                                 f"{base.source_type.upper()} source ({len(specs)}).")
        notes.extend(n for n in src.notes if n)
    notes.extend(n for n in base.notes if n)

    specs.sort(key=lambda s: s.level_index)
    needs_review = any(s.state == "estimated" for s in specs) or bool(conflicts)
    return FusionResult(specs, base.source_type, notes, conflicts, needs_review)
