"""Database models: Building -> Floors, with source files, analysis runs and per-floor evidence."""
from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    create_engine,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker

DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///./data/storey.db")

if DATABASE_URL.startswith("sqlite:///"):
    os.makedirs(os.path.dirname(DATABASE_URL.removeprefix("sqlite:///")) or ".", exist_ok=True)

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {},
)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def _id() -> str:
    return uuid.uuid4().hex[:16]


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Building(Base):
    __tablename__ = "building"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=_id)
    name: Mapped[str] = mapped_column(String, default="Untitled building")
    status: Mapped[str] = mapped_column(String, default="queued")  # queued | analysing | ready | failed
    summary: Mapped[dict] = mapped_column(JSON, default=dict)  # analysis summary, notes, conflicts
    model_ref: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    files: Mapped[list["SourceFile"]] = relationship(back_populates="building", cascade="all, delete-orphan")
    floors: Mapped[list["Floor"]] = relationship(
        back_populates="building", cascade="all, delete-orphan", order_by="Floor.level_index"
    )
    runs: Mapped[list["AnalysisRun"]] = relationship(back_populates="building", cascade="all, delete-orphan")


class SourceFile(Base):
    __tablename__ = "source_file"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=_id)
    building_id: Mapped[str] = mapped_column(ForeignKey("building.id"))
    filename: Mapped[str] = mapped_column(String)
    storage_key: Mapped[str] = mapped_column(String)
    size: Mapped[int] = mapped_column(Integer, default=0)
    mime: Mapped[str | None] = mapped_column(String, nullable=True)
    detected_kind: Mapped[str | None] = mapped_column(String, nullable=True)  # ifc, mesh, pdf, image, unsupported
    material: Mapped[str | None] = mapped_column(String, nullable=True)  # photo_exterior, floor_plan, ...
    status: Mapped[str] = mapped_column(String, default="pending")  # pending | used | unavailable | not_used | failed
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    building: Mapped[Building] = relationship(back_populates="files")


class Floor(Base):
    __tablename__ = "floor"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=_id)
    building_id: Mapped[str] = mapped_column(ForeignKey("building.id"))
    name: Mapped[str] = mapped_column(String)
    level_index: Mapped[int] = mapped_column(Integer)  # -2, -1, 0 (ground), 1.. ; roof is above the top floor
    kind: Mapped[str] = mapped_column(String)  # basement | ground | upper | mezzanine | roof
    category: Mapped[str] = mapped_column(String, default="unassigned")
    elevation_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    height_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    outline: Mapped[list | None] = mapped_column(JSON, nullable=True)  # [[x, z], ...] in metres, plan view
    geometry_ref: Mapped[str | None] = mapped_column(String, nullable=True)  # storage key of a per-floor GLB
    geometry_kind: Mapped[str] = mapped_column(String, default="reconstructed")  # source | reconstructed
    visible: Mapped[bool] = mapped_column(Boolean, default=True)
    state: Mapped[str] = mapped_column(String, default="estimated")  # detected | estimated | confirmed
    confidence: Mapped[float] = mapped_column(Float, default=0.5)
    source_label: Mapped[str | None] = mapped_column(String, nullable=True)
    name_edited: Mapped[bool] = mapped_column(Boolean, default=False)
    category_edited: Mapped[bool] = mapped_column(Boolean, default=False)
    rooms: Mapped[list | None] = mapped_column(JSON, nullable=True)  # [{"name", "x", "z", "area_m2"}], plan metres

    building: Mapped[Building] = relationship(back_populates="floors")
    evidence: Mapped[list["FloorEvidence"]] = relationship(back_populates="floor", cascade="all, delete-orphan")


class FloorEvidence(Base):
    __tablename__ = "floor_evidence"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=_id)
    floor_id: Mapped[str] = mapped_column(ForeignKey("floor.id"))
    source_file_id: Mapped[str | None] = mapped_column(String, nullable=True)
    method: Mapped[str] = mapped_column(String)  # ifc_storey, mesh_node_name, mesh_slab_histogram, pdf_text, vision, facade_rhythm
    detail: Mapped[str] = mapped_column(Text, default="")
    raw_label: Mapped[str | None] = mapped_column(String, nullable=True)
    confidence: Mapped[float] = mapped_column(Float, default=0.5)

    floor: Mapped[Floor] = relationship(back_populates="evidence")


class AnalysisRun(Base):
    __tablename__ = "analysis_run"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=_id)
    building_id: Mapped[str] = mapped_column(ForeignKey("building.id"))
    status: Mapped[str] = mapped_column(String, default="queued")  # queued | running | done | failed
    stage: Mapped[str | None] = mapped_column(String, nullable=True)
    events: Mapped[list] = mapped_column(JSON, default=list)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    building: Mapped[Building] = relationship(back_populates="runs")


# Columns added after the first release. create_all() never alters existing tables, so add them here.
_ADDED_COLUMNS = {"floor": {"rooms": "JSON"}}


def init_db() -> None:
    from sqlalchemy import inspect, text

    Base.metadata.create_all(engine)
    insp = inspect(engine)
    with engine.begin() as conn:
        for table, cols in _ADDED_COLUMNS.items():
            have = {c["name"] for c in insp.get_columns(table)}
            for col, sql_type in cols.items():
                if col not in have:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {col} {sql_type}"))
