"""
Anomaly Detection Service – Z-score surveillance pipeline.

This module implements a statistical anomaly detector that:

1. Fetches the last *N* days of aggregated symptom frequencies from the
   database (async, non-blocking).
2. Computes a rolling baseline (mean + variance) over the look-back
   window.
3. Calculates the Z-score for the **current day's** frequency.
4. If Z > threshold, inserts an ``AnomalyAlert`` into the database.

The compute function runs in a thread-pool executor via
``asyncio.to_thread`` so the event loop stays responsive.

.. note::

   The Z-score math uses **numpy** by default for a lightweight deployment
   footprint (~50 MB vs ~300 MB for PyTorch).  To swap in a PyTorch
   autoencoder or more sophisticated model, replace ``_compute_zscores``
   with a torch-backed implementation — the interface is identical.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone

import numpy as np
from sqlalchemy import func, select, text

from app.config import settings
from app.database import async_session_factory
from app.models import AnomalyAlert, SymptomLog

logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════════════════════════
#  Z-score computation (runs in a thread-pool executor)
# ═══════════════════════════════════════════════════════════════════════════════


def _compute_zscores(
    daily_counts: np.ndarray,
) -> tuple[float, float, float]:
    """Compute the rolling-baseline Z-score for the most recent day.

    Parameters
    ----------
    daily_counts:
        1-D array where index ``i`` is the symptom count for day ``i``.
        The *last* element is "today" (the day under evaluation).

    Returns
    -------
    tuple[float, float, float]
        ``(z_score, baseline_mean, baseline_std)``

    Notes
    -----
    Drop-in replaceable with a PyTorch / autoencoder implementation.
    Just keep the same ``(ndarray) -> (z, mean, std)`` signature.
    """
    baseline = daily_counts[:-1].astype(np.float64)
    current = float(daily_counts[-1])

    mean = float(np.mean(baseline))
    std = float(np.std(baseline, ddof=1))  # Bessel's correction

    if std < 1e-9:
        # All baseline values identical → any deviation is infinite.
        z = float("inf") if current != mean else 0.0
    else:
        z = (current - mean) / std

    logger.debug(
        "Z-score calculation: current=%.1f, mean=%.2f, std=%.2f → z=%.3f",
        current,
        mean,
        std,
        z,
    )
    return z, mean, std


# ═══════════════════════════════════════════════════════════════════════════════
#  Orchestration (async)
# ═══════════════════════════════════════════════════════════════════════════════


async def _fetch_daily_symptom_counts(
    location_id: str,
    lookback_days: int,
) -> dict[str, np.ndarray]:
    """Query symptom frequencies per day for the given location.

    Returns a dict mapping each ``symptom_code`` to a 1-D numpy array
    of length ``lookback_days + 1`` (baseline window + today).  Missing
    days are filled with zero.
    """
    now_utc = datetime.now(timezone.utc)
    start = now_utc - timedelta(days=lookback_days)

    async with async_session_factory() as session:
        # Aggregate: (date, symptom_code) → count
        stmt = (
            select(
                func.date(SymptomLog.encounter.has()  # type: ignore[arg-type]
                           ).label("day"),  # placeholder – replaced below
                SymptomLog.symptom_code,
                func.count().label("cnt"),
            )
            # We need the encounter timestamp for the date; join is more
            # portable than a correlated sub-select.
        )
        # Raw SQL is clearer here and avoids SQLAlchemy date-truncation
        # quirks across dialects.
        raw = text(
            """
            SELECT
                DATE(pe.timestamp) AS day,
                sl.symptom_code,
                COUNT(*)           AS cnt
            FROM symptom_logs sl
            JOIN patient_encounters pe ON pe.id = sl.encounter_id
            WHERE pe.location_id = :loc
              AND pe.timestamp >= :start
            GROUP BY day, sl.symptom_code
            ORDER BY day
            """
        )
        result = await session.execute(
            raw, {"loc": location_id, "start": start}
        )
        rows = result.fetchall()

    # ── Pivot into per-symptom time-series ────────────────────────────────
    date_range = [
        (start + timedelta(days=d)).date()
        for d in range(lookback_days + 1)
    ]
    date_index = {d: i for i, d in enumerate(date_range)}
    series: dict[str, np.ndarray] = {}

    for day, code, cnt in rows:
        if code not in series:
            series[code] = np.zeros(len(date_range), dtype=np.float64)
        idx = date_index.get(day)
        if idx is not None:
            series[code][idx] = cnt

    return series


async def _process_location(location_id: str) -> list[AnomalyAlert]:
    """Run detection for a single location.  Returns any new alerts."""
    lookback = settings.anomaly_lookback_days
    threshold = settings.anomaly_z_threshold

    symptom_series = await _fetch_daily_symptom_counts(location_id, lookback)
    new_alerts: list[AnomalyAlert] = []

    for code, counts in symptom_series.items():
        if len(counts) < 2:
            # Not enough data to compute a meaningful baseline.
            continue

        # Offload tensor math to a worker thread.
        z, mean, std = await asyncio.to_thread(_compute_zscores, counts)

        if z > threshold:
            alert = AnomalyAlert(
                location_id=location_id,
                symptom_cluster=code,
                z_score=round(z, 4),
            )
            new_alerts.append(alert)
            logger.warning(
                "🚨 ALERT: %s @ %s — z=%.2f (mean=%.1f, std=%.1f, today=%.0f)",
                code,
                location_id,
                z,
                mean,
                std,
                counts[-1],
            )

    return new_alerts


async def run_anomaly_detection() -> None:
    """Top-level entry point – scans all active locations.

    This function is designed to be called from a background ``asyncio.Task``
    (spawned by the ``/trigger-detection`` endpoint) or from a periodic
    scheduler (e.g. APScheduler / cron).

    Workflow
    --------
    1. Discover distinct ``location_id`` values in recent encounters.
    2. For each location, compute per-symptom Z-scores against the
       rolling baseline.
    3. Persist any new alerts to the ``anomaly_alerts`` table.
    """
    logger.info("═══ Anomaly Detection Pipeline Started ═══")

    # 1 ─ Discover active locations
    async with async_session_factory() as session:
        cutoff = datetime.now(timezone.utc) - timedelta(
            days=settings.anomaly_lookback_days + 1
        )
        from app.models import PatientEncounter  # local to avoid circular

        result = await session.execute(
            select(PatientEncounter.location_id)
            .where(PatientEncounter.timestamp >= cutoff)
            .distinct()
        )
        locations: list[str] = list(result.scalars().all())

    if not locations:
        logger.info("No recent encounters found.  Nothing to analyse.")
        return

    logger.info("Scanning %d location(s): %s", len(locations), locations)

    # 2 ─ Run detection per location (concurrently)
    results = await asyncio.gather(
        *[_process_location(loc) for loc in locations],
        return_exceptions=True,
    )

    # 3 ─ Persist alerts
    all_alerts: list[AnomalyAlert] = []
    for r in results:
        if isinstance(r, BaseException):
            logger.error("Location processing failed: %s", r)
        else:
            all_alerts.extend(r)

    if all_alerts:
        async with async_session_factory() as session:
            session.add_all(all_alerts)
            await session.commit()
        logger.info("Persisted %d new anomaly alert(s).", len(all_alerts))
    else:
        logger.info("No anomalies detected across %d location(s).", len(locations))

    logger.info("═══ Anomaly Detection Pipeline Finished ═══")
