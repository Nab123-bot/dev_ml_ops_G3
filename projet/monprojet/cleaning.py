"""Regles explicites de nettoyage, sans imputation statistique."""
import re
import pandas as pd

def normalize_building_id(value):
    return re.sub(r"[^A-Za-z0-9_-]", "", str(value).strip())

def clean_energy_data(frame: pd.DataFrame):
    df = frame.copy()
    stats = {"input_rows": len(df), "duplicates": int(df.duplicated(["timestamp", "building_id"]).sum())}
    df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce")
    stats["invalid_dates"] = int(df["timestamp"].isna().sum())
    df["building_id"] = df["building_id"].map(normalize_building_id)
    df["meter_reading"] = pd.to_numeric(df["meter_reading"], errors="coerce")
    stats["negative_readings"] = int(df["meter_reading"].lt(0).sum())
    valid = df["timestamp"].notna() & df["building_id"].ne("") & df["meter_reading"].ge(0)
    df = df.loc[valid].drop_duplicates(["timestamp", "building_id"], keep="first")
    df = df.sort_values(["building_id", "timestamp"], kind="stable").reset_index(drop=True)
    stats["output_rows"] = len(df)
    return df, stats

def temporal_anomalies(frame: pd.DataFrame) -> pd.Series:
    readings = frame["meter_reading"]
    q1, q3 = readings.quantile([0.25, 0.75])
    iqr = q3 - q1
    return readings.gt(q3 + 3 * iqr) if pd.notna(iqr) else pd.Series(False, index=frame.index)
