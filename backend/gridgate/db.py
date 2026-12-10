"""Database engine, session and ORM tables.

Only entities used by the working product are defined. Queue-data tables are
added with the Phase 2 import pipeline.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    create_engine,
    event,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship, sessionmaker

from .config import get_settings


def utcnow() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


class Project(Base):
    __tablename__ = "projects"
    __table_args__ = (
        CheckConstraint("power_mw > 0", name="ck_project_power_positive"),
        CheckConstraint("energy_mwh > 0", name="ck_project_energy_positive"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    developer: Mapped[str | None] = mapped_column(String(200))
    owner: Mapped[str | None] = mapped_column(String(200))
    technology: Mapped[str] = mapped_column(String(60), default="Battery storage")
    chemistry: Mapped[str | None] = mapped_column(String(60), default="LFP")
    market: Mapped[str | None] = mapped_column(String(40))
    state: Mapped[str | None] = mapped_column(String(40))
    county: Mapped[str | None] = mapped_column(String(100))
    lat: Mapped[float | None] = mapped_column(Float)
    lon: Mapped[float | None] = mapped_column(Float)
    point_of_interconnection: Mapped[str | None] = mapped_column(String(200))
    queue_id: Mapped[str | None] = mapped_column(String(80))
    queue_status: Mapped[str | None] = mapped_column(String(40))
    power_mw: Mapped[float] = mapped_column(Float)
    energy_mwh: Mapped[float] = mapped_column(Float)
    stage: Mapped[str] = mapped_column(String(60))
    expected_cod: Mapped[date | None] = mapped_column(Date)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False)
    data_label: Mapped[str | None] = mapped_column(String(200))
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    costs: Mapped[list[DevelopmentCost]] = relationship(back_populates="project", cascade="all, delete-orphan")
    milestones: Mapped[list[Milestone]] = relationship(back_populates="project", cascade="all, delete-orphan")
    model_versions: Mapped[list[ModelVersion]] = relationship(
        back_populates="project", cascade="all, delete-orphan", order_by="ModelVersion.version")
    queue_snapshots: Mapped[list[QueueSnapshot]] = relationship(
        back_populates="project", cascade="all, delete-orphan", order_by="QueueSnapshot.snapshot_date")
    risk_factors: Mapped[list[RiskFactor]] = relationship(back_populates="project", cascade="all, delete-orphan")


class DevelopmentCost(Base):
    __tablename__ = "development_costs"
    __table_args__ = (
        CheckConstraint("estimated_amount >= 0", name="ck_cost_estimate_nonneg"),
        CheckConstraint("status in ('incurred','committed','planned')", name="ck_cost_status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    category: Mapped[str] = mapped_column(String(60))
    description: Mapped[str] = mapped_column(String(300))
    estimated_amount: Mapped[float] = mapped_column(Float)
    actual_amount: Mapped[float | None] = mapped_column(Float)
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    payment_date: Mapped[date | None] = mapped_column(Date)
    milestone: Mapped[str | None] = mapped_column(String(60))
    status: Mapped[str] = mapped_column(String(20))  # incurred | committed | planned
    refundable: Mapped[bool] = mapped_column(Boolean, default=False)
    source: Mapped[str | None] = mapped_column(String(200))
    confidence: Mapped[str | None] = mapped_column(String(20))

    project: Mapped[Project] = relationship(back_populates="costs")


class Milestone(Base):
    __tablename__ = "milestones"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    stage: Mapped[str] = mapped_column(String(60))
    sequence: Mapped[int] = mapped_column(Integer)
    planned_date: Mapped[date | None] = mapped_column(Date)
    actual_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending|complete|skipped
    expected_cost: Mapped[float | None] = mapped_column(Float)
    notes: Mapped[str | None] = mapped_column(Text)

    project: Mapped[Project] = relationship(back_populates="milestones")


class ModelVersion(Base):
    __tablename__ = "model_versions"
    __table_args__ = (UniqueConstraint("project_id", "version", name="uq_model_version"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    label: Mapped[str] = mapped_column(String(200))
    change_note: Mapped[str | None] = mapped_column(Text)
    assumptions: Mapped[dict[str, Any]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    project: Mapped[Project] = relationship(back_populates="model_versions")
    runs: Mapped[list[ModelRun]] = relationship(back_populates="model_version", cascade="all, delete-orphan",
                                                order_by="ModelRun.id")


class ModelRun(Base):
    __tablename__ = "model_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    model_version_id: Mapped[int] = mapped_column(ForeignKey("model_versions.id", ondelete="CASCADE"), index=True)
    engine_version: Mapped[str] = mapped_column(String(20))
    run_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    checks_passed: Mapped[bool] = mapped_column(Boolean)
    summary: Mapped[dict[str, Any]] = mapped_column(JSON)
    result: Mapped[dict[str, Any]] = mapped_column(JSON)

    model_version: Mapped[ModelVersion] = relationship(back_populates="runs")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    entity: Mapped[str] = mapped_column(String(40))
    entity_id: Mapped[int | None] = mapped_column(Integer)
    project_id: Mapped[int | None] = mapped_column(Integer, index=True)
    action: Mapped[str] = mapped_column(String(40))
    detail: Mapped[dict[str, Any] | None] = mapped_column(JSON)


class QueueSnapshot(Base):
    """Historical queue position tracking for survival analysis.

    Each snapshot captures a project's status at a point in time, enabling
    Kaplan-Meier survival curves and competing risks analysis.
    """
    __tablename__ = "queue_snapshots"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    snapshot_date: Mapped[date] = mapped_column(Date, index=True)
    queue_position: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(40))  # active, withdrawn, operational, suspended
    days_in_queue: Mapped[int] = mapped_column(Integer, default=0)
    capacity_mw: Mapped[float | None] = mapped_column(Float)  # Track MW at snapshot time

    project: Mapped[Project] = relationship(back_populates="queue_snapshots")


class RiskFactor(Base):
    """Project-level risk factors for modeling.

    Captures various risk dimensions that affect project completion probability,
    used for risk scoring and Monte Carlo simulation.
    """
    __tablename__ = "risk_factors"
    __table_args__ = (
        CheckConstraint("probability >= 0 AND probability <= 1", name="ck_risk_probability_range"),
        CheckConstraint("impact_months >= 0", name="ck_risk_impact_nonneg"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    factor_type: Mapped[str] = mapped_column(String(60))  # interconnection, permitting, financing, etc.
    probability: Mapped[float] = mapped_column(Float)  # 0.0 to 1.0
    impact_months: Mapped[int] = mapped_column(Integer)  # Delay in months if risk materializes
    severity: Mapped[str] = mapped_column(String(20), default="medium")  # low, medium, high, critical
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    project: Mapped[Project] = relationship(back_populates="risk_factors")


_engine = None
_SessionLocal: sessionmaker[Session] | None = None


def get_engine(url: str | None = None):
    global _engine, _SessionLocal
    if _engine is None or url is not None:
        url = url or get_settings().database_url
        kwargs: dict[str, Any] = {}
        if url.startswith("sqlite"):
            kwargs["connect_args"] = {"check_same_thread": False}
        _engine = create_engine(url, **kwargs)
        if url.startswith("sqlite"):
            @event.listens_for(_engine, "connect")
            def _fk_on(dbapi_conn, _):  # enforce foreign keys in SQLite
                dbapi_conn.execute("PRAGMA foreign_keys=ON")
        _SessionLocal = sessionmaker(bind=_engine, expire_on_commit=False)
    return _engine


def get_session() -> Iterator[Session]:
    get_engine()
    assert _SessionLocal is not None
    with _SessionLocal() as s:
        yield s
