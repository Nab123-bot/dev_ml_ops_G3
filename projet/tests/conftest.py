"""Fixtures partagees: les tests ne dependent ni du reseau ni des 195 Mo BDG2."""
import numpy as np
import pandas as pd
import pytest
from monprojet import config

@pytest.fixture(scope="session", autouse=True)
def isolated_energy_dataset(tmp_path_factory):
    path = tmp_path_factory.mktemp("energy") / "energy_hourly.parquet"
    hours = pd.date_range("2017-01-01", periods=240, freq="h")
    hour = np.arange(len(hours))
    frame = pd.DataFrame({
        "timestamp": hours,
        "building_id": np.where(hour % 2, "B1", "B2"),
        "site_id": "S1",
        "air_temperature": 15 + 8 * np.sin(hour * 2 * np.pi / 24),
        "sqm": np.where(hour % 2, 1000.0, 2000.0),
    })
    frame["meter_reading"] = 30 + frame["sqm"] * 0.04 + frame["air_temperature"] * 2
    frame.to_parquet(path, index=False)
    previous = config.MODELS_DIR
    config.MODELS_DIR = path.parent / "models"
    original = config.DATA_PATH
    config.DATA_PATH = path
    yield
    config.DATA_PATH = original
    config.MODELS_DIR = previous


@pytest.fixture
def mlflow_store(tmp_path, monkeypatch):
    """Registre MLflow temporaire : le registre reel n'est jamais touche."""
    import mlflow
    previous = mlflow.get_tracking_uri()
    monkeypatch.setenv("MLFLOW_TRACKING_URI", f"sqlite:///{(tmp_path / 'mlflow.db').as_posix()}")
    monkeypatch.setenv("MLFLOW_ARTIFACT_ROOT", (tmp_path / "artifacts").as_uri())
    monkeypatch.setenv("MLFLOW_EXPERIMENT_NAME", "tests")
    monkeypatch.setenv("MLFLOW_MODEL_NAME", "Test-Forecaster")
    yield tmp_path
    mlflow.set_tracking_uri(previous)
    mlflow.set_registry_uri(previous)


@pytest.fixture(scope="session")
def trained_dir(isolated_energy_dataset):
    from monprojet.train import main
    main()
    return config.MODELS_DIR


@pytest.fixture
def logged_run(mlflow_store, trained_dir):
    from monprojet.mlops import pipeline, tracking
    return tracking.log_training(pipeline.training_sample(), trained_dir)
