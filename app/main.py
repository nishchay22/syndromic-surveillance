"""
Syndromic Surveillance System – FastAPI application entry point.

Run locally with::

    uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

The application exposes three versioned endpoint groups under ``/api/v1``:

- **Ingestion**  – batch-insert patient encounters + symptoms.
- **Alerts**     – query triggered anomaly alerts.
- **Detection**  – trigger the background anomaly-detection pipeline.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from collections.abc import AsyncGenerator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import create_tables, dispose_engine
from app.routers import alerts, detection, ingest

# ── Logging ──────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.DEBUG if settings.debug else logging.INFO,
    format="%(asctime)s │ %(levelname)-8s │ %(name)s │ %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


# ── Lifespan ─────────────────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None, None]:
    """Startup / shutdown lifecycle hook.

    On startup:
      - Attempt to create database tables (non-fatal if DB is unavailable).

    On shutdown:
      - Dispose the SQLAlchemy connection pool cleanly.
    """
    logger.info("🚀 Starting %s …", settings.project_name)
    try:
        await create_tables()
        logger.info("✅ Database tables ensured.")
    except Exception as exc:
        # Don't crash the process if the DB isn't reachable yet.
        # The app can still serve /health and will connect on first request.
        logger.warning(
            "⚠️  Could not reach database during startup (%s: %s). "
            "Tables will be created on first successful connection.",
            type(exc).__name__,
            exc,
        )
    yield
    logger.info("🛑 Shutting down …")
    await dispose_engine()
    logger.info("✅ Connection pool disposed.")


# ── Application ──────────────────────────────────────────────────────────────
app = FastAPI(
    title=settings.project_name,
    version="0.1.0",
    description=(
        "Real-time syndromic surveillance API.  Ingests patient encounter "
        "data, detects statistical anomalies in symptom frequencies, and "
        "surfaces epidemic alerts."
    ),
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

# ── CORS (allow everything in dev; lock down in production) ──────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Mount versioned routers ──────────────────────────────────────────────────
app.include_router(ingest.router, prefix=settings.api_v1_prefix)
app.include_router(alerts.router, prefix=settings.api_v1_prefix)
app.include_router(detection.router, prefix=settings.api_v1_prefix)


# ── Health check ─────────────────────────────────────────────────────────────
@app.get(
    "/health",
    tags=["Ops"],
    summary="Liveness probe",
)
async def health() -> dict[str, str]:
    """Return a simple liveness response for orchestrators / load-balancers."""
    return {"status": "ok"}
