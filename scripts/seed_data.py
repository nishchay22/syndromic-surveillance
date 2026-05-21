#!/usr/bin/env python3
"""
Mock Data Generator – seeds the database with synthetic surveillance data.

Usage::

    # From the project root (with .env or DATABASE_URL set):
    python -m scripts.seed_data

What it generates
-----------------
- **30 days** of baseline "fever" (``R50.9``) and "cough" (``R05``) encounters
  with Poisson-distributed daily volumes (~20 encounters/day per location).
- A deliberate **3-day spike** at the end of the window where daily volumes
  jump to ~80, simulating the onset of an outbreak that the anomaly detector
  should flag.

The data is distributed across two locations (``HOSP-NYC-001`` and
``HOSP-LA-002``) to demonstrate multi-site surveillance.
"""

from __future__ import annotations

import asyncio
import logging
import random
import sys
import uuid
from datetime import datetime, timedelta, timezone

import numpy as np

# ── Bootstrap the app's config so DATABASE_URL is resolved ───────────────────
# We intentionally import the app's database layer to reuse the same async
# engine rather than creating a one-off connection.
sys.path.insert(0, ".")

from app.config import settings  # noqa: E402
from app.database import (  # noqa: E402
    Base,
    async_session_factory,
    engine,
)
from app.models import PatientEncounter, SymptomLog  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s │ %(levelname)-8s │ %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("seed_data")

# ── Generation parameters ────────────────────────────────────────────────────
LOCATIONS = ["HOSP-NYC-001", "HOSP-LA-002"]
SYMPTOM_CODES = ["R50.9", "R05"]  # fever, cough
BASELINE_DAYS = 27         # 27 days of normal traffic
SPIKE_DAYS = 3             # 3-day outbreak spike at the tail
TOTAL_DAYS = BASELINE_DAYS + SPIKE_DAYS  # 30

BASELINE_LAMBDA = 20       # Poisson λ for daily encounter count (normal)
SPIKE_LAMBDA = 80          # Poisson λ during the outbreak spike

AGE_MEAN = 42
AGE_STD = 18
AGE_MIN = 0
AGE_MAX = 100

SEVERITY_BASELINE_MEAN = 3.0
SEVERITY_BASELINE_STD = 1.5
SEVERITY_SPIKE_MEAN = 7.0
SEVERITY_SPIKE_STD = 1.0


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


async def seed() -> None:
    """Generate and insert all mock data."""
    logger.info("══════════════════════════════════════════════════════")
    logger.info("  Syndromic Surveillance – Mock Data Seeder")
    logger.info("══════════════════════════════════════════════════════")
    logger.info("Database: %s", settings.database_url.split("@")[-1])
    logger.info("Locations: %s", LOCATIONS)
    logger.info("Window: %d baseline + %d spike = %d days", BASELINE_DAYS, SPIKE_DAYS, TOTAL_DAYS)

    # ── Ensure tables exist ──────────────────────────────────────────────
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logger.info("✅ Tables created / verified.")

    rng = np.random.default_rng(seed=42)
    random.seed(42)

    now = datetime.now(timezone.utc)
    start = now - timedelta(days=TOTAL_DAYS)

    total_encounters = 0
    total_symptoms = 0

    async with async_session_factory() as session:
        for loc in LOCATIONS:
            logger.info("── Generating data for %s ──", loc)

            for day_offset in range(TOTAL_DAYS):
                day_start = start + timedelta(days=day_offset)
                is_spike = day_offset >= BASELINE_DAYS

                lam = SPIKE_LAMBDA if is_spike else BASELINE_LAMBDA
                sev_mean = SEVERITY_SPIKE_MEAN if is_spike else SEVERITY_BASELINE_MEAN
                sev_std = SEVERITY_SPIKE_STD if is_spike else SEVERITY_BASELINE_STD

                n_encounters = int(rng.poisson(lam))
                tag = "🔴 SPIKE" if is_spike else "     "

                for _ in range(n_encounters):
                    # Random time within the day
                    ts = day_start + timedelta(
                        hours=random.uniform(0, 23.99),
                    )
                    age = int(
                        _clamp(rng.normal(AGE_MEAN, AGE_STD), AGE_MIN, AGE_MAX)
                    )

                    encounter = PatientEncounter(
                        id=uuid.uuid4(),
                        timestamp=ts,
                        location_id=loc,
                        patient_age=age,
                    )

                    # Each encounter gets 1–2 symptoms from the code list
                    n_symptoms = random.choices([1, 2], weights=[0.4, 0.6])[0]
                    chosen_codes = random.sample(
                        SYMPTOM_CODES, k=min(n_symptoms, len(SYMPTOM_CODES))
                    )

                    for code in chosen_codes:
                        severity = round(
                            _clamp(rng.normal(sev_mean, sev_std), 0.0, 10.0), 1
                        )
                        symptom = SymptomLog(
                            id=uuid.uuid4(),
                            encounter_id=encounter.id,
                            symptom_code=code,
                            severity_score=severity,
                        )
                        encounter.symptoms.append(symptom)
                        total_symptoms += 1

                    session.add(encounter)
                    total_encounters += 1

                logger.info(
                    "  Day %2d (%s) %s → %d encounters",
                    day_offset + 1,
                    day_start.strftime("%Y-%m-%d"),
                    tag,
                    n_encounters,
                )

        await session.commit()

    logger.info("══════════════════════════════════════════════════════")
    logger.info("  ✅ Seeding complete!")
    logger.info("  Encounters inserted:  %d", total_encounters)
    logger.info("  Symptom logs inserted: %d", total_symptoms)
    logger.info("══════════════════════════════════════════════════════")


if __name__ == "__main__":
    asyncio.run(seed())
