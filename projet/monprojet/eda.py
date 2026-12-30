"""Analyse descriptive sur la période d'entraînement uniquement."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns
from monprojet import config
from monprojet.data import load_data, temporal_three_way_split


def analyze():
    root = config.ROOT / "artifacts"
    figures, reports = root / "figures", root / "reports"
    for path in (figures, reports):
        path.mkdir(exist_ok=True, parents=True)
    raw = load_data()
    train = raw.loc[temporal_three_way_split(raw)[0].index].copy()
    d = train.timestamp.dt
    train = train.assign(heure=d.hour, jour=d.dayofweek, mois=d.month, date=d.normalize())
    y = train.meter_reading
    print(y.describe(percentiles=[.25,.5,.75,.95,.99]))
    print(train.groupby("building_id").meter_reading.agg(["size","mean","max"]))
    print(train.groupby("primaryspaceusage").meter_reading.mean())
    print(train.isna().mean().loc[lambda s: s > 0])
    print(train.nlargest(5,"meter_reading")[["timestamp","building_id","meter_reading"]])
    print("Heures absentes par bâtiment sur la période")
    print(len(pd.date_range(train.timestamp.min(), train.timestamp.max(), freq="h"))
          - train.groupby("building_id").size())
    train.groupby("building_id").meter_reading.describe().to_csv(reports/"buildings.csv")

    def save(name, title):
        plt.title(title)
        plt.tight_layout()
        plt.savefig(figures / (name + ".png"), dpi=120)
        plt.close()

    sns.set_theme(style="whitegrid", palette="deep")
    daily = train.groupby("date").meter_reading.mean()
    daily.plot(figsize=(10,4), alpha=.5, label="Jour")
    daily.rolling(28).mean().plot(label="28 jours", legend=True)
    save("trend", "Consommation horaire moyenne par jour")
    y.hist(bins=60)
    save("distribution", "Distribution des mesures horaires")
    for col in ["heure","jour","mois","building_id","primaryspaceusage"]:
        train.groupby(col).meter_reading.mean().plot.bar(figsize=(9,5), rot=35)
        save(col, "Consommation moyenne par " + col)
    weather = ["air_temperature","dew_temperature","wind_speed","sea_level_pressure",
               "cloudCoverage","precipDepth1HR"]
    corr = train[["meter_reading","sqm",*weather]].corr()
    print(corr.meter_reading)
    sns.heatmap(corr, cmap="vlag", center=0, annot=True, fmt=".2f")
    save("correlations", "Corrélations de Pearson")
    train.plot.hexbin(x="air_temperature", y="meter_reading", gridsize=45, bins="log")
    save("temperature", "Température extérieure et consommation")
    sns.heatmap(train.pivot_table(index="jour",columns="heure",values="meter_reading"),
                cmap="viridis")
    save("seasonality", "Profil hebdomadaire · lundi = 0")
    print(train.groupby(["heure","jour","mois"]).meter_reading.mean().describe())
    for col in ["heure","jour","mois"]:
        print(train.groupby(col).meter_reading.mean().round(2).to_dict())
