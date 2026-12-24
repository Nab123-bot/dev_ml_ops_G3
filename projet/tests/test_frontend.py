"""Interface Streamlit executee sans navigateur (AppTest), API simulee."""

import io
import sys

import httpx
import pytest
from streamlit.testing.v1 import AppTest

from frontend.history import MAX_FILE_BYTES, InvalidHistoryError, read_history
from monprojet import config

FRONTEND = config.ROOT / "frontend"
BUILDING = {
    "building_id": "B1",
    "observations": 10,
    "first": "2017-01-01T00:00:00",
    "last": "2017-01-31T23:00:00",
}
HOURS = [{"timestamp": f"2017-01-31T{h:02}:00:00", "prediction": 10.0, "q10": 8.0, "q50": 10.0, "q90": 12.0,
          "building_id": "B1", "model_version": "2", "unit": "kWh"} for h in range(24)]  # fmt: skip
ANSWERS = {
    "/health": {"status": "ok"},
    "/ready": {"model_version": "2"},
    "/buildings": {"buildings": [BUILDING]},
    "/data/history": {"total": 1, "data": [{"timestamp": "2017-01-30T00:00:00", "consumption": 5.0}]},
    "/predict": {"predictions": HOURS, "warnings": ["Météo absente"]},
    "/model/metrics": {"validation": {"mae": 4.9}, "test": {"mae": 5.344, "coverage": 0.8028},
                       "baseline_improvement": {"test": 0.1507}},
    "/model/info": {"champion_version": "2"},
}  # fmt: skip


@pytest.fixture
def app(monkeypatch):
    """Fonction qui ouvre une page ; `answers` permet de simuler une panne."""
    monkeypatch.syspath_prepend(str(FRONTEND))
    answers = dict(ANSWERS)

    def handler(request):
        answer = answers[request.url.path]
        if isinstance(answer, Exception):
            raise answer
        return answer if isinstance(answer, httpx.Response) else httpx.Response(200, json=answer)

    original = httpx.Client

    def client(**options):
        return original(transport=httpx.MockTransport(handler), **options)

    monkeypatch.setattr(httpx, "Client", client)

    def open_page(page, **changes):
        answers.update({"/" + key.replace("__", "/"): value for key, value in changes.items()})
        running = AppTest.from_file(str(FRONTEND / "app.py"), default_timeout=30).run()
        running.sidebar.radio[0].set_value(page).run()
        assert not running.exception
        return running

    yield open_page
    for name in ("api_client", "history"):
        sys.modules.pop(name, None)


def test_overview_shows_live_state(app):
    page = app("Overview")
    assert [metric.value for metric in page.metric] == ["Online", "2", "24h"]
    assert "1 bâtiments" in page.subheader[0].value


def test_forecast_from_api_history(app):
    page = app("Forecasting")
    page.button[0].click().run()
    assert not page.exception and not page.error
    assert page.warning[0].value == "Météo absente" and len(page.dataframe[0].value) == 24


def test_forecast_without_file_and_with_refused_request(app):
    page = app("Forecasting")
    page.main.radio[0].set_value("Fichier CSV").run()
    page.button[0].click().run()
    assert "Choisir d'abord" in page.error[0].value
    detail = [{"loc": ["body", "history"], "msg": "trop court"}]
    page = app("Forecasting", predict=httpx.Response(422, json={"detail": detail}))
    page.button[0].click().run()
    assert "history : trop court" in page.error[0].value


def test_analytics_performance_and_registry_pages(app):
    page = app("Energy Analytics")
    page.button[0].click().run()
    assert "1 heures affichées sur 1" in page.caption[0].value
    page = app("Model Performance")
    assert [metric.value for metric in page.metric] == ["5.344 kWh", "15.07%", "80.28%"]
    assert "champion_version" in app("Model Registry").json[0].value
    assert app("Batch Prediction").title[0].value == "Batch Prediction"


@pytest.mark.parametrize("failure", [httpx.ConnectError("arret"), httpx.ReadTimeout("lent")])
def test_api_failure_never_breaks_a_page(app, failure):
    down = dict.fromkeys(["health", "ready", "buildings", "model__metrics", "model__info"], failure)
    assert app("Overview", **down).metric[1].value == "Indisponible"
    assert app("Model Performance").error and app("Model Registry").error


def csv(text):
    return io.StringIO(text)


def test_history_csv_accepts_both_formats():
    points, building = read_history(
        csv("timestamp,consumption\n2017-01-01 00:00,5\n2017-01-01 01:00,\n"), "B1"
    )
    assert points[0] == {"timestamp": "2017-01-01T00:00:00", "consumption": 5.0} and building is None
    assert points[1]["consumption"] is None  # null et non NaN
    text = "timestamp,meter_reading,building_id,air_temperature,sqm\n2017-01-01,5,B1,20,100\n2017-01-01,9,B2,20,100\n"
    points, building = read_history(csv(text), "B1")
    assert len(points) == 1 and points[0]["temperature"] == 20 and building == {"sqm": 100}


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("", "CSV lisible"),
        ("a,b\n1,2\n", "Colonnes absentes"),
        ("timestamp,consumption\n2017-01-01,abc\n", "Valeur invalide"),
        ("timestamp,consumption\nhier,1\n", "Valeur invalide"),
        ("timestamp,consumption\n,1\n", "horodatage"),
        ("timestamp,consumption,building_id\n2017-01-01,1,B9\n", "Aucune ligne"),
    ],
)
def test_invalid_csv_is_explained(text, message):
    with pytest.raises(InvalidHistoryError, match=message):
        read_history(csv(text), "B1")


def test_binary_and_oversized_files_are_refused():
    with pytest.raises(InvalidHistoryError):
        read_history(io.BytesIO(b"\xff\xfe\x00\x01" * 10), "B1")
    big = io.BytesIO(b"x")
    wrapper = type("Upload", (), {"size": MAX_FILE_BYTES + 1, "read": big.read})()
    with pytest.raises(InvalidHistoryError, match="volumineux"):
        read_history(wrapper, "B1")


def test_batch_page(app):
    result = {"index": 0, "building_id": "B1", "forecast_date": "2017-02-01", "status": "ok", "error": None,
              "data": {"predictions": HOURS}}  # fmt: skip
    refused = {**result, "index": 1, "status": "error", "error": "historique insuffisant", "data": None}
    page = app("Batch Prediction", predict__batch={
        "total": 2, "succeeded": 1, "failed": 1, "results": [result, refused]})  # fmt: skip
    page.file_uploader[0].upload("lot.json", b'{"requests": []}', "application/json").run()
    page.button[0].click().run()
    assert not page.exception
    assert any("1 réussies, 1 refusées sur 2" in item.value for item in page.markdown)
    assert list(page.dataframe[0].value["status"]) == ["ok", "error"]


@pytest.mark.parametrize("content", [b"pas du JSON", b"[1, 2]"])
def test_batch_page_explains_invalid_files(app, content):
    page = app("Batch Prediction")
    page.file_uploader[0].upload("lot.json", content, "application/json").run()
    page.button[0].click().run()
    assert not page.exception and "JSON invalide" in page.error[0].value
