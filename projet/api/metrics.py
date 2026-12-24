"""Metriques Prometheus. Aucun label par requete, batiment ou horodatage (cardinalite bornee)."""

import json
import logging
from collections.abc import Iterable, Iterator
from pathlib import Path

from prometheus_client import REGISTRY, Counter, Gauge, Histogram
from prometheus_client.core import GaugeMetricFamily, Metric
from prometheus_client.registry import Collector

from api.config import settings
from monitoring.settings import load_thresholds

logger = logging.getLogger("energyflow.metrics")
METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"}

REQUESTS = Counter("energyflow_http_requests_total", "Requetes HTTP", ["method", "endpoint", "status"])
REQUEST_SECONDS = Histogram(
    "energyflow_http_request_duration_seconds",
    "Latence des requetes HTTP",
    ["method", "endpoint"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10, 30),
)
PREDICTIONS = Counter("energyflow_predictions_total", "Previsions de 24 h produites", ["model_version"])
PREDICTION_ERRORS = Counter(
    "energyflow_prediction_errors_total", "Previsions refusees ou en echec", ["reason"]
)
INFERENCE_SECONDS = Histogram(
    "energyflow_inference_duration_seconds",
    "Duree d'une prevision de 24 h",
    buckets=(0.01, 0.025, 0.05, 0.1, 0.2, 0.3, 0.5, 0.75, 1, 2, 5),
)
BATCH_SIZE = Histogram("energyflow_batch_size", "Demandes par lot", buckets=(1, 2, 5, 10, 20, 50, 100, 500))
MODEL_LOADED = Gauge("energyflow_model_loaded", "1 si un champion est charge en memoire")
MODEL_INFO = Gauge("energyflow_model_info", "Champion actif", ["version", "algorithm"])
MODEL_LOAD_SECONDS = Gauge("energyflow_model_load_seconds", "Duree du dernier chargement reussi")
MODEL_LOAD_FAILURES = Counter("energyflow_model_load_failures_total", "Chargements du champion en echec")
MODEL_REFERENCE = Gauge("energyflow_model_reference", "Metriques du champion a l'entrainement", ["metric"])
LOG_FAILURES = Counter("energyflow_prediction_log_failures_total", "Previsions non journalisees")


def observe_request(method: str, endpoint: str, status: int, seconds: float) -> None:
    method = method if method in METHODS else "OTHER"
    REQUESTS.labels(method, endpoint, str(status)).inc()
    REQUEST_SECONDS.labels(method, endpoint).observe(seconds)


def _read(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as error:
        logger.warning("Rapport de monitoring illisible (%s) : %s", path.name, type(error).__name__)
        return {}


def _gauge(name: str, text: str, values: Iterable[tuple[list[str], float | None]], labels=()) -> Metric:
    family = GaugeMetricFamily(name, text, labels=labels)
    for label_values, value in values:
        if value is not None:
            family.add_metric(label_values, float(value))
    return family


class ReportCollector(Collector):
    """Expose les derniers rapports de derive et de performance ainsi que les seuils actifs."""

    def collect(self) -> Iterator[Metric]:
        reports = settings.monitoring_dir / "reports"
        drift, performance = _read(reports / "drift_latest.json"), _read(reports / "performance_latest.json")
        yield _gauge(
            "energyflow_threshold",
            "Seuils actifs",
            [([name], value) for name, value in load_thresholds().items()],
            ["name"],
        )
        yield _gauge(
            "energyflow_report_timestamp_seconds",
            "Date du dernier rapport",
            [
                (["drift"], drift.get("generated_at_unix")),
                (["performance"], performance.get("generated_at_unix")),
            ],
            ["report"],
        )
        data, prediction = drift.get("data_drift", {}), drift.get("prediction_drift", {})
        yield _gauge(
            "energyflow_data_drift_share", "Part des variables en derive", [([], data.get("drifted_share"))]
        )
        yield _gauge(
            "energyflow_data_drift_detected",
            "1 si derive importante des donnees",
            [([], data.get("detected"))],
        )
        yield _gauge(
            "energyflow_feature_psi",
            "PSI par variable du modele",
            [([row["feature"]], row.get("psi")) for row in data.get("features", [])],
            ["feature"],
        )
        yield _gauge("energyflow_prediction_drift_psi", "PSI des predictions", [([], prediction.get("psi"))])
        yield _gauge(
            "energyflow_performance_matched_hours",
            "Heures prevues et observees",
            [([], performance.get("matched_hours"))],
        )
        yield _gauge(
            "energyflow_performance",
            "Performance mesuree sur valeurs reelles",
            [([name], value) for name, value in performance.get("metrics", {}).items()],
            ["metric"],
        )
        yield _gauge(
            "energyflow_performance_degraded",
            "1 si deterioration confirmee",
            [([], performance.get("degraded"))],
        )


REGISTRY.register(ReportCollector())
