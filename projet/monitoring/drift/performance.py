"""Performance du modele probabiliste, uniquement la ou une valeur reelle existe."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, r2_score, root_mean_squared_error

from monprojet.baselines import paired_errors
from monprojet.evaluate import interval_metrics, pinball_loss
from monprojet.features import build_features

KEYS = ["building_id", "timestamp"]
COLUMNS = ["prediction", "q10", "q50", "q90"]


def load_predictions(directory: Path) -> pd.DataFrame:
    """Relit le journal de l'API. Une ligne tronquee (arret brutal) est ignoree."""
    rows = []
    for path in sorted(Path(directory).glob("*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                rows.append(json.loads(line))
            except ValueError:
                continue
    frame = pd.DataFrame(rows, columns=["logged_at", *KEYS, "model_version", *COLUMNS])
    frame["timestamp"] = pd.to_datetime(frame["timestamp"]).astype("datetime64[ns]")
    # Une meme heure prevue plusieurs fois par la meme version compte une seule fois : la derniere.
    return frame.sort_values("logged_at").drop_duplicates([*KEYS, "model_version"], keep="last")


def match(predictions: pd.DataFrame, observations: pd.DataFrame) -> pd.DataFrame:
    """Associe prevision et mesure : meme batiment ET meme horodatage, sans imputation."""
    actual = observations.dropna(subset=["meter_reading"]).copy()
    actual["timestamp"] = pd.to_datetime(actual["timestamp"]).astype("datetime64[ns]")
    if actual.duplicated(KEYS).any():
        raise ValueError("Plusieurs mesures pour un meme batiment et un meme horodatage.")
    return predictions.merge(actual[[*KEYS, "meter_reading"]], on=KEYS, how="inner", validate="many_to_one")


def compute_metrics(matched: pd.DataFrame, observations: pd.DataFrame) -> dict:
    y = matched["meter_reading"].to_numpy(float)
    point = matched["prediction"].to_numpy(float)
    low, mid, high = (matched[name].to_numpy(float) for name in ("q10", "q50", "q90"))
    intervals = interval_metrics(y, low, high)
    values: dict[str, float | None] = {
        "mae": float(mean_absolute_error(y, point)),
        "rmse": float(root_mean_squared_error(y, point)),
        "r2": float(r2_score(y, point)) if len(y) > 1 and np.ptp(y) > 0 else None,
        "pinball_q10": pinball_loss(y, low, 0.1),
        "pinball_q50": pinball_loss(y, mid, 0.5),
        "pinball_q90": pinball_loss(y, high, 0.9),
        "coverage": intervals["coverage"],
        "mean_interval_width": intervals["mean_interval_width"],
        "quantile_crossing_rate": float(np.mean((low > mid) | (mid > high))),
    }
    # Meme reference saisonniere que l'evaluation d'origine, calculee sur les heures appariees.
    history = observations[observations.building_id.isin(matched.building_id.unique())]
    lags = build_features(history, daily=True)[[*KEYS, "last_known", "lag_24", "lag_168"]]
    lags["timestamp"] = lags["timestamp"].astype("datetime64[ns]")
    joined = matched.merge(lags, on=KEYS, how="left", validate="many_to_one")
    values["gain_vs_seasonal"] = paired_errors(joined, joined.meter_reading, joined.prediction)["gain"]
    return values


def evaluate(
    predictions: pd.DataFrame, observations: pd.DataFrame, limits: dict, reference_mae: float | None
) -> dict:
    """Bilan d'une version. `degraded` vaut None tant que les preuves sont insuffisantes."""
    matched = match(predictions, observations)
    result: dict = {
        "logged_hours": len(predictions),
        "matched_hours": len(matched),
        "unmatched_hours": len(predictions) - len(matched),
        "metrics": {},
        "checks": {},
        "degraded": None,
        "coverage_in_range": None,
        "status": "non evaluable : aucune valeur reelle correspondante",
    }
    if matched.empty:
        return result
    values = compute_metrics(matched, observations)
    values["mae_ratio"] = (
        values["mae"] / reference_mae if values["mae"] is not None and reference_mae else None
    )
    result["metrics"] = values
    result["period"] = [str(matched.timestamp.min()), str(matched.timestamp.max())]
    result["buildings"] = int(matched.building_id.nunique())
    if len(matched) < limits["min_matched_hours"]:
        result["status"] = (
            f"provisoire : {len(matched)} h appariees, {limits['min_matched_hours']:.0f} requises"
        )
        return result
    gain, ratio, coverage = values["gain_vs_seasonal"], values["mae_ratio"], values["coverage"]
    checks = {
        "gain_vs_seasonal": None if gain is None else gain >= limits["min_gain_vs_seasonal"],
        "mae_ratio": None if ratio is None else ratio <= limits["mae_ratio_max"],
        "coverage": coverage is not None and limits["coverage_min"] <= coverage <= limits["coverage_max"],
        "no_crossing": values["quantile_crossing_rate"] == 0,
    }
    result["checks"] = checks
    result["coverage_in_range"] = checks["coverage"]
    result["degraded"] = checks["gain_vs_seasonal"] is False or checks["mae_ratio"] is False
    result["status"] = "deterioration confirmee" if result["degraded"] else "performance conforme"
    if not checks["coverage"]:
        result["status"] += ", couverture hors criteres"
    return result


def concept_drift(performance: dict, data_detected: bool | None) -> dict:
    """La relation entree -> consommation a-t-elle change ? Exige des valeurs reelles."""
    if performance["degraded"] is None:
        return {"status": "non evaluable", "detected": None, "reason": performance["status"]}
    if not performance["degraded"]:
        return {
            "status": "non detectee",
            "detected": False,
            "reason": "performance conforme sur valeurs reelles",
        }
    if data_detected:
        return {
            "status": "indeterminee",
            "detected": None,
            "reason": "erreur en hausse, mais les donnees d'entree derivent aussi : cause a analyser",
        }
    return {
        "status": "probable",
        "detected": True,
        "reason": "erreur en hausse alors que les donnees d'entree sont stables",
    }
