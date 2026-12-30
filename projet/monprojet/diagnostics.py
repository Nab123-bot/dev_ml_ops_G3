"""Diagnostics après sélection du modèle."""
import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.inspection import permutation_importance
from monprojet import config
from monprojet.data import load_data, temporal_three_way_split
from monprojet.features import build_features
from monprojet.predict import forecast_day


def report(predictions):
    root = config.ROOT / "artifacts"
    figures, reports = root / "figures", root / "reports"
    for folder in figures, reports:
        folder.mkdir(exist_ok=True, parents=True)
    raw = load_data()
    _, V, T, y, v, t = temporal_three_way_split(build_features(raw, daily=True))
    np.testing.assert_allclose(t, predictions.actual)
    model = joblib.load(config.MODELS_DIR / "model.joblib")
    sample = V.sample(min(500, len(V)), random_state=config.SEED)
    importance = permutation_importance(model, sample, v.loc[sample.index],
        scoring="neg_mean_absolute_error", n_repeats=3, random_state=config.SEED)
    impact = pd.Series(importance.importances_mean, index=V.columns).sort_values()
    impact.to_csv(reports / "permutation.csv")
    if hasattr(model[-1], "feature_importances_"):
        native = pd.Series(model[-1].feature_importances_, index=model[0].get_feature_names_out())
        native.sort_values(ascending=False).to_csv(reports / "importance.csv")
    impact.tail(10).plot.barh(figsize=(8,5), title="Hausse de MAE après permutation · validation")
    plt.tight_layout()
    plt.savefig(figures / "importance.png")
    plt.close()

    df = predictions.copy()
    df["residual"] = df.actual - df.prediction
    df["error"] = df.residual.abs()
    df["hour"] = df.timestamp.dt.hour
    df["date"] = df.timestamp.dt.normalize()
    df["peak"] = df.actual >= y.quantile(.95)
    df["temperature"] = pd.cut(T.air_temperature.to_numpy(), [-np.inf,0,10,20,30,np.inf])
    fig, axes = plt.subplots(2,3,figsize=(16,9))
    df.residual.hist(ax=axes[0,0], bins=60)
    axes[0,0].set_title("Résidus · réel moins prévision")
    for col, ax in zip(["hour","building_id","peak","temperature","date"], axes.flat[1:]):
        stats = df.groupby(col).error.agg(["mean","size"])
        stats.to_csv(reports / (col + ".csv"))
        stats["mean"].plot(ax=ax, kind="line" if col == "date" else "bar", rot=40)
        ax.set_title("MAE · " + col)
    fig.tight_layout()
    fig.savefig(figures / "errors.png")
    plt.close(fig)
    df.nlargest(20,"error").to_csv(reports/"largest_errors.csv",index=False)

    counts = df.groupby(["building_id","date"]).size()
    # Complete the forecast grid without ever imputing missing test labels.
    dates = pd.date_range(df.date.min(), df.date.max(), freq="D")
    grid = pd.MultiIndex.from_product([df.building_id.unique(), dates],
                                      names=["building_id", "date"])
    counts = counts.reindex(grid, fill_value=0)
    keys = ["building_id", "timestamp"]
    batches = [predictions.drop(columns="actual")]
    for name, origin in counts[counts < 24].index:
        prior = raw[(raw.building_id == name) & (raw.timestamp < origin)]
        batches.append(forecast_day(prior, origin))
    complete = pd.concat(batches).drop_duplicates(keys).sort_values(keys)
    sizes = complete.groupby(["building_id", complete.timestamp.dt.normalize()]).size()
    if len(sizes) != len(grid) or not sizes.eq(24).all():
        raise ValueError("Grille horaire incompl?te")
    complete.to_parquet(config.MODELS_DIR / "forecast_daily.parquet", index=False)
    print(f"{len(sizes)} journees batiment, {len(complete)} previsions")
    building, day = counts[counts == 24].index[0]
    history = raw[(raw.building_id == building) & (raw.timestamp < day)]
    forecast = forecast_day(history, day)
    actual = df[(df.building_id == building) & (df.date == day)]
    cols = ["prediction","q10","q50","q90"]
    np.testing.assert_allclose(forecast[cols], actual[cols], atol=1e-6)
    forecast.to_csv(reports / "forecast_24h.csv", index=False)
    fig, ax = plt.subplots(figsize=(10,4))
    ax.fill_between(range(24), forecast.q10, forecast.q90, alpha=.25, label="Q10–Q90")
    ax.plot(forecast.q50, label="Médiane")
    ax.plot(forecast.prediction, label="Prévision")
    ax.plot(actual.actual.to_numpy(), label="Observé", linestyle="--")
    ax.set(xlabel="Heure locale", ylabel="Consommation horaire", title=f"{building} · {day.date()}")
    ax.legend()
    fig.tight_layout()
    fig.savefig(figures / "quantiles.png")
    plt.close(fig)
