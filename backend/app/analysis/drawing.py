"""PDF drawing sets and drawing images: level names from sheet titles and section/elevation labels.

Vector text is read directly with PyMuPDF (no AI needed). Pages are also sent to the vision model when it is
configured, to classify sheets and read labels on scanned drawings."""
from __future__ import annotations

import re
from pathlib import Path

from . import vision
from .geom import parse_level_label
from .types import Emit, LevelCandidate, SourceResult

MAX_TEXT_PAGES = 200
MAX_VISION_PAGES = 12

_LEVEL_WORD = (
    r"(?:lower\s+ground|upper\s+ground|ground|basement(?:\s*-?\s*\d+)?|first|second|third|fourth|fifth|sixth|"
    r"seventh|eighth|ninth|tenth|eleventh|twelfth|\d{1,3}(?:st|nd|rd|th)|level\s*-?\s*\d{1,3}|"
    r"l\s?-?\d{1,3}|b\d|mezzanine|roof|attic|penthouse)"
)
PLAN_TITLE = re.compile(rf"\b({_LEVEL_WORD}(?:\s+floor|\s+level)?)\s+(?:floor\s+)?plan\b", re.I)
LEVEL_WITH_ELEV = re.compile(
    rf"\b({_LEVEL_WORD}(?:\s+floor|\s+level)?|ffl|sfl|tos)\b[^\n+\-]{{0,12}}([+\-]\s?\d{{1,3}}[.,]\d{{2,3}})\s*(m\b)?",
    re.I,
)


def _norm(label: str) -> str:
    return re.sub(r"\s+", " ", label.strip()).title()


def _sheet_kind(text: str) -> str | None:
    t = text.lower()
    if PLAN_TITLE.search(text):
        return "floor_plan"
    if re.search(r"\bsection\b|\bschnitt\b|\bcoupe\b", t):
        return "section"
    if re.search(r"\belevation\b|\bansicht\b|\bfa[cç]ade\b", t):
        return "elevation"
    return None


def _elev(value: str, text: str) -> float:
    v = float(value.replace(" ", "").replace(",", "."))
    # Values like +11.600 with three decimals are usually metres; mm drawings write +11600.
    return v


def analyse_pdf(path: Path, file_id: str, emit: Emit) -> SourceResult:
    import pymupdf as fitz

    res = SourceResult(file_id=file_id, source_type="drawing", material="drawing_set")
    doc = fitz.open(str(path))
    labels: dict[str, dict] = {}
    kinds: dict[str, int] = {}
    pages_without_text = []
    for pno in range(min(len(doc), MAX_TEXT_PAGES)):
        page = doc[pno]
        text = page.get_text("text") or ""
        if len(text.strip()) < 20:
            pages_without_text.append(pno)
            continue
        kind = _sheet_kind(text)
        if kind:
            kinds[kind] = kinds.get(kind, 0) + 1
        for m in PLAN_TITLE.finditer(text):
            key = _norm(m.group(1))
            labels.setdefault(key, {"pages": set(), "elev": None, "how": "plan title"})["pages"].add(pno + 1)
        if kind in ("section", "elevation"):
            for m in LEVEL_WITH_ELEV.finditer(text):
                key = _norm(m.group(1))
                if key.lower() in ("ffl", "sfl", "tos"):
                    continue
                entry = labels.setdefault(key, {"pages": set(), "elev": None, "how": "section label"})
                entry["pages"].add(pno + 1)
                entry["elev"] = _elev(m.group(2), text)
    emit("identify", f"PDF: {len(doc)} pages; " + (", ".join(f"{v} {k.replace('_', ' ')}" for k, v in kinds.items()) or "no sheet titles in text"), None)

    vision_used = False
    if vision.configured():
        to_read = pages_without_text[:MAX_VISION_PAGES]
        if not labels:
            to_read = list(range(min(len(doc), MAX_VISION_PAGES)))
        for pno in to_read:
            pix = doc[pno].get_pixmap(dpi=110)
            try:
                reading = vision.read_image(pix.tobytes("png"), "This is one page of an architectural drawing set.")
            except vision.VisionUnavailable as e:
                res.notes.append(str(e))
                break
            vision_used = True
            for ll in reading.level_labels:
                key = _norm(ll.label)
                entry = labels.setdefault(key, {"pages": set(), "elev": None, "how": "AI reading"})
                entry["pages"].add(pno + 1)
                if ll.elevation_m is not None:
                    entry["elev"] = ll.elevation_m
            if reading.plan_for_level:
                key = _norm(reading.plan_for_level)
                labels.setdefault(key, {"pages": set(), "elev": None, "how": "AI reading"})["pages"].add(pno + 1)
    elif pages_without_text:
        res.notes.append(f"{len(pages_without_text)} scanned pages could not be read: AI service not configured.")

    res.levels = _levels_from_labels(labels)
    res.complete = len(res.levels) >= 2
    if not res.levels:
        res.status = "unavailable" if pages_without_text and not vision_used else "used"
        res.summary = "No level names found in the drawings"
    else:
        res.summary = f"{len(res.levels)} levels named in the drawings"
    return res


def _levels_from_labels(labels: dict[str, dict]) -> list[LevelCandidate]:
    parsed = {key: parse_level_label(key) for key in labels}
    has_ground = any(k == "ground" for k, _ in parsed.values())
    ordinal = re.compile(r"\b(first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|\d+(st|nd|rd|th))\b", re.I)
    groups: dict[tuple, dict] = {}
    for key, info in labels.items():
        kind, idx = parsed[key]
        if idx is None and kind is None:
            continue
        if not has_ground and kind is None and idx is not None and ordinal.search(key):
            # US convention: with no "ground floor" sheet, the first floor is the ground floor.
            idx -= 1
            kind = "ground" if idx == 0 else None
        gkey = (kind, idx) if kind != "mezzanine" else (kind, key)
        g = groups.setdefault(gkey, {"labels": [], "pages": set(), "elev": None, "kind": kind, "idx": idx, "how": set()})
        g["labels"].append(key)
        g["pages"] |= info["pages"]
        g["how"].add(info["how"])
        if info["elev"] is not None:
            g["elev"] = info["elev"]
    out = []
    for g in groups.values():
        kind, idx, elev = g["kind"], g["idx"], g["elev"]
        if kind == "roof":
            order = elev if elev is not None else 10_000.0
        elif elev is not None:
            order = elev
        else:
            order = float(idx if idx is not None else 0.5) * 3.3
        label = g["labels"][0]
        pages = ", ".join(str(p) for p in sorted(g["pages"])[:6])
        also = f"; also “{'”, “'.join(g['labels'][1:])}”" if len(g["labels"]) > 1 else ""
        out.append(LevelCandidate(
            order=order, raw_label=label, kind=kind, elevation_m=elev, height_m=None, method="drawing_label",
            detail=f"“{label}” on page {pages} ({', '.join(sorted(g['how']))})"
                   + (f", level {elev:+.2f} m" if elev is not None else "") + also,
            confidence=0.85 if elev is not None else 0.75, state="detected",
        ))
    out.sort(key=lambda c: c.order)
    return out


def analyse_drawing_image(reading: vision.VisionReading, file_id: str) -> SourceResult:
    """A single drawing image (plan, section or elevation) already read by vision."""
    res = SourceResult(file_id=file_id, source_type="drawing", material=reading.material)
    labels: dict[str, dict] = {}
    for ll in reading.level_labels:
        labels.setdefault(_norm(ll.label), {"pages": {1}, "elev": ll.elevation_m, "how": "AI reading"})
    if reading.plan_for_level:
        res.plan_for_label = _norm(reading.plan_for_level)
        labels.setdefault(res.plan_for_label, {"pages": {1}, "elev": None, "how": "plan title"})
    res.levels = _levels_from_labels(labels)
    res.complete = reading.material in ("section", "elevation") and len(res.levels) >= 2
    res.summary = f"{reading.material.replace('_', ' ').capitalize()}" + (
        f" for {res.plan_for_label}" if res.plan_for_label else f" · {len(res.levels)} level labels"
    )
    res.notes.append(reading.notes)
    return res
