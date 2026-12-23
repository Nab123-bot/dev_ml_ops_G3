"""Creation des variables calendaires et historiques sans fuite future."""
from __future__ import annotations

import numpy as np
import pandas as pd

from monprojet import config


def infer_frequency(df: pd.DataFrame) -> str:
    timestamps = pd.to_datetime(df[config.TIME_COLUMN], errors="coerce").drop_duplicates().sort_values()
    if len(timestamps) < 2:
        return "unknown"
    median_delta = timestamps.diff().dropna().median()
    if pd.isna(median_delta):
        return "unknown"
    if median_delta <= pd.Timedelta(minutes=90):
        return "hourly"
    if median_delta <= pd.Timedelta(hours=36):
        return "daily"
    return "other"


def build_features(df: pd.DataFrame, *, daily=False) -> pd.DataFrame:
    """Trie les donnees, cree les variables temporelles puis les lags par batiment."""
    result = df.copy()
    if config.TIME_COLUMN not in result:
        raise ValueError(f"La colonne temporelle '{config.TIME_COLUMN}' est absente.")
    result[config.TIME_COLUMN] = pd.to_datetime(result[config.TIME_COLUMN], errors="coerce")
    if result[config.TIME_COLUMN].isna().any():
        raise ValueError("Des horodatages invalides sont presents.")
    result = result.sort_values([config.BUILDING_COLUMN, config.TIME_COLUMN], kind="stable").reset_index(drop=True)

    timestamps = result[config.TIME_COLUMN]
    result["hour"] = timestamps.dt.hour
    result["day"] = timestamps.dt.day
    result["day_of_week"] = timestamps.dt.dayofweek
    result["month"] = timestamps.dt.month
    result["quarter"] = timestamps.dt.quarter
    result["season"] = timestamps.dt.month % 12 // 3 + 1
    result["is_weekend"] = (timestamps.dt.dayofweek >= 5).astype(int)

    result["hour_sin"] = np.sin(2 * np.pi * result["hour"] / 24)
    result["hour_cos"] = np.cos(2 * np.pi * result["hour"] / 24)
    result["day_of_week_sin"] = np.sin(2 * np.pi * result["day_of_week"] / 7)
    result["day_of_week_cos"] = np.cos(2 * np.pi * result["day_of_week"] / 7)
    result["month_sin"] = np.sin(2 * np.pi * result["month"] / 12)
    result["month_cos"] = np.cos(2 * np.pi * result["month"] / 12)

    # One hourly grid per electricity meter. Gaps must not shorten a lag.
    parts = []
    for _, group in result.groupby(config.BUILDING_COLUMN, sort=False):
        dates = pd.DatetimeIndex(group.timestamp)
        grid = group.set_index("timestamp").asfreq("h")
        origin = dates.normalize() if daily else dates
        values = grid[config.TARGET]
        for lag in (1, 24, 48, 168):
            reference = origin if lag == 1 else dates
            group[f"lag_{lag}"] = values.reindex(reference - pd.Timedelta(hours=lag)).values
        past = values.shift()
        group["last_known"] = past.ffill().reindex(origin).values
        for window in (24, 168):
            rolling = past.rolling(window, min_periods=1)
            for stat in (["mean", "min", "max", "std"] if window == 24 else ["mean"]):
                group[f"rolling_{stat}_{window}"] = getattr(rolling, stat)().reindex(origin).values
        for column in WEATHER:
            if column in grid:
                group[column] = grid[column].shift(24).reindex(dates).values
        parts.append(group)
    return pd.concat(parts)


WEATHER = ["air_temperature", "dew_temperature", "sea_level_pressure", "wind_speed",
           "wind_direction", "precipDepth1HR", "cloudCoverage"]


def main() -> None:
    from monprojet.data import load_data

    frame = build_features(load_data(), daily=True)
    print(f"Frequence: {infer_frequency(frame)}")
    print(f"Lignes: {len(frame)}; colonnes: {len(frame.columns)}")
    print(f"Buildings: {frame[config.BUILDING_COLUMN].nunique()}")


if __name__ == "__main__":
    main()
