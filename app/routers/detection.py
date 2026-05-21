"""
Router: trigger the anomaly detection background task.

POST /api/v1/trigger-detection
"""

from __future__ import annotations

import asyncio
import logging
import uuid

from fastapi import APIRouter, status

from app.schemas import DetectionTriggerResponse
from app.services.anomaly_detector import run_anomaly_detection

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Detection"])

# In-memory registry of running tasks so we can report status.
# In production, replace with Celery / ARQ / a proper task queue.
_running_tasks: dict[str, asyncio.Task[None]] = {}


@router.post(
    "/trigger-detection",
    response_model=DetectionTriggerResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Trigger anomaly detection",
    description=(
        "Enqueues the anomaly-detection pipeline as an ``asyncio`` "
        "background task and returns immediately with a task identifier."
    ),
)
async def trigger_detection() -> DetectionTriggerResponse:
    """Kick off the anomaly-detection pipeline in the background.

    The detection logic runs inside an ``asyncio.Task`` so it does not
    block the calling request.  Heavy PyTorch inference is offloaded to
    a thread-pool executor inside the service layer.

    Returns
    -------
    DetectionTriggerResponse
        Includes a ``task_id`` that can later be used to poll status
        (status polling endpoint is a natural follow-up feature).
    """
    task_id = str(uuid.uuid4())

    async def _wrapped() -> None:
        """Wrapper that logs lifecycle and cleans up the registry."""
        try:
            logger.info("Detection task %s started.", task_id)
            await run_anomaly_detection()
            logger.info("Detection task %s completed successfully.", task_id)
        except Exception:
            logger.exception("Detection task %s failed.", task_id)
        finally:
            _running_tasks.pop(task_id, None)

    task = asyncio.create_task(_wrapped(), name=f"anomaly-{task_id}")
    _running_tasks[task_id] = task

    return DetectionTriggerResponse(
        status="accepted",
        task_id=task_id,
        message=(
            "Anomaly detection pipeline queued.  "
            "Results will appear in the /alerts endpoint."
        ),
    )
