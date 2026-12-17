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
        return [column for column in config.FEATURES if column in df.columns]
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
