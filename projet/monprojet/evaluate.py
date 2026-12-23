"""Outils d'évaluation hors de l'entraînement."""
from __future__ import annotations

import json


import numpy as np
import pandas as pd

from monprojet import config


def pinball_loss(actual: np.ndarray, predicted: np.ndarray, quantile: float) -> float:
    residual = actual - predicted
    return float(np.maximum(quantile * residual, (quantile - 1) * residual).mean())


def interval_metrics(actual: np.ndarray, q10: np.ndarray, q90: np.ndarray) -> dict:
    coverage = np.mean((actual >= q10) & (actual <= q90))
    width = float(np.mean(q90 - q10))
    crossings = int(np.sum(q10 > q90))
    return {
        "coverage": float(coverage),
        "mean_interval_width": width,
        "quantile_crossings": crossings,
    }


def main() -> None:
    models_dir = config.MODELS_DIR
    metrics_path = models_dir / "metrics.json"
    if not metrics_path.exists():
        raise FileNotFoundError("Lancer python -m monprojet.train avant l'évaluation.")
    metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
    print(json.dumps(metrics, ensure_ascii=False, indent=2))
    predictions_path = models_dir / "predictions_test.parquet"
    if predictions_path.exists():
        frame = pd.read_parquet(predictions_path)
        from monprojet.diagnostics import report
        report(frame)
        residual = frame["actual"] - frame["prediction"]
        print(f"MAE test: {float(np.abs(residual).mean()):.3f}")
        print(f"Nombre de predictions test: {len(frame)}")


if __name__ == "__main__":
    main()
