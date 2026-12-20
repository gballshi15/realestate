"""Identify a file's format from its content, not its extension."""
from __future__ import annotations

import json
import zipfile
from pathlib import Path


def identify(path: Path) -> tuple[str, str | None]:
    """Return (kind, mime). kind is one of: ifc, mesh, pdf, image, unsupported."""
    with path.open("rb") as f:
        head = f.read(4096)

    if head.startswith(b"%PDF"):
        return "pdf", "application/pdf"
    if head.startswith(b"\xff\xd8\xff"):
        return "image", "image/jpeg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image", "image/png"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image", "image/webp"
    if head[4:12] in (b"ftypheic", b"ftypheix", b"ftypmif1"):
        return "image", "image/heic"
    if head.startswith(b"glTF"):
        return "mesh", "model/gltf-binary"
    if b"ISO-10303-21" in head[:64]:
        return "ifc", "application/x-step"
    if head.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(path) as z:
                names = [n.lower() for n in z.namelist()]
        except zipfile.BadZipFile:
            return "unsupported", "application/zip"
        if any(n.endswith(".ifc") for n in names):
            return "ifc", "application/zip"  # IFC-ZIP
        if any(n.endswith((".gltf", ".glb", ".obj")) for n in names):
            return "mesh", "application/zip"
        return "unsupported", "application/zip"

    text = head.decode("utf-8", errors="ignore").lstrip()
    if text.startswith("{"):
        try:
            data = json.loads(path.read_text("utf-8", errors="ignore"))
            if isinstance(data, dict) and "asset" in data and ("meshes" in data or "nodes" in data):
                return "mesh", "model/gltf+json"
        except (ValueError, OSError):
            pass
    lines = [ln.strip() for ln in text.splitlines()[:400] if ln.strip() and not ln.startswith("#")]
    if lines and sum(ln.startswith(("v ", "vn ", "vt ", "f ", "o ", "g ", "mtllib", "usemtl")) for ln in lines) >= len(lines) * 0.6:
        return "mesh", "model/obj"
    return "unsupported", None
