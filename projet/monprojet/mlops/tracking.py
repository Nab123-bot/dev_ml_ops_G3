"""Suivi MLflow construit a partir des fichiers produits par monprojet.train."""
from __future__ import annotations

import hashlib
import json
import os
import platform
import subprocess
from importlib.metadata import version
from pathlib import Path

import joblib
import mlflow
import pandas as pd
from mlflow import MlflowClient
from mlflow.models import infer_signature

from monprojet import config

BUNDLE_FILES = ("model.joblib", "quantiles.joblib", "metrics.json", "best_params.json",
                "feature_schema.json", "model_metadata.json", "comparison.csv")
REAL_DATA, OTHER_DATA = "BDG2", "non-BDG2"
PACKAGES = ("mlflow", "numpy", "pandas", "scikit-learn", "xgboost", "lightgbm", "joblib", "pyarrow", "dvc")


def setting(name: str, key: str) -> str:
    return os.getenv(name) or config.PARAMS["mlflow"][key]


def model_name() -> str:
    return setting("MLFLOW_MODEL_NAME", "model_name")


def client() -> MlflowClient:
    uri = setting("MLFLOW_TRACKING_URI", "tracking_uri")
    mlflow.set_tracking_uri(uri)
    mlflow.set_registry_uri(uri)
    return MlflowClient()


def experiment_id() -> str:
    api = client()
    name = setting("MLFLOW_EXPERIMENT_NAME", "experiment_name")
    found = api.get_experiment_by_name(name)
    # MLFLOW_ARTIFACT_ROOT ne sert qu'aux stockages sans serveur (tests).
    return found.experiment_id if found else api.create_experiment(
        name, artifact_location=os.getenv("MLFLOW_ARTIFACT_ROOT"))


def code_hash() -> str:
    digest = hashlib.sha256()
    for path in sorted((config.ROOT / "monprojet").rglob("*.py")):
        digest.update(path.relative_to(config.ROOT).as_posix().encode())
        digest.update(path.read_bytes().replace(b"\r\n", b"\n"))
    return digest.hexdigest()


def git_info() -> dict:
    def run(*args):
        try:
            return subprocess.run(["git", *args], cwd=config.ROOT, capture_output=True,
                                  text=True, check=True).stdout.strip()
        except (OSError, subprocess.CalledProcessError):
            return None
    status = run("status", "--porcelain", "--untracked-files=no")
    return {"git_commit": run("rev-parse", "HEAD") or "inconnu",
            "git_dirty": "inconnu" if status is None else str(bool(status)).lower(),
            "code_sha256": code_hash()}


def read_json(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def data_origin() -> str:
    """BDG2 seulement si les sources du pipeline ont les empreintes officielles."""
    report = config.ROOT / "reports" / "raw_validation.json"
    if config.DATA_PATH != config.PROCESSED_DATA_DIR / "energy_hourly.parquet" or not report.exists():
        return OTHER_DATA
    return read_json(report).get("data_origin", OTHER_DATA)


def log_training(sample: pd.DataFrame, models_dir: Path | None = None) -> str:
    """Cree un run parent (modele retenu) et un run enfant par modele entraine."""
    from monprojet.models import candidates, quantile_candidates

    out = Path(models_dir or config.MODELS_DIR)
    metrics, meta = read_json(out / "metrics.json"), read_json(out / "model_metadata.json")
    schema = read_json(out / "feature_schema.json")
    model = joblib.load(out / "model.joblib")
    sample = sample[schema["features"]].head(100)
    best = metrics["best"]
    baseline_mae = metrics["results"]["baseline"]["mae"]
    experiment = experiment_id()
    partitions = dict(zip(("train", "validation", "test"), meta["split"]))
    context = {"seed": meta["seed"], "data_sha256": meta["sha256"], "n_features": len(schema["features"]),
               "horizon_hours": schema["horizon_hours"], "python_version": platform.python_version(),
               "n_observations": sum(part["rows"] for part in meta["split"])}
    for part, values in partitions.items():
        context.update({f"{part}_{key}": value for key, value in values.items()})

    with mlflow.start_run(experiment_id=experiment, run_name=f"training-{best}") as parent:
        mlflow.set_tags({**git_info(), "data_sha256": meta["sha256"], "data_origin": data_origin(), "model_name": best,
                         "algorithm": type(model[-1]).__name__})
        mlflow.log_params(context)
        mlflow.log_params({f"best__{k}": v for k, v in read_json(out / "best_params.json").items()})
        for name, value in metrics["results"][best].items():
            if value is not None:
                mlflow.log_metric(f"val_{name}", value)
        for name, value in metrics["test"].items():
            if value is not None:
                mlflow.log_metric(f"test_{name}", value)
        for reference in ("naive", "seasonal_24", "seasonal_168"):
            if reference in metrics["results"]:
                mlflow.log_metric(f"val_mae_{reference}", metrics["results"][reference]["mae"])
        for prefix, block in (("val", metrics["quantile_validation"]), ("test", metrics["quantile_test"])):
            for key in ("coverage", "mean_interval_width", "raw_crossing_rate"):
                mlflow.log_metric(f"{prefix}_{key}", block[key])
            for quantile, value in block["pinball"].items():
                mlflow.log_metric(f"{prefix}_pinball_q{round(float(quantile) * 100)}", value)
        mlflow.log_metric("train_seconds", metrics["training_seconds"][best])
        mlflow.log_metric("inference_seconds", metrics["inference_seconds"][best])

        estimators = {**candidates(), **{str(q): m for q, m in quantile_candidates().items()}}
        for name, seconds in metrics["training_seconds"].items():
            quantile = name not in metrics["results"]
            label = f"quantile-{name}" if quantile else name
            estimator = estimators[name]
            tuned = {k.removeprefix("modele__"): v
                     for k, v in meta["tuning"].get(name, {}).get("params", {}).items()}
            with mlflow.start_run(experiment_id=experiment, run_name=label, nested=True):
                mlflow.set_tags({"model_name": label, "algorithm": type(estimator).__name__})
                mlflow.log_params(context)
                mlflow.log_params({**estimator.get_params(), **tuned})
                mlflow.log_metric("train_seconds", seconds)
                if quantile:
                    for prefix, block in (("val", metrics["quantile_validation"]),
                                          ("test", metrics["quantile_test"])):
                        mlflow.log_metric(f"{prefix}_pinball", block["pinball"][name])
                else:
                    for key, value in metrics["results"][name].items():
                        if value is not None:
                            mlflow.log_metric(f"val_{key}", value)
                    mlflow.log_metric("inference_seconds", metrics["inference_seconds"][name])
                    if baseline_mae:
                        mlflow.log_metric("val_gain_vs_mean_baseline",
                                          1 - metrics["results"][name]["mae"] / baseline_mae)

        for filename in BUNDLE_FILES:
            mlflow.log_artifact(str(out / filename), "bundle")
        for path in (config.ROOT / "params.yaml", config.ROOT / "docs" / "model_card.md"):
            if path.exists():
                mlflow.log_artifact(str(path), "documentation")
        mlflow.log_dict({p: version(p) for p in PACKAGES}, "environment.json")
        signature = infer_signature(sample, model.predict(sample))
        mlflow.log_dict(signature.to_dict(), "signature.json")
        logged = mlflow.sklearn.log_model(
            model, name="model", signature=signature, input_example=sample.head(3),
            serialization_format="cloudpickle",
            pip_requirements=[f"{p}=={version(p)}" for p in PACKAGES if p != "dvc"])
        run_id = parent.info.run_id
        mlflow.set_tag("model_uri", logged.model_uri)
    (out / "mlflow_run.json").write_text(json.dumps({"run_id": run_id}), encoding="utf-8")
    return run_id
