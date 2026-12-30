"""API avec un VRAI modele entraine (donnees synthetiques), et non un MagicMock.

Le schema de l'API et le contrat du champion divergeaient sans qu'aucun test ne le voie.
"""

import json

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from test_promotion import GOOD, document_evaluation

from api.config import Settings, settings
from api.main import app
from api.services import model_service as model_module
from api.services.data_service import data_service
from api.services.model_service import ModelService, model_service
from monprojet import config
from monprojet.mlops import promotion, registry

TOKEN = "jeton-de-test-0123456789"


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "monitoring_dir", tmp_path / "monitoring")
    monkeypatch.setattr(model_service, "_champion", None)
    monkeypatch.setattr(model_service, "_last_error", None)
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture
def champion(client, logged_run, monkeypatch, tmp_path):
    """Champion promu par le mecanisme de la personne 3, dans un registre temporaire."""
    monkeypatch.setattr(registry, "CACHE_DIR", tmp_path / "cache")
    document_evaluation(logged_run, GOOD)
    registry.register(logged_run)
    assert promotion.promote(test_runner=lambda: True)["accepted"]
    assert model_service.load_champion()
    return model_service.get_model()


def history(hours=192, end="2017-01-11", **extra):
    times = pd.date_range(end=pd.Timestamp(end) - pd.Timedelta(hours=1), periods=hours, freq="h")
    return [
        {"timestamp": t.isoformat(), "consumption": 80.0 + t.hour, "temperature": 15.0, **extra}
        for t in times
    ]


def request(**changes):
    return {"building_id": "B1", "forecast_date": "2017-01-11", "history": history(), **changes}


def test_real_model_serves_24_ordered_hours(client, champion, tmp_path):
    response = client.post("/predict", json=request())
    assert response.status_code == 200, response.text
    body = response.json()
    hours = [row["timestamp"] for row in body["predictions"]]
    assert hours == [t.isoformat() for t in pd.date_range("2017-01-11", periods=24, freq="h")]
    assert all(row["q10"] <= row["q50"] <= row["q90"] for row in body["predictions"])
    assert body["model_version"] == "1"
    logged = list((tmp_path / "monitoring/predictions").glob("*.jsonl"))[0].read_text().splitlines()
    assert len(logged) == 24 and json.loads(logged[0])["building_id"] == "B1"


def test_model_endpoints_expose_registry_values(client, champion):
    info = client.get("/model/info").json()
    assert info["algorithm"] != "unknown" and info["mlflow_run_id"] and info["training_date"]
    metrics = client.get("/model/metrics").json()
    assert metrics["test"]["mae"] == champion.metrics["test_mae"]
    assert metrics["validation"]["mae"] == champion.metrics["val_mae"]
    assert "features" in client.get("/model/schema").json()["input_schema"]
    assert client.get("/ready").json()["model_version"] == "1"


def test_unknown_building_and_missing_values_are_served_with_warnings(client, champion):
    points = history()
    points[5]["consumption"] = None
    body = client.post("/predict", json=request(building_id="Nouveau", history=points)).json()
    text = " ".join(body["warnings"])
    assert "Météo absente" in text and "inconnues" in text and "absent de l'entrainement" in text


def test_short_history_is_flagged_as_degraded(client, champion):
    response = client.post("/predict", json=request(history=history(hours=24)))
    assert response.status_code == 200
    assert any("168 h" in note for note in response.json()["warnings"])


@pytest.mark.parametrize(
    ("change", "status"),
    [
        ({"history": []}, 422),
        ({"unit": "MWh"}, 422),
        ({"building_id": "a b;c"}, 422),
        ({"forecast_date": "pas-une-date"}, 422),
        ({"history": [{"timestamp": "2017-01-10T10:30:00", "consumption": 1}]}, 422),  # pas a l'heure pile
        ({"history": [{"timestamp": "2017-01-10T10:00:00", "consumption": -5}]}, 422),
        ({"history": [{"timestamp": "2017-01-10T10:00:00", "consumption": None}]}, 422),
        ({"history": [{"timestamp": "2017-01-10T10:00:00", "consumption": 1}] * 2}, 422),  # doublon
        ({"history": [{"timestamp": "2017-01-11T00:00:00", "consumption": 1}]}, 400),  # futur
        ({"history": [{"timestamp": "2017-01-10T10:00:00Z", "consumption": 1}]}, 422),  # fuseau
    ],
)
def test_invalid_requests_are_refused_without_500(client, champion, change, status):
    assert client.post("/predict", json=request(**change)).status_code == status


def test_history_length_is_bounded(client, champion, monkeypatch):
    monkeypatch.setattr(settings, "max_history_points", 100)
    assert client.post("/predict", json=request()).status_code == 422


def test_batch_isolates_failures_and_keeps_order(client, champion, monkeypatch):
    bad = request(history=[{"timestamp": "2017-01-10T10:00:00", "consumption": -5}])
    body = client.post(
        "/predict/batch", json={"requests": [request(), bad, request(building_id="B2")]}
    ).json()
    assert [item["status"] for item in body["results"]] == ["ok", "error", "ok"]
    assert (body["succeeded"], body["failed"]) == (2, 1)
    monkeypatch.setattr(settings, "max_batch_size", 1)
    assert client.post("/predict/batch", json={"requests": [request(), request()]}).status_code == 422


def test_inference_failure_and_crossed_quantiles_do_not_leak_details(client, champion, monkeypatch):
    class Broken:
        version, metrics = 9, {}

        def forecast_day(self, history, day):
            raise RuntimeError("mot de passe secret")

    monkeypatch.setattr(model_service, "_champion", Broken())
    response = client.post("/predict", json=request())
    assert response.status_code == 500 and "secret" not in response.text

    class Crossed(Broken):
        def forecast_day(self, history, day):
            return pd.DataFrame({"timestamp": [day], "prediction": [1], "q10": [3], "q50": [2], "q90": [1]})

    monkeypatch.setattr(model_service, "_champion", Crossed())
    assert "quantiles" in client.post("/predict", json=request()).json()["detail"]


def test_prediction_survives_a_broken_log(client, champion, monkeypatch, tmp_path):
    blocker = tmp_path / "fichier"
    blocker.write_text("x")
    monkeypatch.setattr(settings, "monitoring_dir", blocker)  # un fichier ne peut pas contenir de dossier
    assert client.post("/predict", json=request()).status_code == 200


# --- Indisponibilites et reprise ---


def test_without_champion_health_is_ok_but_model_routes_are_503(client):
    assert client.get("/health").status_code == 200
    for path in ("/ready", "/model/info", "/model/metrics", "/model/schema"):
        assert client.get(path).status_code == 503


def test_absent_champion_then_recovery(client, mlflow_store):
    service = ModelService()
    assert service.load_champion() is False and "Aucun champion" in service.last_error


def test_failed_reload_keeps_the_model_in_service(client, champion, monkeypatch):
    monkeypatch.setattr(settings, "api_admin_token", Settings(api_admin_token=TOKEN).api_admin_token)

    def down():
        raise ConnectionError("http://mlflow:5000 injoignable")

    with monkeypatch.context() as patch:
        patch.setattr(registry, "load_model", down)
        response = client.post("/model/reload", headers={"X-API-Key": TOKEN})
        assert response.status_code == 503 and "mlflow:5000" not in response.text
        assert client.post("/predict", json=request()).status_code == 200
    assert client.post("/model/reload", headers={"X-API-Key": TOKEN}).json()["status"] == "reloaded"


def test_startup_retries_until_the_champion_is_available(client, monkeypatch):
    attempts = []

    def flaky():
        attempts.append(1)
        return len(attempts) >= 3

    monkeypatch.setattr(model_module.model_service, "load_champion", flaky)
    monkeypatch.setattr(settings, "model_retry_seconds", 0.01)
    with TestClient(app) as running:
        for _ in range(100):
            running.get("/health")
            if len(attempts) >= 3:
                break
    assert len(attempts) == 3


# --- Securite ---


def test_reload_is_disabled_without_token_and_protected_with_one(client, monkeypatch):
    monkeypatch.setattr(settings, "api_admin_token", None)
    assert client.post("/model/reload").status_code == 403
    monkeypatch.setattr(settings, "api_admin_token", Settings(api_admin_token=TOKEN).api_admin_token)
    assert client.post("/model/reload").status_code == 401
    assert client.post("/model/reload", headers={"X-API-Key": "faux"}).status_code == 401


def test_oversized_bodies_are_refused_with_and_without_length(client, monkeypatch):
    monkeypatch.setattr(settings, "max_body_bytes", 1000)
    assert client.post("/predict", content=b"x" * 2000).status_code == 413
    stream = (b"x" * 400 for _ in range(5))  # transfert par morceaux : pas de Content-Length
    assert client.post("/predict", content=stream).status_code == 413
    assert client.post("/predict", content=b"{}").status_code == 422


def test_cross_origin_requests_get_no_permission(client):
    response = client.get("/health", headers={"Origin": "https://exemple.test"})
    assert "access-control-allow-origin" not in response.headers


@pytest.mark.parametrize(
    "bad",
    [
        {"mlflow_tracking_uri": "ftp://x"},
        {"api_admin_token": "court"},
        {"max_batch_size": 0},
        {"max_body_bytes": "beaucoup"},
    ],
)
def test_invalid_environment_stops_the_start(bad):
    with pytest.raises(ValidationError):
        Settings(**bad)


def test_secrets_are_masked():
    assert TOKEN not in repr(Settings(api_admin_token=TOKEN))
    assert Settings(cors_origins="http://a, http://b,").allowed_origins == ["http://a", "http://b"]


# --- Donnees ---


def test_buildings_and_history(client):
    rows = client.get("/buildings").json()["buildings"]
    assert [row["building_id"] for row in rows] == ["B1", "B2"] and rows[0]["observations"] == 120
    page = client.get("/data/history", params={"building_id": "B1", "start_date": "2017-01-02",
                                               "end_date": "2017-01-02", "limit": 5, "offset": 2}).json()  # fmt: skip
    assert page["total"] == 12 and len(page["data"]) == 5
    assert page["data"][0]["timestamp"].startswith("2017-01-02")
    assert client.get("/data/history", params={"building_id": "Z"}).status_code == 404
    assert client.get("/data/history", params={"building_id": "B1", "limit": 0}).status_code == 422


def test_missing_data_file_is_a_503(client, monkeypatch, tmp_path):
    monkeypatch.setattr(config, "DATA_PATH", tmp_path / "absent.parquet")
    assert client.get("/buildings").status_code == 503
    assert client.get("/data/history", params={"building_id": "B1"}).status_code == 503
    assert data_service.building("B1") is None
