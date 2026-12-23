"""Chargement et decoupage chronologique des donnees energetiques."""
from math import ceil
from pathlib import Path
import pandas as pd
from sklearn.model_selection import train_test_split
from monprojet import config

def load_data(path=None) -> pd.DataFrame:
    data_path = Path(config.DATA_PATH if path is None else path)
    if not data_path.exists():
        raise FileNotFoundError(f"Fichier de donnees introuvable: {data_path}")
    if data_path.suffix.lower() == ".parquet":
        df = pd.read_parquet(data_path)
    elif data_path.suffix.lower() == ".csv":
        df = pd.read_csv(data_path)
    else:
        raise ValueError("Format non pris en charge; utilisez CSV ou Parquet.")
    if config.TARGET not in df.columns:
        raise ValueError(f"La colonne cible '{config.TARGET}' n'existe pas dans le fichier.")
    return df.dropna(subset=[config.TARGET]).copy()

def feature_columns(df: pd.DataFrame) -> list:
    if config.FEATURES is not None:
        extra = {
            "last_known", "precipDepth1HR", "cloudCoverage", "hour", "day", "day_of_week", "month", "quarter", "season", "is_weekend",
            "hour_sin", "hour_cos", "day_of_week_sin", "day_of_week_cos",
            "month_sin", "month_cos", "lag_1", "lag_24", "lag_48", "lag_168",
            "rolling_mean_24", "rolling_mean_168", "rolling_std_24",
            "rolling_min_24", "rolling_max_24",
        }
        allowed = set(config.FEATURES) | extra
        return [column for column in df.columns if column in allowed]
    return [c for c in df.columns if c not in {config.TARGET, config.TIME_COLUMN}]

def split(df: pd.DataFrame):
    columns = feature_columns(df)
    X, y = df[columns], df[config.TARGET]
    if config.SPLIT == "random":
        stratify = y if config.TASK == "classification" else None
        return train_test_split(X, y, test_size=config.TEST_SIZE, random_state=config.SEED, stratify=stratify)
    if config.SPLIT != "chronologique":
        raise ValueError("SPLIT doit valoir 'random' ou 'chronologique'.")
    if not config.TIME_COLUMN or config.TIME_COLUMN not in df.columns:
        raise ValueError("TIME_COLUMN doit exister pour le decoupage chronologique.")
    dates = pd.to_datetime(df[config.TIME_COLUMN], errors="coerce")
    if dates.isna().any():
        raise ValueError(f"La colonne '{config.TIME_COLUMN}' contient des dates invalides.")
    ordered = dates.sort_values(kind="stable").index
    n_test = ceil(len(df) * config.TEST_SIZE) if isinstance(config.TEST_SIZE, float) else config.TEST_SIZE
    if n_test <= 0 or n_test >= len(df):
        raise ValueError("TEST_SIZE doit laisser au moins une ligne dans chaque ensemble.")
    train_index, test_index = ordered[:-n_test], ordered[-n_test:]
    return X.loc[train_index], X.loc[test_index], y.loc[train_index], y.loc[test_index]


def temporal_three_way_split(df: pd.DataFrame):
    """Retourne train 70 %, validation 15 % et test 15 % sans chevauchement."""
    if config.TIME_COLUMN not in df:
        raise ValueError("TIME_COLUMN doit exister pour le decoupage chronologique.")
    dates = pd.to_datetime(df[config.TIME_COLUMN], errors="coerce")
    if dates.isna().any():
        raise ValueError(f"La colonne '{config.TIME_COLUMN}' contient des dates invalides.")
    ordered = df.assign(_timestamp=dates).sort_values(
        "_timestamp", kind="stable"
    ).drop(columns="_timestamp")
    days = dates.dt.normalize()
    unique = days.sort_values().unique()
    n = len(unique)
    if n < 4:
        raise ValueError("Au moins quatre jours sont requis.")
    a, b = unique[int(n * (1 - 2 * config.VALIDATION_SIZE))], unique[int(n * (1 - config.VALIDATION_SIZE))]
    day = days.loc[ordered.index]
    train = ordered[day < a]
    validation = ordered[(day >= a) & (day < b)]
    test = ordered[day >= b]

    columns = feature_columns(ordered)
    return (
        train[columns], validation[columns], test[columns],
        train[config.TARGET], validation[config.TARGET], test[config.TARGET],
    )
