"""Journal des previsions : une ligne JSON par heure prevue, relu par monitoring.drift.performance."""

import json
import logging
import threading
from datetime import UTC, datetime

from api import metrics
from api.config import settings
from api.schemas import PredictResponse

logger = logging.getLogger("energyflow.prediction_log")
_lock = threading.Lock()


def record(response: PredictResponse) -> None:
    """Une panne du journal ne doit jamais empecher de rendre la prevision."""
    if not settings.prediction_log:
        return
    now = datetime.now(UTC)
    path = settings.monitoring_dir / "predictions" / f"{now:%Y-%m-%d}.jsonl"
    lines = [
        json.dumps(
            {
                "logged_at": now.isoformat(),
                "building_id": row.building_id,
                "timestamp": row.timestamp.isoformat(),
                "model_version": row.model_version,
                "prediction": row.prediction,
                "q10": row.q10,
                "q50": row.q50,
                "q90": row.q90,
            }
        )
        + "\n"
        for row in response.predictions
    ]
    try:
        with _lock:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as handle:
                handle.writelines(lines)
    except OSError as error:
        metrics.LOG_FAILURES.inc()
        logger.error("Prévision non journalisée: %s", type(error).__name__)
