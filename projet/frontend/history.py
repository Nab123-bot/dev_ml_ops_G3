"""Conversion d'un CSV importe vers le schema de l'API, avec des messages lisibles."""

import pandas as pd

MAX_FILE_BYTES = 5_000_000
ALIASES = {"meter_reading": "consumption", "air_temperature": "temperature"}
POINT_FIELDS = ["timestamp", "consumption", "temperature", "dew_temperature", "sea_level_pressure",
                "wind_direction", "wind_speed", "precipDepth1HR", "cloudCoverage"]  # fmt: skip
BUILDING_FIELDS = ["site_id", "primaryspaceusage", "sqm", "yearbuilt", "numberoffloors"]


class InvalidHistoryError(ValueError):
    """Le fichier importe ne peut pas servir d'historique."""


def _records(frame: pd.DataFrame) -> list[dict]:
    # JSON n'a pas de NaN : une mesure manquante devient null.
    return frame.astype(object).where(frame.notna(), None).to_dict(orient="records")


def read_history(handle, building_id: str) -> tuple[list[dict], dict | None]:
    """Retourne (points horaires, caracteristiques du batiment ou None)."""
    size = getattr(handle, "size", None)
    if size is not None and size > MAX_FILE_BYTES:
        raise InvalidHistoryError(f"Fichier trop volumineux (limite : {MAX_FILE_BYTES // 1_000_000} Mo).")
    try:
        frame = pd.read_csv(handle)
    except (pd.errors.ParserError, pd.errors.EmptyDataError, UnicodeDecodeError) as error:
        raise InvalidHistoryError("Le fichier n'est pas un CSV lisible.") from error
    frame = frame.rename(columns={old: new for old, new in ALIASES.items() if new not in frame})
    missing = {"timestamp", "consumption"} - set(frame.columns)
    if missing:
        raise InvalidHistoryError(f"Colonnes absentes : {', '.join(sorted(missing))}.")
    if "building_id" in frame:
        frame = frame[frame["building_id"].astype(str) == building_id]
    if frame.empty:
        raise InvalidHistoryError(f"Aucune ligne pour le bâtiment {building_id}.")
    try:
        times = pd.to_datetime(frame["timestamp"])
        numeric = [name for name in POINT_FIELDS[1:] if name in frame]
        frame = frame.assign(**{name: pd.to_numeric(frame[name]) for name in numeric})
    except (ValueError, TypeError) as error:
        raise InvalidHistoryError(f"Valeur invalide : {error}") from error
    if times.isna().any():
        raise InvalidHistoryError("Certaines lignes n'ont pas d'horodatage.")
    frame = frame.assign(timestamp=times.dt.strftime("%Y-%m-%dT%H:%M:%S"))
    points = _records(frame[[name for name in POINT_FIELDS if name in frame]])
    details = _records(frame[[name for name in BUILDING_FIELDS if name in frame]].head(1))
    building = {key: value for key, value in (details[0] if details else {}).items() if value is not None}
    return points, building or None
