"""
SQLAlchemy ORM models for the Syndromic Surveillance System.

Tables
------
- ``patient_encounters`` – one row per emergency-department visit.
- ``symptom_logs``       – one row per symptom reported during a visit.
- ``anomaly_alerts``     – one row per anomaly detection firing.

The ``timestamp`` columns are indexed for fast time-range queries, which is
critical for TimescaleDB hyper-tables and the rolling-window anomaly detector.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class PatientEncounter(Base):
    """A single patient visit / encounter at a healthcare facility."""

    __tablename__ = "patient_encounters"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        doc="Surrogate primary key (UUIDv4).",
    )
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True,
        server_default=func.now(),
        doc="Date/time the encounter was recorded.",
    )
    location_id: Mapped[str] = mapped_column(
        String(64),
        index=True,
        doc="Opaque identifier for the reporting facility/region.",
    )
    patient_age: Mapped[int] = mapped_column(
        Integer,
        doc="Patient age in years at time of encounter.",
    )

    # ── Relationships ────────────────────────────────────────────────────
    symptoms: Mapped[list["SymptomLog"]] = relationship(
        back_populates="encounter",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    def __repr__(self) -> str:
        return (
            f"<PatientEncounter id={self.id!s:.8} "
            f"loc={self.location_id} age={self.patient_age}>"
        )


class SymptomLog(Base):
    """An individual symptom observation linked to a patient encounter."""

    __tablename__ = "symptom_logs"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    encounter_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("patient_encounters.id", ondelete="CASCADE"),
        index=True,
        doc="Foreign key to the parent encounter.",
    )
    symptom_code: Mapped[str] = mapped_column(
        String(32),
        index=True,
        doc="ICD-10 or internal symptom code (e.g. 'R50.9' for fever).",
    )
    severity_score: Mapped[float] = mapped_column(
        Float,
        doc="Clinician-assessed severity on a 0–10 scale.",
    )

    # ── Relationships ────────────────────────────────────────────────────
    encounter: Mapped["PatientEncounter"] = relationship(
        back_populates="symptoms",
    )

    def __repr__(self) -> str:
        return (
            f"<SymptomLog code={self.symptom_code} "
            f"severity={self.severity_score:.1f}>"
        )


class AnomalyAlert(Base):
    """A triggered anomaly alert produced by the detection pipeline."""

    __tablename__ = "anomaly_alerts"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True,
        server_default=func.now(),
        doc="When the alert was generated.",
    )
    location_id: Mapped[str] = mapped_column(
        String(64),
        index=True,
        doc="Facility / region the alert pertains to.",
    )
    symptom_cluster: Mapped[str] = mapped_column(
        Text,
        doc="Comma-separated symptom codes forming the detected cluster.",
    )
    z_score: Mapped[float] = mapped_column(
        Float,
        doc="Z-score that triggered the alert (must exceed threshold).",
    )

    def __repr__(self) -> str:
        return (
            f"<AnomalyAlert loc={self.location_id} "
            f"z={self.z_score:.2f} cluster={self.symptom_cluster!r}>"
        )
