"""Lecture seule du Parquet BDG2 prepare par le pipeline (bâtiments et historique)."""

import threading

import pandas as pd

from monprojet import config

BUILDING_FIELDS = ["site_id", "primaryspaceusage", "sqm", "yearbuilt", "numberoffloors"]


class DataUnavailableError(RuntimeError):
    """Le Parquet prepare n'est pas disponible."""


class DataService:
    def __init__(self) -> None:
        self._frame: pd.DataFrame | None = None
        self._stamp: tuple[str, float] | None = None
        self._lock = threading.Lock()

    def frame(self) -> pd.DataFrame:
        """Recharge le fichier seulement s'il a change (nouvelle execution de dvc repro)."""
        try:
            stamp = (str(config.DATA_PATH), config.DATA_PATH.stat().st_mtime)
        except OSError as error:
            raise DataUnavailableError("Données préparées absentes : exécuter le pipeline DVC.") from error
        with self._lock:
            if self._frame is None or self._stamp != stamp:
                self._frame = pd.read_parquet(config.DATA_PATH)
                self._stamp = stamp
            return self._frame

    def building(self, building_id: str) -> dict | None:
        """Metadonnees d'un batiment, ou None s'il est inconnu ou si les donnees manquent."""
        try:
            data = self.frame()
        except DataUnavailableError:
            return None
        rows = data[data[config.BUILDING_COLUMN] == building_id]
        if rows.empty:
            return None
        return rows.reindex(columns=BUILDING_FIELDS).iloc[0].to_dict()

    def buildings(self) -> list[dict]:
        data = self.frame()
        grouped = data.groupby(config.BUILDING_COLUMN)
        rows = []
        for name, group in grouped:
            info = {
                key: _clean(value)
                for key, value in group.reindex(columns=BUILDING_FIELDS).iloc[0].to_dict().items()
            }
            rows.append(
                {
                    "building_id": str(name),
                    **info,
                    "observations": len(group),
                    "first": group[config.TIME_COLUMN].min().isoformat(),
                    "last": group[config.TIME_COLUMN].max().isoformat(),
                    "mean_consumption": round(float(group[config.TARGET].mean()), 3),
                }
            )
        return rows

    def history(self, building_id: str, start, end, limit: int, offset: int) -> tuple[int, list[dict]]:
        data = self.frame()
        rows = data[data[config.BUILDING_COLUMN] == building_id].sort_values(config.TIME_COLUMN)
        if start is not None:
            rows = rows[rows[config.TIME_COLUMN] >= pd.Timestamp(start)]
        if end is not None:
            rows = rows[rows[config.TIME_COLUMN] < pd.Timestamp(end) + pd.Timedelta(days=1)]
        page = rows.iloc[offset : offset + limit]
        columns = {config.TARGET: "consumption", "air_temperature": "temperature"}
        weather = [
            "dew_temperature",
            "sea_level_pressure",
            "wind_direction",
            "wind_speed",
            "precipDepth1HR",
            "cloudCoverage",
        ]
        page = page.rename(columns=columns).reindex(columns=["timestamp", *columns.values(), *weather])
        records = page.to_dict(orient="records")
        return len(rows), [{key: _clean(value) for key, value in row.items()} for row in records]


def _clean(value):
    if pd.isna(value):
        return None
    return value.isoformat() if isinstance(value, pd.Timestamp) else value


data_service = DataService()
