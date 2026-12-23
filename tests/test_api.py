from datetime import datetime, timedelta
from unittest.mock import MagicMock
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from api.main import app
from api.services.model_service import model_service


@pytest.fixture
def client():
    return TestClient(app)


def test_health_ok(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_ready_503_when_no_model(client):
    model_service._champion = None
    r = client.get("/ready")
    assert r.status_code == 503


def test_predict_503_when_no_model(client):
    model_service._champion = None
    payload = {
        "building_id": "B01",
        "forecast_date": "2026-12-22",
        "unit": "kWh",
        "history": [{"timestamp": "2026-12-21T23:00:00", "consumption": 10.5}],
    }
    r = client.post("/predict", json=payload)
    assert r.status_code == 503


def test_predict_future_leakage_400(client):
    mock_model = MagicMock()
    mock_model.version = "1"
    model_service._champion = mock_model

    payload = {
        "building_id": "B01",
        "forecast_date": "2026-12-22",
        "unit": "kWh",
        "history": [{"timestamp": "2026-12-22T01:00:00", "consumption": 12.0}],
    }
    r = client.post("/predict", json=payload)
    assert r.status_code == 400


def test_predict_success_with_fixture(client):
    start = datetime(2026, 12, 22, 0, 0)
    mock_df = pd.DataFrame(
        [
            {
                "timestamp": (start + timedelta(hours=h)).isoformat(),
                "prediction": 10.0 + h,
                "q10": 8.0 + h,
                "q50": 10.0 + h,
                "q90": 12.0 + h,
            }
            for h in range(24)
        ]
    )
    mock_model = MagicMock()
    mock_model.version = "v1-test-fixture"
    mock_model.forecast_day.return_value = mock_df
    model_service._champion = mock_model

    payload = {
        "building_id": "B01",
        "forecast_date": "2026-12-22",
        "unit": "kWh",
        "history": [{"timestamp": "2026-12-21T23:00:00", "consumption": 10.5}],
    }
    r = client.post("/predict", json=payload)
    assert r.status_code == 200
    body = r.json()
    assert len(body["predictions"]) == 24
    assert body["model_version"] == "v1-test-fixture"


def test_predict_batch_preserves_order(client):
    model_service._champion = None
    payload = {
        "requests": [
            {"building_id": "B01", "forecast_date": "2026-12-22", "unit": "kWh",
             "history": [{"timestamp": "2026-12-21T23:00:00", "consumption": 10.5}]},
            {"building_id": "B02", "forecast_date": "2026-12-22", "unit": "invalid",
             "history": [{"timestamp": "2026-12-21T23:00:00", "consumption": 10.5}]},
        ]
    }
    r = client.post("/predict/batch", json=payload)
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 2
    assert [item["index"] for item in body["results"]] == [0, 1]
    assert body["results"][0]["status"] == "error"
    assert body["results"][1]["status"] == "error"


def test_invalid_unit_422(client):
    mock_model = MagicMock()
    mock_model.version = "1"
    model_service._champion = mock_model
    r = client.post("/predict", json={
        "building_id": "B01",
        "forecast_date": "2026-12-22",
        "unit": "MW",
        "history": [{"timestamp": "2026-12-21T23:00:00", "consumption": 10.5}],
    })
    assert r.status_code == 422


def test_quantile_incoherence_500(client):
    mock_model = MagicMock()
    mock_model.version = "1"
    mock_model.forecast_day.return_value = pd.DataFrame([
        {"timestamp": f"2026-12-22T{h:02d}:00:00", "prediction": 10, "q10": 12,
         "q50": 11, "q90": 10}
        for h in range(24)
    ])
    model_service._champion = mock_model
    r = client.post("/predict", json={
        "building_id": "B01",
        "forecast_date": "2026-12-22",
        "unit": "kWh",
        "history": [{"timestamp": "2026-12-21T23:00:00", "consumption": 10.5}],
    })
    assert r.status_code == 500
