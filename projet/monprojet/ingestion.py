"""Ingestion CSV/Parquet et mise au format long de BDG2."""
from pathlib import Path
import logging
import pandas as pd
LOGGER = logging.getLogger(__name__)

def read_table(path, required_columns=(), **kwargs) -> pd.DataFrame:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Fichier introuvable: {path}")
    if path.suffix.lower() == ".csv":
        frame = pd.read_csv(path, **kwargs)
    elif path.suffix.lower() == ".parquet":
        frame = pd.read_parquet(path, **kwargs)
    else:
        raise ValueError(f"Format non pris en charge: {path.suffix}")
    missing = set(required_columns) - set(frame.columns)
    if missing:
        raise ValueError(f"Colonnes obligatoires absentes: {sorted(missing)}")
    LOGGER.info("Lecture de %s: %d lignes", path, len(frame))
    return frame

def iter_bdg2_electricity(path, buildings, chunk_size=2000):
    for chunk in pd.read_csv(path, usecols=["timestamp", *buildings], chunksize=chunk_size):
        chunk["timestamp"] = pd.to_datetime(chunk["timestamp"], errors="coerce")
        yield chunk.melt(id_vars="timestamp", var_name="building_id", value_name="meter_reading")

def select_buildings(path, requested=(), limit=10):
    available = [column for column in pd.read_csv(path, nrows=0).columns if column != "timestamp"]
    if requested:
        missing = set(requested) - set(available)
        if missing:
            raise ValueError(f"Batiments absents du fichier: {sorted(missing)}")
        return list(requested)
    return available[:limit]
