"""
Router: high-speed batch ingestion of patient encounters + symptoms.

POST /api/v1/ingest
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_db
from app.models import PatientEncounter, SymptomLog
from app.schemas import BatchIngestionRequest, BatchIngestionResponse

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Ingestion"])


@router.post(
    "/ingest",
    response_model=BatchIngestionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Ingest a batch of patient encounters",
    description=(
        "Accepts up to 5 000 patient encounters with their associated "
        "symptoms in a single atomic transaction.  All rows are bulk-"
        "inserted asynchronously for maximum throughput."
    ),
)
async def ingest_encounters(
    payload: BatchIngestionRequest,
    db: AsyncSession = Depends(get_db),
) -> BatchIngestionResponse:
    """Insert a batch of patient encounters and their symptom logs.

    The operation is atomic: either every row is written or the entire
    batch is rolled back.

    Parameters
    ----------
    payload:
        Validated ``BatchIngestionRequest`` containing one or more
        ``EncounterIn`` objects.
    db:
        Async database session injected by FastAPI.

    Returns
    -------
    BatchIngestionResponse
        Confirmation with counts and newly created UUIDs.
    """
    encounter_objs: list[PatientEncounter] = []
    symptom_count = 0

    for enc_in in payload.encounters:
        encounter = PatientEncounter(
            timestamp=enc_in.timestamp or datetime.now(timezone.utc),
            location_id=enc_in.location_id,
            patient_age=enc_in.patient_age,
        )
        for sym_in in enc_in.symptoms:
            symptom = SymptomLog(
                symptom_code=sym_in.symptom_code,
                severity_score=sym_in.severity_score,
            )
            encounter.symptoms.append(symptom)
            symptom_count += 1

        encounter_objs.append(encounter)

    # Bulk add – SQLAlchemy batches the INSERT statements under the hood
    # when using ``add_all`` with the asyncpg driver.
    db.add_all(encounter_objs)
    await db.flush()  # assigns server-side defaults (UUIDs, timestamps)

    encounter_ids = [enc.id for enc in encounter_objs]

    logger.info(
        "Ingested %d encounters (%d symptoms) for locations: %s",
        len(encounter_ids),
        symptom_count,
        {e.location_id for e in encounter_objs},
    )

    return BatchIngestionResponse(
        inserted_encounters=len(encounter_ids),
        inserted_symptoms=symptom_count,
        encounter_ids=encounter_ids,
    )
