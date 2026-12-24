"""Commandes des stages DVC (aucune logique ML redefinie ici)."""
from __future__ import annotations

import argparse
import hashlib
import json

import joblib
import mlflow
import pandas as pd

from monprojet import config
from monprojet.data import load_data, temporal_three_way_split
from monprojet.features import build_features
from monprojet.mlops import registry, tracking, validation

REPORTS = "reports"
FEATURES_PATH = "features.parquet"


def write_report(name: str, content: dict):
    path = config.ROOT / REPORTS / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(content, indent=2, ensure_ascii=False, allow_nan=False),
                    encoding="utf-8", newline="\n")
    return path


def validate_raw() -> None:
    """Controle presence, colonnes et anomalies des sources avant preparation."""
    required = {"electricity_cleaned.csv": ["timestamp"], "metadata.csv": [],
                "weather.csv": ["timestamp", "site_id"]}
    report = {}
    for filename, columns in required.items():
        path = config.RAW_DATA_DIR / filename
        if not path.exists():
            raise FileNotFoundError(f"Source manquante : {path}")
        frame = pd.read_csv(path)
        missing = set(columns) - set(frame)
        if filename == "metadata.csv" and not {"building_id", "building_id_kaggle"} & set(frame):
            missing.add("building_id")
        if missing or frame.empty:
            raise ValueError(f"{filename} invalide ; colonnes absentes : {sorted(missing)}")
        report[filename] = {"rows": len(frame), "columns": len(frame.columns),
                            "duplicate_rows": int(frame.duplicated().sum()),
                            "missing_cells": int(frame.isna().sum().sum())}
        with path.open("rb") as handle:
            report[filename]["sha256"] = hashlib.file_digest(handle, "sha256").hexdigest()
        if "timestamp" in frame:
            report[filename]["invalid_timestamps"] = int(
                pd.to_datetime(frame.timestamp, errors="coerce").isna().sum())
    official = all(report[name]["sha256"] == value for name, value in config.BDG2_SHA256.items())
    report["data_origin"] = tracking.REAL_DATA if official else tracking.OTHER_DATA
    write_report("raw_validation.json", report)


def make_features() -> None:
    build_features(load_data(), daily=True).to_parquet(
        config.PROCESSED_DATA_DIR / FEATURES_PATH, index=False)


def training_sample() -> pd.DataFrame:
    return temporal_three_way_split(build_features(load_data(), daily=True))[0].head(100)


def check_features() -> None:
    """train.py recalcule les variables : garantit qu'elles sont celles de features.parquet."""
    saved = pd.read_parquet(config.PROCESSED_DATA_DIR / FEATURES_PATH)
    current = build_features(load_data(), daily=True).reset_index(drop=True)
    pd.testing.assert_frame_equal(saved, current)


def train() -> None:
    from monprojet.train import main
    tracking.experiment_id()  # echoue tot si le serveur MLflow est arrete
    check_features()
    main()
    tracking.log_training(training_sample())


def evaluation_summary() -> dict:
    from monprojet.baselines import paired_errors
    from monprojet.train import scores

    out = config.MODELS_DIR
    metrics = tracking.read_json(out / "metrics.json")
    meta = tracking.read_json(out / "model_metadata.json")
    model = joblib.load(out / "model.joblib")
    X, V, _, y, v, _ = temporal_three_way_split(build_features(load_data(), daily=True))
    predictions = pd.read_parquet(out / "predictions_test.parquet")

    def block(point, paired, intervals):
        return {**{k: None if val is None else float(val) for k, val in point.items()},
                "gain_vs_seasonal": None if paired["gain"] is None else float(paired["gain"]),
                "reference": paired.get("reference"), "coverage": intervals["coverage"],
                "mean_interval_width": intervals["mean_interval_width"],
                "quantile_crossings": intervals["quantile_crossings"],
                "raw_crossing_rate": intervals["raw_crossing_rate"], "pinball": intervals["pinball"]}

    summary = {"best": metrics["best"], "data_sha256": meta["sha256"],
               "train": {k: None if val is None else float(val)
                         for k, val in scores(y, model.predict(X)).items()},
               "validation": block(metrics["results"][metrics["best"]],
                                   paired_errors(V, v, model.predict(V)), metrics["quantile_validation"]),
               "test": block(metrics["test"], metrics["paired"], metrics["quantile_test"])}
    if not predictions.q10.le(predictions.q90).all():
        raise ValueError("Croisement de quantiles dans les predictions sauvegardees.")
    return summary


def evaluate() -> None:
    from monprojet.evaluate import main
    main()  # diagnostics existants (figures, forecast_daily.parquet)
    summary = evaluation_summary()
    path = write_report("evaluation.json", summary)
    run_id = tracking.read_json(config.MODELS_DIR / "mlflow_run.json")["run_id"]
    tracking.client()
    with mlflow.start_run(run_id=run_id):
        mlflow.log_artifact(str(path), "evaluation")
        for key, value in summary["train"].items():
            if value is not None:
                mlflow.log_metric(f"train_{key}", value)
        for part in ("validation", "test"):
            if summary[part]["gain_vs_seasonal"] is not None:
                prefix = "val" if part == "validation" else "test"
                mlflow.log_metric(f"{prefix}_gain_vs_seasonal", summary[part]["gain_vs_seasonal"])
        artifacts = config.ROOT / "artifacts"
        for figure in ("errors.png", "quantiles.png", "importance.png"):
            if (artifacts / "figures" / figure).exists():
                mlflow.log_artifact(str(artifacts / "figures" / figure), "figures")


def register() -> None:
    run_id = tracking.read_json(config.MODELS_DIR / "mlflow_run.json")["run_id"]
    version = registry.register(run_id)
    checks = validation.check_candidate(version)
    write_report("decision.json", {
        "model": tracking.model_name(), "version": int(version.version), "run_id": run_id,
        "alias": registry.CANDIDATE, "checks": checks, "eligible": all(checks.values()),
        "note": "La promotion (avec tests) reste manuelle : python -m monprojet.mlops.promotion"})


STAGES = {"validate": validate_raw, "features": make_features, "train": train,
          "evaluate": evaluate, "register": register}


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=STAGES)
    STAGES[parser.parse_args(argv).stage]()


if __name__ == "__main__":
    main()
