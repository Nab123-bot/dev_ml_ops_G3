import mlflow

from monprojet import config
from monprojet.mlops import tracking


def test_configuration(monkeypatch):
    for name in ("MLFLOW_TRACKING_URI", "MLFLOW_MODEL_NAME"):
        monkeypatch.delenv(name, raising=False)
    assert tracking.setting("MLFLOW_TRACKING_URI", "tracking_uri") == "http://127.0.0.1:5000"
    assert tracking.model_name() == "EnergyFlow-Forecaster"
    monkeypatch.setenv("MLFLOW_MODEL_NAME", "Autre")
    assert tracking.model_name() == "Autre"


def test_experiment_params_metrics_artifacts(logged_run):
    api = tracking.client()
    run = api.get_run(logged_run)
    assert api.get_experiment(run.info.experiment_id).name == "tests"
    assert {"seed", "data_sha256", "n_observations", "horizon_hours", "train_start",
            "test_end"} <= run.data.params.keys()
    assert {"val_mae", "val_rmse", "val_r2", "test_mae", "test_coverage",
            "val_pinball_q10", "test_pinball_q90", "train_seconds"} <= run.data.metrics.keys()
    names = {item.path for item in api.list_artifacts(logged_run, "bundle")}
    assert names == {f"bundle/{name}" for name in tracking.BUNDLE_FILES}
    children = api.search_runs([run.info.experiment_id], f"tags.mlflow.parentRunId = '{logged_run}'")
    assert len(children) == 12  # 9 regresseurs + 3 quantiles
    assert mlflow.models.get_model_info(run.data.tags["model_uri"]).signature is not None
    assert len(run.data.tags["code_sha256"]) == 64
    assert (config.MODELS_DIR / "mlflow_run.json").exists()
