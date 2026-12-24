"""Prévision directe des 24 heures du jour suivant."""
import hashlib
import json
import platform
from time import perf_counter

import joblib
import numpy as np
import pandas as pd
import psutil
from sklearn.metrics import mean_absolute_error, r2_score, root_mean_squared_error
from sklearn.pipeline import Pipeline

from monprojet import config
from monprojet.baselines import references, paired_errors
from monprojet.data import load_data, temporal_three_way_split
from monprojet.evaluate import interval_metrics, pinball_loss
from monprojet.features import build_features
from monprojet.models import candidates, quantile_candidates
from monprojet.optimization import PARAM_GRIDS, randomized_search, folds
from monprojet.preprocessing import build_preprocessing

HIGHER_IS_BETTER = {"mae": False, "rmse": False, "r2": True, "wape": False}


def scores(y, pred):
    total = np.abs(y).sum()
    return dict(mae=mean_absolute_error(y, pred), rmse=root_mean_squared_error(y, pred),
                r2=r2_score(y, pred), wape=float(np.abs(y-pred).sum()/total) if total else None)


def evaluate(model, X_test, y_test):
    return scores(y_test, model.predict(X_test))


def intervals(models, X, y):
    raw = np.column_stack([m.predict(X) for m in models.values()])
    ordered = np.sort(raw, axis=1)
    stats = interval_metrics(y, ordered[:, 0], ordered[:, 2])
    stats["raw_crossing_rate"] = float((np.diff(raw, axis=1) < 0).any(axis=1).mean())
    stats["pinball"] = {str(q): pinball_loss(y, p, q) for q, p in zip(models, ordered.T)}
    return ordered, stats


def main():
    start = perf_counter()
    out = config.MODELS_DIR
    out.mkdir(exist_ok=True, parents=True)
    raw = load_data()
    # Freeze cutoffs before constructing any history.
    partitions = temporal_three_way_split(raw)
    frame = build_features(raw, daily=True)
    X, V, T, y, v, t = temporal_three_way_split(frame)
    for before, after in zip(partitions[:3], (X, V, T)):
        assert len(before) == len(after)
    days = frame.loc[X.index, "timestamp"].dt.normalize()
    results, tuned, training, latency = {}, {}, {}, {}

    def pipeline(estimator):
        return Pipeline([("preparation", build_preprocessing(X)), ("modele", estimator)])

    best = None
    for name, estimator in candidates().items():
        print(name, flush=True)
        model = pipeline(estimator)
        tick = perf_counter()
        if name in PARAM_GRIDS:
            sample = X.sample(min(len(X), 10000), random_state=config.SEED)
            cv = list(folds(days.loc[sample.index]))
            search = randomized_search(model, PARAM_GRIDS[name], sample, y.loc[sample.index], cv)
            tuned[name] = dict(params=search.best_params_, cv_mae=-search.best_score_,
                               std=search.cv_results_["std_test_score"][search.best_index_])
            model.set_params(**search.best_params_)
        model.fit(X, y)
        training[name] = perf_counter() - tick
        tick = perf_counter()
        pred = model.predict(V)
        latency[name] = perf_counter() - tick
        results[name] = scores(v, pred)
        if best is None or results[name]["mae"] < results[best]["mae"]:
            best, winner = name, model
    for name, pred in references(V).items():
        valid = pred.notna()
        if valid.any():
            results[name] = dict(scores(v[valid], pred[valid]), rows=int(valid.sum()))
    table = pd.DataFrame(results).T
    table["train_seconds"] = pd.Series(training)
    table["inference_seconds"] = pd.Series(latency)
    table.to_csv(out / "comparison.csv")
    print(table, flush=True)

    quantiles = {}
    for q, estimator in quantile_candidates().items():
        tick = perf_counter()
        quantiles[q] = pipeline(estimator).fit(X, y)
        training[str(q)] = perf_counter() - tick
    _, validation = intervals(quantiles, V, v.to_numpy())
    tick = perf_counter()
    point = winner.predict(T)
    latency["test"] = perf_counter() - tick
    ordered, interval = intervals(quantiles, T, t.to_numpy())
    paired = paired_errors(T, t, point)
    if paired["rows"]:
        errors = paired["mae"]
        paired["gain_by_reference"] = {
            name: 1 - errors["model"] / error if error else None
            for name, error in errors.items() if name != "model"
        }
    predictions = frame.loc[T.index, ["timestamp", "building_id"]].copy()
    predictions["actual"] = t
    predictions["prediction"] = point
    predictions[["q10", "q50", "q90"]] = ordered
    predictions.to_parquet(out / "predictions_test.parquet", index=False)
    joblib.dump(winner, out / "model.joblib")
    joblib.dump(quantiles, out / "quantiles.joblib")

    def save(name, obj):
        (out / (name + ".json")).write_text(json.dumps(obj, indent=2, allow_nan=False,
                                                    default=str), encoding="utf8")

    params = winner[-1].get_params()
    save("best_params", {k: val for k, val in params.items()
                         if not isinstance(val, float) or np.isfinite(val)})
    save("feature_schema", dict(features=list(X), dtypes=X.dtypes.astype(str).to_dict(),
                                unit="kWh", target=config.TARGET, horizon_hours=24, frequency="hourly",
                                output=["prediction", "q10", "q50", "q90"]))
    metrics = dict(main_metric="mae", best=best, results=results, validation=results,
                   test=scores(t, point), paired=paired, quantile_validation=validation,
                   quantile_test=interval, training_seconds=training, inference_seconds=latency)
    save("metrics", metrics)
    memory = psutil.Process().memory_info()
    peak_bytes = getattr(memory, "peak_wset", None)
    if platform.system() == "Linux":
        import resource
        peak_bytes = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024
    save("model_metadata", dict(seed=config.SEED, python=platform.python_version(),
         data=config.DATA_PATH.name, sha256=hashlib.sha256(config.DATA_PATH.read_bytes()).hexdigest(),
         split=[dict(rows=len(part), start=frame.loc[part.index, "timestamp"].min(),
                     end=frame.loc[part.index, "timestamp"].max()) for part in (X, V, T)],
         tuning=tuned, best=best, seconds=perf_counter()-start,
         peak_working_set_mb=peak_bytes / 1e6 if peak_bytes else None))
    print(best, metrics["test"], paired, interval)


if __name__ == "__main__":
    main()
