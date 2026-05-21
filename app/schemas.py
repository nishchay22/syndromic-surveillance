"""
Pydantic schemas for request / response validation.

Every payload that crosses the API boundary is validated here.  Internal
business objects stay as SQLAlchemy models; these schemas are the public
contract.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, field_validator


# ═══════════════════════════════════════════════════════════════════════════════
#  Ingestion payloads (request bodies)
# ═══════════════════════════════════════════════════════════════════════════════


class SymptomIn(BaseModel):
    """A single symptom observation within an encounter."""

    model_config = ConfigDict(strict=True)

    symptom_code: Annotated[
        str,
        Field(
            min_length=1,
            max_length=32,
            examples=["R50.9", "R05"],
            description="ICD-10 or internal symptom code.",
        ),
    ]
    severity_score: Annotated[
        float,
        Field(
            ge=0.0,
            le=10.0,
            examples=[7.5],
            description="Severity on a 0–10 scale.",
        ),
    ]


class EncounterIn(BaseModel):
    """Payload for a single patient encounter plus its symptoms."""

    model_config = ConfigDict(strict=True)

    location_id: Annotated[
        str,
        Field(
            min_length=1,
            max_length=64,
            examples=["HOSP-NYC-001"],
            description="Identifier for the reporting facility or region.",
        ),
    ]
    patient_age: Annotated[
        int,
        Field(
            ge=0,
            le=150,
            examples=[34],
            description="Patient age in years.",
        ),
    ]
    timestamp: datetime | None = Field(
        default=None,
        description=(
            "ISO-8601 encounter timestamp.  "
            "Defaults to the server's current time if omitted."
        ),
    )
    symptoms: Annotated[
        list[SymptomIn],
        Field(
            min_length=1,
            description="At least one symptom must be reported per encounter.",
        ),
    ]

    @field_validator("symptoms")
    @classmethod
    def _no_duplicate_codes(cls, v: list[SymptomIn]) -> list[SymptomIn]:
        """Reject payloads with duplicate symptom codes in a single encounter."""
        codes = [s.symptom_code for s in v]
        if len(codes) != len(set(codes)):
            raise ValueError("Duplicate symptom_code values in the same encounter.")
        return v


class BatchIngestionRequest(BaseModel):
    """Top-level request body for ``POST /api/v1/ingest``.

    Accepts a batch of encounters to be inserted atomically.
    """

    model_config = ConfigDict(strict=True)

    encounters: Annotated[
        list[EncounterIn],
        Field(
            min_length=1,
            max_length=5000,
            description="Batch of encounters (max 5 000 per request).",
        ),
    ]


# ═══════════════════════════════════════════════════════════════════════════════
#  Response schemas
# ═══════════════════════════════════════════════════════════════════════════════


class EncounterOut(BaseModel):
    """Read-only representation of a stored patient encounter."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    timestamp: datetime
    location_id: str
    patient_age: int


class SymptomOut(BaseModel):
    """Read-only representation of a stored symptom log entry."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    encounter_id: uuid.UUID
    symptom_code: str
    severity_score: float


class AnomalyAlertOut(BaseModel):
    """Read-only representation of a triggered anomaly alert."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    timestamp: datetime
    location_id: str
    symptom_cluster: str
    z_score: float


class BatchIngestionResponse(BaseModel):
    """Confirmation returned after a successful batch ingestion."""

    inserted_encounters: int = Field(
        description="Number of encounter rows inserted."
    )
    inserted_symptoms: int = Field(
        description="Total number of symptom log rows inserted."
    )
    encounter_ids: list[uuid.UUID] = Field(
        description="UUIDs of the newly created encounters."
    )


class DetectionTriggerResponse(BaseModel):
    """Response from the ``POST /api/v1/trigger-detection`` endpoint."""

    status: str = Field(description="Current status of the detection task.")
    task_id: str = Field(description="Opaque identifier for the background task.")
    message: str = Field(description="Human-readable status message.")


class AlertListResponse(BaseModel):
    """Paginated list of anomaly alerts."""

    total: int
    alerts: list[AnomalyAlertOut]
