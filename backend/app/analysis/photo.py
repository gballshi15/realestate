"""Exterior photos and renderings: vision reads the floor count as a range; OpenCV checks the facade's
row rhythm as an independent count. Results are always estimates."""
from __future__ import annotations

import numpy as np

from . import vision
from .geom import rect_outline
from .types import Emit, LevelCandidate, SourceResult

DEFAULT_FLOOR_H = 3.2
DEFAULT_GROUND_H = 4.5
DEFAULT_WIDTH = 24.0


def facade_rhythm(image_bytes: bytes, box: list[float] | None) -> int | None:
    """Count repeating horizontal bands (window rows) in the building crop. None if no clear rhythm."""
    import cv2

    arr = np.frombuffer(image_bytes, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_GRAYSCALE)
    if img is None:
        return None
    h, w = img.shape
    if box and len(box) == 4:
        x0, y0, x1, y1 = (int(max(0, min(1, v)) * s) for v, s in zip(box, (w, h, w, h)))
        if x1 - x0 > 20 and y1 - y0 > 40:
            img = img[y0:y1, x0:x1]
    img = cv2.resize(img, (max(64, img.shape[1] * 600 // max(img.shape[0], 1)), 600))
    gy = np.abs(cv2.Sobel(img.astype(np.float32), cv2.CV_32F, 0, 1, ksize=3))
    profile = gy.mean(axis=1)
    profile = profile - np.convolve(profile, np.ones(41) / 41, mode="same")  # remove slow trend
    profile -= profile.mean()
    ac = np.correlate(profile, profile, mode="full")[len(profile) - 1:]
    if ac[0] <= 0:
        return None
    ac /= ac[0]
    lo, hi = 12, 200  # a floor is between 2% and 33% of the building height
    lag = int(np.argmax(ac[lo:hi])) + lo
    if ac[lag] < 0.25:
        return None
    return int(round(len(profile) / lag))


def analyse_photo(image_bytes: bytes, file_id: str, emit: Emit, reading: vision.VisionReading | None = None) -> SourceResult:
    res = SourceResult(file_id=file_id, source_type="photo", complete=False)
    if reading is None:
        reading = vision.read_image(image_bytes, "This should be a photo or rendering of a building exterior.")
    res.material = reading.material
    if not reading.shows_one_building or reading.floors_above_ground is None:
        res.status = "used"
        res.summary = "No countable building in the image"
        res.notes.append(reading.notes)
        return res

    fr = reading.floors_above_ground
    lo, best, hi = sorted([fr.minimum, fr.best, fr.maximum])[0], fr.best, max(fr.minimum, fr.maximum)
    conf = max(0.2, min(0.75, reading.confidence))
    cv_count = facade_rhythm(image_bytes, reading.building_box)
    if cv_count is not None:
        if lo <= cv_count <= hi:
            conf = min(0.85, conf + 0.1)
            res.notes.append(f"Facade rhythm check counts {cv_count} rows, inside the AI range {lo}–{hi}.")
        else:
            conf = max(0.2, conf - 0.15)
            res.notes.append(f"Facade rhythm check counts {cv_count} rows, outside the AI range {lo}–{hi}.")
    emit("detect", f"Photo: about {best} floors above ground (range {lo}–{hi})"
         + (f", facade rhythm {cv_count}" if cv_count else ""), None)

    res.floors_above_range = (lo, hi)
    res.floors_above_best = best
    res.basements = reading.basement_levels
    res.roof_level = reading.roof_level
    res.podium_floors = reading.podium_floors
    res.summary = f"Exterior {reading.material.replace('_', ' ')} · about {best} floors above ground"
    res.notes.append(reading.notes)

    # Estimated levels, for when no better source exists. Heights are assumptions and are labelled so.
    podium = reading.podium_floors or 0
    elev = 0.0
    for i in range(best):
        h = DEFAULT_GROUND_H if (i == 0 and reading.ground_floor_taller) else DEFAULT_FLOOR_H
        width = DEFAULT_WIDTH * (1.35 if i < podium else 1.0)
        res.levels.append(LevelCandidate(
            order=elev, raw_label=None, kind="ground" if i == 0 else "upper", elevation_m=round(elev, 2),
            height_m=h, outline=rect_outline(width, width * 0.7), method="vision",
            detail=f"Photo estimate: {best} floors above ground (range {lo}–{hi})", confidence=conf, state="estimated",
        ))
        elev += h
    if reading.roof_level:
        res.levels.append(LevelCandidate(
            order=elev, raw_label="Roof", kind="roof", elevation_m=round(elev, 2), height_m=3.0,
            outline=rect_outline(DEFAULT_WIDTH * 0.45, DEFAULT_WIDTH * 0.35), method="vision",
            detail="Roof level visible in the photo", confidence=max(0.3, conf - 0.1), state="estimated",
        ))
    for b in range(1, (reading.basement_levels or 0) + 1):
        res.levels.append(LevelCandidate(
            order=-b * 3.5, raw_label=None, kind="basement", elevation_m=-b * 3.5, height_m=3.5,
            outline=rect_outline(DEFAULT_WIDTH * 1.35, DEFAULT_WIDTH * 0.95), method="vision",
            detail="Basement level suggested by the photo", confidence=max(0.2, conf - 0.25), state="estimated",
        ))
    return res
