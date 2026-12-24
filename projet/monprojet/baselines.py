"""Références sur historique disponible au début de la journée."""
import pandas as pd


def references(X):
    return {"naive": X.last_known, "seasonal_24": X.lag_24, "seasonal_168": X.lag_168}


def paired_errors(X, y, prediction):
    data = pd.DataFrame(references(X)).assign(actual=y, model=prediction).dropna()
    if data.empty:
        return {"rows": 0, "gain": None}
    errors = data.drop(columns="actual").sub(data.actual, axis=0).abs().mean().to_dict()
    best = min(("seasonal_24", "seasonal_168"), key=errors.get)
    return {"rows": len(data), "mae": errors, "reference": best,
            "gain": 1 - errors["model"] / errors[best] if errors[best] else None}
