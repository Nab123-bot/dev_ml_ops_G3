"""Metriques Prometheus, seuils, tableaux de bord et exporter de conteneurs."""

import json
import re

import pytest
import yaml
from fastapi.testclient import TestClient
from prometheus_client import CollectorRegistry, generate_latest

from api.config import settings
from api.main import app
from api.services.model_service import model_service
from monitoring import settings as monitoring_settings
from monitoring.container_exporter import ContainerCollector, usage
from monprojet import config

MONITORING = config.ROOT / "monitoring"


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "monitoring_dir", tmp_path)
    monkeypatch.setattr(model_service, "_champion", None)  # un autre test a pu charger un modele
    return TestClient(app, raise_server_exceptions=False)


def scrape(client) -> str:
    response = client.get("/metrics")
    assert response.status_code == 200
    return response.text


def value(text: str, series: str) -> float:
    return next(
        (float(line.rsplit(" ", 1)[1]) for line in text.splitlines() if line.startswith(series + " ")), 0.0
    )


def test_requests_and_errors_are_counted(client):
    series = 'energyflow_http_requests_total{endpoint="/ready",method="GET",status="503"}'
    before = value(scrape(client), series)
    client.get("/ready")
    text = scrape(client)
    assert value(text, series) == before + 1
    assert "energyflow_model_loaded 0.0" in text


def test_labels_stay_bounded(client):
    for number in range(30):
        client.get(f"/inconnu/{number}")
    client.request("BIDULE", "/health")
    text = scrape(client)
    assert "/inconnu/" not in text and 'endpoint="unmatched"' in text
    assert "BIDULE" not in text and "building_id" not in text and "request_id" not in text


def test_reports_are_exposed_and_broken_reports_ignored(client, tmp_path):
    reports = tmp_path / "reports"
    reports.mkdir()
    (reports / "drift_latest.json").write_text(json.dumps({
        "generated_at_unix": 10, "data_drift": {"detected": True, "drifted_share": 0.5,
        "features": [{"feature": "sqm", "psi": 0.4}, {"feature": "vide", "psi": None}]},
        "prediction_drift": {"psi": 0.1}}))  # fmt: skip
    (reports / "performance_latest.json").write_text("{tronque")
    text = scrape(client)
    assert "energyflow_data_drift_detected 1.0" in text
    assert 'energyflow_feature_psi{feature="sqm"} 0.4' in text and 'feature="vide"' not in text
    assert "energyflow_performance_degraded " not in text.replace("# HELP energyflow_performance_degraded ", "").replace(
        "# TYPE energyflow_performance_degraded ", "")  # fmt: skip


def test_thresholds_come_from_params_and_environment(monkeypatch):
    monkeypatch.setenv("ENERGYFLOW_THRESHOLD_PSI_MAX", "0.35")
    monkeypatch.setenv("ENERGYFLOW_THRESHOLD_COVERAGE_MIN", "0.1")  # critere du modele : non modifiable ici
    limits = monitoring_settings.load_thresholds()
    assert limits["psi_max"] == 0.35
    assert limits["coverage_min"] == config.PARAMS["acceptance"]["coverage_min"]
    monkeypatch.setenv("ENERGYFLOW_THRESHOLD_PSI_MAX", "beaucoup")
    with pytest.raises(ValueError, match="PSI_MAX"):
        monitoring_settings.load_thresholds()


def exported_names(client) -> set[str]:
    source = (config.ROOT / "api/metrics.py").read_text(encoding="utf-8")
    source += (MONITORING / "container_exporter.py").read_text(encoding="utf-8")
    return set(re.findall(r'"(energyflow_[a-z0-9_]+)"', source))


def test_dashboards_and_alerts_use_existing_metrics(client):
    known = exported_names(client)
    text = (MONITORING / "prometheus/alerts.yml").read_text(encoding="utf-8")
    boards = list((MONITORING / "grafana/dashboards").glob("*.json"))
    assert len(boards) == 3
    for path in boards:
        board = json.loads(path.read_text(encoding="utf-8"))
        assert {panel["datasource"]["uid"] for panel in board["panels"]} == {"prometheus"}
        text += " ".join(target["expr"] for panel in board["panels"] for target in panel["targets"])
    for name in set(re.findall(r"\benergyflow_[a-z0-9_]+", text)):
        assert name in known or re.sub(r"_(total|bucket)$", "", name) in known, name


def test_every_alert_threshold_exists():
    text = (MONITORING / "prometheus/alerts.yml").read_text(encoding="utf-8")
    names = set(re.findall(r'energyflow_threshold\{name="([a-z0-9_]+)"', text))
    assert names and names <= set(monitoring_settings.load_thresholds())
    assert len(yaml.safe_load(text)["groups"]) == 2


CONTAINER = {"Id": "abc", "State": "running", "Status": "Up 2 minutes (healthy)",
             "Labels": {"com.docker.compose.service": "api"}}  # fmt: skip
STATS = {"cpu_stats": {"cpu_usage": {"total_usage": 3_000_000_000}},
         "memory_stats": {"usage": 500, "limit": 1000, "stats": {"inactive_file": 100}}}  # fmt: skip


def exporter(get) -> str:
    registry = CollectorRegistry()
    registry.register(ContainerCollector("energyflow", get))
    return generate_latest(registry).decode()


def test_container_exporter():
    stopped = {**CONTAINER, "Id": "def", "State": "exited", "Status": "Exited (1)",
               "Labels": {"com.docker.compose.service": "mlflow"}}  # fmt: skip
    job = {
        **CONTAINER,
        "Labels": {"com.docker.compose.service": "drift", "com.docker.compose.oneoff": "True"},
    }
    text = exporter(lambda url: STATS if "stats" in url else [CONTAINER, stopped, job])
    assert usage(STATS) == (3.0, 400, 1000)
    assert 'energyflow_container_cpu_seconds_total{service="api"} 3.0' in text
    assert 'energyflow_container_running{service="mlflow"} 0.0' in text
    assert 'energyflow_container_healthy{service="api"} 1.0' in text and "drift" not in text


def test_container_exporter_survives_docker_failure():
    def down(url):
        raise ConnectionRefusedError

    assert "energyflow_docker_up 0.0" in exporter(down)
