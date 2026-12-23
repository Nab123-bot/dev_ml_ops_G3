from datetime import datetime, time
import pandas as pd
from fastapi import HTTPException
from api.config import settings
from api.schemas import HourlyPrediction, PredictRequest, PredictResponse
from api.services.model_service import ModelUnavailableError, model_service


def _validate_no_future_leakage(request: PredictRequest) -> None:
    cutoff = datetime.combine(request.forecast_date, time.min)
    for point in request.history:
        ts = point.timestamp.replace(tzinfo=None)
        if ts >= cutoff:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Fuite temporelle détectée: observation {ts.isoformat()} "
                    f">= date de prévision {request.forecast_date.isoformat()}."
                ),
            )

    if len(request.history) > 5000:
        raise HTTPException(status_code=422, detail="Historique supérieur à la taille maximale autorisée.")
    if len({point.timestamp.replace(tzinfo=None) for point in request.history}) != len(request.history):
        raise HTTPException(status_code=422, detail="L'historique contient des horodatages dupliqués.")
    if len(request.history) < 1:
        raise HTTPException(status_code=422, detail="Historique insuffisant.")
    for point in request.history:
        if point.building_id is not None and point.building_id != request.building_id:
            raise HTTPException(
                status_code=422,
                detail="L'historique contient un identifiant de bâtiment différent de la demande.",
            )
        reading = point.meter_reading if point.meter_reading is not None else point.consumption
        if reading is not None and (not pd.notna(reading) or reading < 0):
            raise HTTPException(status_code=422, detail="meter_reading doit être positif ou nul.")


def predict_single_day(request: PredictRequest) -> PredictResponse:
    if request.unit != settings.energy_unit:
        raise HTTPException(
            status_code=422,
            detail=f"Unité non supportée '{request.unit}'. Attendue: '{settings.energy_unit}'.",
        )

    _validate_no_future_leakage(request)

    try:
        champion = model_service.get_model()
    except ModelUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc))

    history_df = pd.DataFrame([p.model_dump() for p in request.history])
    if "meter_reading" not in history_df:
        history_df["meter_reading"] = pd.NA
    consumption = history_df["consumption"] if "consumption" in history_df else pd.Series(
        pd.NA, index=history_df.index
    )
    history_df["meter_reading"] = pd.to_numeric(
        history_df["meter_reading"].where(history_df["meter_reading"].notna(), consumption),
        errors="coerce",
    )
    history_df["building_id"] = history_df.get(
        "building_id", pd.Series(request.building_id, index=history_df.index)
    ).fillna(request.building_id)
    history_df = history_df.rename(columns={"timestamp": "timestamp"})
    history_df = history_df.sort_values("timestamp").reset_index(drop=True)

    try:
        raw_forecast = champion.forecast_day(history_df, str(request.forecast_date))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        logger = __import__("logging").getLogger("energyflow.prediction")
        logger.exception("Échec interne du modèle")
        raise HTTPException(status_code=500, detail="Erreur interne pendant la prévision.")
    version = str(getattr(champion, "version", "unknown"))

    rows = (
        raw_forecast.to_dict(orient="records")
        if isinstance(raw_forecast, pd.DataFrame)
        else list(raw_forecast)
    )

    predictions: list[HourlyPrediction] = []
    for row in rows:
        q10 = float(row.get("q10", row.get("prediction", 0.0)))
        q50 = float(row.get("q50", row.get("prediction", 0.0)))
        q90 = float(row.get("q90", row.get("prediction", 0.0)))
        if not (q10 <= q50 <= q90):
            raise HTTPException(
                status_code=500,
                detail="Incohérence de quantiles retournée par le modèle.",
            )
        predictions.append(
            HourlyPrediction(
                timestamp=pd.to_datetime(row["timestamp"]).to_pydatetime(),
                prediction=float(row.get("prediction", q50)),
                q10=q10,
                q50=q50,
                q90=q90,
                building_id=request.building_id,
                model_version=version,
                unit=settings.energy_unit,
            )
        )

    if len(predictions) != settings.forecast_horizon_hours:
        raise HTTPException(
            status_code=500,
            detail=f"Le modèle a retourné {len(predictions)} heures au lieu de {settings.forecast_horizon_hours}.",
        )

    return PredictResponse(
        building_id=request.building_id,
        forecast_date=request.forecast_date,
        model_version=version,
        unit=settings.energy_unit,
        predictions=predictions,
    )
