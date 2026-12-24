import logging
import threading
import time
from datetime import UTC, datetime
from typing import Any

from api import metrics
from api.config import settings

logger = logging.getLogger("energyflow.model_service")


class ModelUnavailableError(RuntimeError):
    """Levée lorsque le modèle champion ne peut pas être chargé."""


class ModelService:
    def __init__(self) -> None:
        self._champion: Any | None = None
        self._last_error: str | None = None
        self._lock = threading.Lock()
        self.details: dict[str, Any] = {}

    def load_champion(self) -> bool:
        """Charge le champion. En cas d'échec, le modèle déjà en mémoire reste en service."""
        with self._lock:
            start = time.perf_counter()
            try:
                from monprojet.mlops import registry, tracking

                champion = registry.load_model()
                version = registry.get_version(champion.version)
                started = tracking.client().get_run(version.run_id).info.start_time
                self.details = {
                    "algorithm": version.tags.get("algorithm", "unknown"),
                    "run_id": version.run_id,
                    "trained_at": datetime.fromtimestamp(started / 1000, UTC).isoformat(timespec="seconds"),
                    "data_origin": version.tags.get("data_origin"),
                }
            except LookupError as exc:
                self._last_error = f"Aucun champion promu: {exc}"
            except Exception as exc:
                # Le détail peut contenir une adresse interne : il reste dans le journal.
                self._last_error = "Registre MLflow injoignable ou artefacts illisibles."
                logger.warning("Cause du refus: %s: %s", type(exc).__name__, str(exc)[:300])
            else:
                self._champion = champion
                self._last_error = None
                elapsed = time.perf_counter() - start
                self._publish(champion, elapsed)
                logger.info(
                    "Modèle champion chargé: %s (version=%s) en %.2f s",
                    settings.mlflow_model_name,
                    champion.version,
                    elapsed,
                )
                return True
            metrics.MODEL_LOAD_FAILURES.inc()
            logger.error("Échec de chargement du modèle champion: %s", self._last_error)
            return False

    def _publish(self, champion: Any, seconds: float) -> None:
        metrics.MODEL_LOADED.set(1)
        metrics.MODEL_LOAD_SECONDS.set(seconds)
        metrics.MODEL_INFO.clear()
        metrics.MODEL_INFO.labels(str(champion.version), self.details["algorithm"]).set(1)
        metrics.MODEL_REFERENCE.clear()
        for name in ("test_mae", "test_rmse", "test_r2", "test_coverage", "test_gain_vs_seasonal"):
            if name in champion.metrics:
                metrics.MODEL_REFERENCE.labels(name).set(champion.metrics[name])

    @property
    def is_ready(self) -> bool:
        return self._champion is not None

    @property
    def last_error(self) -> str | None:
        return self._last_error

    def get_model(self) -> Any:
        if self._champion is None:
            raise ModelUnavailableError(self._last_error or "Modèle champion indisponible.")
        return self._champion

    def reload(self) -> bool:
        return self.load_champion()


model_service = ModelService()
