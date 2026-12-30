"""Derive de distribution : donnees d'entree (Data Drift) et predictions (Prediction Drift).

Une derive de distribution n'est PAS une baisse de performance : celle-ci n'est etablie que par
`performance.py`, a partir de valeurs reelles.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.stats import ks_2samp

NUMERIC = [
    "meter_reading", "air_temperature", "dew_temperature", "sea_level_pressure", "wind_direction",
    "wind_speed", "precipDepth1HR", "cloudCoverage", "lag_24", "lag_168", "last_known",
    "rolling_mean_24", "rolling_std_24", "rolling_mean_168",
]  # fmt: skip
# Calculees une fois par jour a minuit : les 24 heures d'un jour ne sont pas 24 mesures independantes.
DAILY = {"last_known", "rolling_mean_24", "rolling_std_24", "rolling_mean_168"}
CATEGORICAL = ["building_id", "site_id", "primaryspaceusage"]
BINS = 10
MIN_ROWS = 24


def _psi(expected: np.ndarray, actual: np.ndarray) -> float:
    """Population Stability Index ; plancher de 1e-4 pour les classes vides."""
    p = np.clip(expected / expected.sum(), 1e-4, None)
    q = np.clip(actual / actual.sum(), 1e-4, None)
    return float(np.sum((q - p) * np.log(q / p)))


def numeric_psi(reference: np.ndarray, current: np.ndarray, bins: int = BINS) -> float:
    """PSI sur les deciles de la reference, corrige du hasard d'echantillonnage.

    Sans derive, le PSI vaut en moyenne (classes - 1) x (1/n + 1/m) : plus de 0,5 avec 30 valeurs.
    Une variable tres concentree a moins de classes.
    """
    inner = np.unique(np.quantile(reference, np.linspace(0, 1, bins + 1)[1:-1]))
    edges = np.concatenate([[-np.inf], inner, [np.inf]])
    raw = _psi(np.histogram(reference, edges)[0], np.histogram(current, edges)[0])
    noise = (len(edges) - 2) * (1 / len(reference) + 1 / len(current))
    return max(raw - noise, 0.0)


def categorical_psi(reference: pd.Series, current: pd.Series) -> float:
    left, right = reference.astype(str).value_counts(), current.astype(str).value_counts()
    names = left.index.union(right.index)
    return _psi(
        left.reindex(names, fill_value=0).to_numpy(float), right.reindex(names, fill_value=0).to_numpy(float)
    )


def compare_feature(name: str, reference: pd.Series, current: pd.Series, limits: dict) -> dict:
    """Compare une variable. `drifted` vaut None si elle n'est pas evaluable."""
    row: dict = {
        "feature": name,
        "missing_reference": float(reference.isna().mean()),
        "missing_current": float(current.isna().mean()),
        "psi": None,
        "ks": None,
        "reasons": [],
    }
    left, right = reference.dropna(), current.dropna()
    missing_jump = row["missing_current"] - row["missing_reference"] > limits["missing_rate_delta_max"]
    if missing_jump:
        row["reasons"].append("valeurs manquantes")
    if min(len(left), len(right)) < MIN_ROWS:
        row["drifted"] = True if missing_jump else None
        return row
    if name in CATEGORICAL:
        row["psi"] = categorical_psi(left, right)
        row["new_categories"] = sorted(set(right.astype(str)) - set(left.astype(str)))
        if row["new_categories"]:
            row["reasons"].append("categories inconnues")
        if row["psi"] > limits["psi_max"]:
            row["reasons"].append("distribution")
    else:
        a, b = left.to_numpy(float), right.to_numpy(float)
        row["psi"], row["ks"] = numeric_psi(a, b), float(ks_2samp(a, b).statistic)
        row["mean_reference"], row["mean_current"] = float(a.mean()), float(b.mean())
        # Les deux mesures doivent s'accorder, et l'ecart depasser le hasard (KS au risque de 5 %).
        chance = 1.36 * np.sqrt(1 / len(a) + 1 / len(b))
        if row["psi"] > limits["psi_max"] and row["ks"] > max(limits["ks_max"], chance):
            row["reasons"].append("distribution")
    row["drifted"] = bool(row["reasons"])
    return row


def _values(frame: pd.DataFrame, name: str) -> pd.Series:
    if name in DAILY and {"building_id", "timestamp"} <= set(frame):
        days = pd.to_datetime(frame["timestamp"]).dt.normalize()
        return frame.loc[~frame.assign(_day=days).duplicated(["building_id", "_day"]), name]
    return frame[name]


def data_drift(reference: pd.DataFrame, current: pd.DataFrame, limits: dict) -> dict:
    """Derive des variables d'entree et de la consommation observee."""
    names = [name for name in NUMERIC + CATEGORICAL if name in reference and name in current]
    rows = [compare_feature(name, _values(reference, name), _values(current, name), limits) for name in names]
    usable = [row for row in rows if row["drifted"] is not None]
    if not usable:
        return {"status": "non evaluable", "detected": None, "drifted_share": None, "features": rows}
    share = sum(row["drifted"] for row in usable) / len(usable)
    detected = share > limits["drifted_share_max"]
    return {
        "status": "derive importante" if detected else "derive limitee ou absente",
        "detected": detected,
        "drifted_share": share,
        "drifted_features": [row["feature"] for row in usable if row["drifted"]],
        "features": rows,
    }


def prediction_drift(reference: pd.Series, current: pd.Series, limits: dict) -> dict:
    """Derive des sorties du modele, sans jugement sur leur exactitude."""
    row = compare_feature("prediction", reference, current, limits)
    return {
        "status": {True: "derive", False: "stable", None: "non evaluable"}[row["drifted"]],
        "detected": row["drifted"],
        "psi": row["psi"],
        "ks": row["ks"],
        "mean_reference": row.get("mean_reference"),
        "mean_current": row.get("mean_current"),
    }
