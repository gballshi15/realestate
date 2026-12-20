"""File storage. Local disk for development; the interface is small so an S3 backend can replace it."""
from __future__ import annotations

import os
import re
import uuid
from pathlib import Path

STORAGE_DIR = Path(os.environ.get("STORAGE_DIR", "./data/files")).resolve()
STORAGE_DIR.mkdir(parents=True, exist_ok=True)

_SAFE = re.compile(r"[^A-Za-z0-9._-]+")


def safe_name(filename: str) -> str:
    name = _SAFE.sub("_", os.path.basename(filename or "file"))[:120]
    return name or "file"


def new_key(building_id: str, filename: str, folder: str = "uploads") -> str:
    return f"{building_id}/{folder}/{uuid.uuid4().hex[:8]}_{safe_name(filename)}"


def path_for(key: str) -> Path:
    p = (STORAGE_DIR / key).resolve()
    if STORAGE_DIR not in p.parents:
        raise ValueError("invalid storage key")
    return p


def write_bytes(key: str, data: bytes) -> Path:
    p = path_for(key)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    return p


def open_write(key: str):
    p = path_for(key)
    p.parent.mkdir(parents=True, exist_ok=True)
    return p.open("wb")
