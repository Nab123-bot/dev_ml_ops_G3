import logging
import threading
import time as clock
import warnings
from datetime import datetime, time

import pandas as pd
from fastapi import HTTPException

from api import metrics
from api.config import settings
from api.schemas import HourlyPrediction, PredictRequest, PredictResponse
from api.services import prediction_log
from api.services.data_service import BUILDING_FIELDS, data_service
from api.services.model_service import ModelUnavailableError, model_service

logger = logging.getLogger("energyflow.prediction")
TEXT_FIELDS = ("site_id", "primaryspaceusage")
WEATHER_FIELDS = (
    "dew_temperature",
    "sea_level_pressure",
    "wind_direction",
    "wind_speed",
    "precipDepth1HR",
    "cloudCoverage",
)
# warnings.catch_warnings n'est pas sûr entre threads : une inférence à la fois.
_inference_lock = threading.Lock()


def _reject(status: int, reason: str, detail: str) -> HTTPException:
    metrics.PREDICTION_ERRORS.labels(reason).inc()
    return HTTPException(status_code=status, detail=detail)


def _validate_no_future_leakage(request: PredictRequest) -> None:
    cutoff = datetime.combine(request.forecast_date, time.min)
    for point in request.history:
        ts = point.timestamp.replace(tzinfo=None)
        if ts >= cutoff:
            raise _reject(
                400,
                "future_data",
                f"Fuite temporelle détectée: observation {ts.isoformat()} "
                f">= date de prévision {request.forecast_date.isoformat()}.",
            )


def build_history(request: PredictRequest) -> tuple[pd.DataFrame, list[str]]:
    """Traduit la requête vers les colonnes du contrat `ApprovedModel.forecast_day`."""
    notes = []
    frame = pd.DataFrame([point.model_dump() for point in request.history])
    frame = frame.rename(columns={"consumption": "meter_reading", "temperature": "air_temperature"})
    frame["timestamp"] = pd.to_datetime(frame["timestamp"])
    numeric = ["meter_reading", "air_temperature", *WEATHER_FIELDS]
    frame[numeric] = frame[numeric].astype("float64")
    missing = [name for name in ("air_temperature", *WEATHER_FIELDS) if frame[name].isna().all()]
    if missing:
        notes.append(f"Météo absente, valeurs imputées par le modèle : {', '.join(missing)}.")

    known = data_service.building(request.building_id) or {}
    given = request.building.model_dump(exclude_none=True) if request.building else {}
    info = {**known, **given}
    if not info:
        notes.append("Caractéristiques du bâtiment inconnues : qualité de prévision dégradée.")
    frame["building_id"] = request.building_id
    for name in BUILDING_FIELDS:
        value = info.get(name)
        if name in TEXT_FIELDS:
            frame[name] = str(value) if value is not None and not pd.isna(value) else "unknown"
        else:
            frame[name] = pd.Series(value, index=frame.index, dtype="float64")
    return frame.sort_values("timestamp").reset_index(drop=True), notes


def _forecast(champion, history: pd.DataFrame, day: str) -> tuple[pd.DataFrame, list[str]]:
    with _inference_lock, warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        start = clock.perf_counter()
        result = champion.forecast_day(history, day)
        metrics.INFERENCE_SECONDS.observe(clock.perf_counter() - start)
    # Seuls les avertissements du contrat intéressent l'appelant, pas ceux des bibliothèques.
    return result, [str(item.message) for item in caught if item.filename.endswith("registry.py")]


def predict_single_day(request: PredictRequest) -> PredictResponse:
    if request.unit != settings.energy_unit:
        raise _reject(
            422, "unit", f"Unité non supportée '{request.unit}'. Attendue: '{settings.energy_unit}'."
        )

    _validate_no_future_leakage(request)

    try:
        champion = model_service.get_model()
    except ModelUnavailableError as exc:
        raise _reject(503, "model_unavailable", str(exc)) from exc

    try:
        history, notes = build_history(request)
        forecast, contract_notes = _forecast(champion, history, str(request.forecast_date))
    except ValueError as exc:  # entrée refusée par le contrat du modèle
        raise _reject(422, "invalid_history", str(exc)) from exc
    except Exception as exc:
        logger.exception("Échec de l'inférence")
        raise _reject(500, "inference", "Échec de l'inférence.") from exc

    version = str(getattr(champion, "version", "unknown"))
    predictions: list[HourlyPrediction] = []
    for row in forecast.to_dict(orient="records"):
        q10, q50, q90 = float(row["q10"]), float(row["q50"]), float(row["q90"])
        if not (q10 <= q50 <= q90):
            raise _reject(500, "quantiles", "Incohérence de quantiles retournée par le modèle.")
        predictions.append(
            HourlyPrediction(
                timestamp=pd.to_datetime(row["timestamp"]).to_pydatetime(),
                prediction=float(row["prediction"]),
                q10=q10,
                q50=q50,
                q90=q90,
                building_id=request.building_id,
                model_version=version,
                unit=settings.energy_unit,
            )
        )

    response = PredictResponse(
        building_id=request.building_id,
        forecast_date=request.forecast_date,
        model_version=version,
        unit=settings.energy_unit,
        predictions=predictions,
        warnings=notes + contract_notes,
    )
    metrics.PREDICTIONS.labels(version).inc()
    prediction_log.record(response)
    return response
