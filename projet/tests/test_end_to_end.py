"""Chaine complete : donnees -> DVC -> MLflow -> champion -> API -> Streamlit.

- Version rapide (CI) : donnees SYNTHETIQUES au format BDG2, projet et registre temporaires.
- Version reelle : ENERGYFLOW_E2E=1, avec les donnees BDG2 et le champion du registre configure.
"""

import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
import numpy as np
import pandas as pd
import pytest
from mlops_fixtures import isolated_project, remove_tree

from monprojet import config


@pytest.fixture
def short_tmp():
    path = Path(tempfile.mkdtemp(prefix="ef"))
    yield path
    remove_tree(path)


@pytest.fixture
def serve():
    """Demarre la vraie API avec Uvicorn dans un dossier donne et attend le champion."""
    running = []

    def start(project: Path, env: dict) -> str:
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        log = (project / "api.log").open("w")
        command = [sys.executable, "-m", "uvicorn", "api.main:app", "--port", str(port)]
        running.append((subprocess.Popen(command, cwd=project, env=env, stdout=log, stderr=log), log))
        url = f"http://127.0.0.1:{port}"
        for _ in range(120):
            try:
                if httpx.get(f"{url}/ready", trust_env=False).status_code == 200:
                    return url
            except httpx.HTTPError:
                pass
            time.sleep(0.5)
        pytest.fail((project / "api.log").read_text()[-3000:])

    yield start
    for process, log in running:
        process.terminate()
        process.wait(timeout=20)
        log.close()


# Execute dans un processus separe : l'interface lit API_BASE_URL a l'import.
SHOW_FORECAST = """
import sys
sys.path.insert(0, "frontend")
from streamlit.testing.v1 import AppTest
page = AppTest.from_file("frontend/app.py", default_timeout=60).run()
page.sidebar.radio[0].set_value("Forecasting").run()
page.button[0].click().run()
assert not page.exception and not page.error, (page.exception, page.error)
table = page.dataframe[0].value
assert len(table) == 24 and table.q10.le(table.q90).all()
print("AFFICHE", table.building_id.iloc[0], table.prediction.round(6).tolist())
"""


def show_forecast(project: Path, env: dict, url: str) -> str:
    done = subprocess.run([sys.executable, "-W", "ignore", "-c", SHOW_FORECAST], cwd=project, capture_output=True,
                          text=True, env={**env, "API_BASE_URL": url, "NO_PROXY": "127.0.0.1"})  # fmt: skip
    assert done.returncode == 0, done.stderr[-3000:]
    return next(line for line in done.stdout.splitlines() if line.startswith("AFFICHE"))


def test_synthetic_chain_from_raw_files_to_dashboard(short_tmp, serve):
    project, run = isolated_project(short_tmp)
    run(sys.executable, "-m", "dvc", "repro")
    # Les regles de promotion ont leurs propres tests ; ici l'alias est pose directement sur ce registre
    # temporaire, car un modele entraine sur 30 jours synthetiques n'a pas a atteindre les criteres BDG2.
    run(sys.executable, "-c",
        "from monprojet.mlops import registry, tracking\n"
        "item = registry.alias_version('candidate')\n"
        "tracking.client().set_registered_model_alias(tracking.model_name(), 'champion', item.version)")  # fmt: skip
    env = {**os.environ, "MLFLOW_TRACKING_URI": f"sqlite:///{(short_tmp / 'mlflow.db').as_posix()}",
           "PYTHONPATH": str(project)}  # fmt: skip
    env.pop("MONITORING_DIR", None)
    url = serve(project, env)
    assert httpx.get(f"{url}/model/info", trust_env=False).json()["data_origin"] == "non-BDG2"
    assert "Synth_A" in show_forecast(project, env, url)
    assert len(list((project / "monitoring_data/predictions").glob("*.jsonl"))) == 1


@pytest.mark.skipif(
    os.getenv("ENERGYFLOW_E2E") != "1", reason="ENERGYFLOW_E2E=1 : BDG2 et registre reel requis"
)
def test_real_champion_beats_the_seasonal_baseline_through_the_api():
    """Vraies mesures BDG2, vrai champion : API deja demarree (API_BASE_URL)."""
    url = os.getenv("API_BASE_URL", "http://127.0.0.1:8000")
    http = httpx.Client(base_url=url, timeout=60, trust_env=False)
    assert http.get("/model/info").json()["data_origin"] == "BDG2"
    data = pd.read_parquet(config.ROOT / "data/processed/energy_hourly.parquet")
    errors: dict[str, list] = {"model": [], "seasonal_24": []}
    for name in sorted(data.building_id.unique()):
        serie = data[data.building_id == name].set_index("timestamp").meter_reading
        for day in pd.date_range("2017-11-06", periods=3, freq="7D"):
            history = http.get("/data/history", params={
                "building_id": name, "start_date": str((day - pd.Timedelta(days=14)).date()),
                "end_date": str((day - pd.Timedelta(days=1)).date())}).json()["data"]  # fmt: skip
            payload = {"building_id": name, "forecast_date": str(day.date()), "history": history}
            response = http.post("/predict", json=payload)
            assert response.status_code == 200, response.text
            rows = pd.DataFrame(response.json()["predictions"])
            hours = pd.to_datetime(rows.timestamp)
            actual = serie.reindex(hours).to_numpy()
            errors["model"].append(np.abs(actual - rows.prediction.to_numpy()))
            errors["seasonal_24"].append(
                np.abs(actual - serie.reindex(hours - pd.Timedelta(days=1)).to_numpy())
            )
    model, seasonal = (np.nanmean(np.concatenate(errors[key])) for key in ("model", "seasonal_24"))
    assert model < seasonal
    assert "AFFICHE" in show_forecast(config.ROOT, dict(os.environ), url)
