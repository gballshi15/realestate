"""Claude vision: reads photos and drawings and returns structured observations.

It classifies material and reads what is visible (labels, floor bands). It never produces geometry.
Without ANTHROPIC_API_KEY (or another credential the SDK can find) every call raises VisionUnavailable,
and callers mark the file as "AI service not configured" instead of guessing.
"""
from __future__ import annotations

import base64
import io
import os
from typing import Literal

from pydantic import BaseModel, Field

MODEL = os.environ.get("STOREY_VISION_MODEL", "claude-opus-5-5")


class VisionUnavailable(RuntimeError):
    pass


class LevelLabel(BaseModel):
    label: str = Field(description="The level name exactly as written, e.g. 'LEVEL 03', 'B1', 'Ground Floor', 'Roof'")
    elevation_m: float | None = Field(description="Finished floor level in metres if written next to it, else null")


class FloorRange(BaseModel):
    minimum: int
    best: int
    maximum: int


class VisionReading(BaseModel):
    material: Literal[
        "photo_exterior", "rendering", "floor_plan", "elevation", "section", "site_plan", "photo_interior", "other"
    ]
    shows_one_building: bool = Field(description="False if no building or several equally prominent buildings")
    floors_above_ground: FloorRange | None = Field(
        description="Count of storeys above ground visible on the main building, ground floor included. Null if it cannot be counted."
    )
    basement_levels: int | None = Field(description="Basement levels shown or labelled, null if unknown")
    roof_level: bool = Field(description="True if a distinct roof level is visible: plant room, penthouse box, roof terrace structure")
    podium_floors: int | None = Field(description="Floors in a wider base below a narrower tower, null if none")
    ground_floor_taller: bool = Field(description="True if the ground floor is clearly taller than typical floors")
    level_labels: list[LevelLabel] = Field(description="Level names written on the drawing (sections, elevations, title blocks)")
    plan_for_level: str | None = Field(description="For a floor plan: which level it shows, as written; else null")
    width_to_depth: float | None = Field(description="Footprint width / depth if a plan shows it, else null")
    building_box: list[float] | None = Field(
        description="For photos and renderings: [x0, y0, x1, y1] of the main building as fractions 0..1 of image width/height"
    )
    confidence: float = Field(description="0 to 1, how sure you are of the floor reading")
    notes: str = Field(description="One or two sentences on what you saw and anything uncertain")


PROMPT = """You are reading material about one building for an architectural app.
Report only what is visible. Do not guess counts you cannot see: use a wider floor range or null instead.
For photos, count storeys by window rows and slab lines on the main building. Include the ground floor.
For drawings, copy level labels exactly as written."""


def configured() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"))


def _client():
    if not configured():
        raise VisionUnavailable("AI service not configured: set ANTHROPIC_API_KEY to enable photo and drawing analysis")
    import anthropic

    return anthropic.Anthropic()


def _to_jpeg_b64(image_bytes: bytes, max_side: int = 1800) -> str:
    from PIL import Image

    img = Image.open(io.BytesIO(image_bytes))
    img = img.convert("RGB")
    img.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=88)
    return base64.standard_b64encode(buf.getvalue()).decode("ascii")


def read_image(image_bytes: bytes, context: str = "") -> VisionReading:
    import anthropic

    client = _client()
    try:
        response = client.beta.messages.parse(
            model=MODEL,
            max_tokens=16000,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            output_config={"effort": "high"},
            system=PROMPT,
            messages=[{
                "role": "user",
                "content": [
                    {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": _to_jpeg_b64(image_bytes)}},
                    {"type": "text", "text": (context + "\n" if context else "") + "Read this image."},
                ],
            }],
            output_format=VisionReading,
        )
    except anthropic.AuthenticationError as e:
        raise VisionUnavailable("AI service rejected the API key") from e
    except anthropic.RateLimitError as e:
        raise VisionUnavailable("AI service is rate limited; try again later") from e
    except anthropic.APIConnectionError as e:
        raise VisionUnavailable("Could not reach the AI service") from e
    if response.stop_reason == "refusal" or response.parsed_output is None:
        raise VisionUnavailable("The AI service declined to read this image")
    return response.parsed_output
