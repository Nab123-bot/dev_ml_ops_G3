from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
import logging
import time
import uuid
import pandas as pd
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from api.config import settings
from api.schemas import (
    BatchItemResult,
    BatchPredictRequest,
    BatchPredictResponse,
    HealthResponse,
    ModelInfoResponse,
    ModelMetricsResponse,
    PredictRequest,
    PredictResponse,
    ReadyResponse,
)
from api.services.model_service import ModelUnavailableError, model_service
from api.services.prediction_service import predict_single_day

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("energyflow.api")


@asynccontextmanager
async def lifespan(app: FastAPI):
    model_service.load_champion()
    yield


app = FastAPI(
    title="EnergyFlow AI API",
    description="API REST de prévision de consommation énergétique (Sprint 7)",
    version="1.0.0",
    lifespan=lifespan,
)


@app.middleware("http")
async def logging_middleware(request: Request, call_next):
    request_id = str(uuid.uuid4())
    start = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = (time.perf_counter() - start) * 1000
    response.headers["X-Request-ID"] = request_id
    version = (
        getattr(model_service._champion, "version", "none")
        if model_service.is_ready
        else "none"
    )
    logger.info(
        "request_id=%s endpoint=%s status=%d duration_ms=%.2f model_version=%s",
        request_id,
        request.url.path,
        response.status_code,
        elapsed_ms,
        version,
    )
    return response


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error("Erreur interne non gérée sur %s: %s", request.url.path, type(exc).__name__)
    return JSONResponse(status_code=500, content={"detail": "Erreur interne du serveur."})


@app.get("/health", response_model=HealthResponse, tags=["System"])
def health():
    return HealthResponse(status="ok", timestamp=datetime.now(timezone.utc))


@app.get("/ready", response_model=ReadyResponse, tags=["System"])
def ready():
    if not model_service.is_ready:
        raise HTTPException(status_code=503, detail="Modèle champion indisponible.")
    champion = model_service.get_model()
    return ReadyResponse(
        status="ready",
        model_loaded=True,
        model_name=settings.mlflow_model_name,
        model_version=str(getattr(champion, "version", "unknown")),
    )


@app.post("/model/reload", tags=["Model"])
def reload_model():
    ok = model_service.reload()
    if not ok:
        raise HTTPException(status_code=503, detail="Échec du rechargement du modèle.")
    return {"status": "reloaded", "version": getattr(model_service.get_model(), "version", "unknown")}


@app.get("/model/info", response_model=ModelInfoResponse, tags=["Model"])
def model_info():
    try:
        champion = model_service.get_model()
    except ModelUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    model = getattr(champion, "model", None)
    algorithm = "unknown"
    if isinstance(model, (list, tuple)):
        algorithm = type(model[-1]).__name__
    elif hasattr(model, "steps") and model.steps:
        algorithm = type(model.steps[-1][1]).__name__
    elif model is not None:
        algorithm = type(model).__name__
    return ModelInfoResponse(
        model_name=settings.mlflow_model_name,
        champion_version=str(getattr(champion, "version", "unknown")),
        algorithm=algorithm,
        training_date=(getattr(champion, "metrics", {}) or {}).get("training_date"),
        mlflow_run_id=(getattr(champion, "metrics", {}) or {}).get("run_id"),
        forecast_horizon_hours=settings.forecast_horizon_hours,
        unit=settings.energy_unit,
    )


@app.get("/model/metrics", response_model=ModelMetricsResponse, tags=["Model"])
def model_metrics():
    try:
        champion = model_service.get_model()
    except ModelUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    metrics = getattr(champion, "metrics", {}) or {}
    validation = {
        key: value for key, value in metrics.items()
        if key.startswith("val_")
    }
    test = {
        key: value for key, value in metrics.items()
        if key.startswith("test_")
    }
    baseline_improvement = {
        key: value for key, value in metrics.items()
        if "baseline" in key or "gain" in key
    }
    # Flat contracts also expose the public names used by the API.
    for source_key, target_key in (
        ("val_mae", "mae"), ("val_rmse", "rmse"), ("val_r2", "r2"),
        ("test_mae", "mae"), ("test_rmse", "rmse"), ("test_r2", "r2"),
        ("val_coverage", "coverage"), ("test_coverage", "coverage"),
        ("val_pinball", "pinball_loss"), ("test_pinball", "pinball_loss"),
    ):
        if source_key in metrics:
            (validation if source_key.startswith("val_") else test)[target_key] = metrics[source_key]
    return ModelMetricsResponse(
        validation=metrics.get("validation", validation),
        test=metrics.get("test", test),
        baseline_improvement=metrics.get("baseline_improvement", baseline_improvement),
    )


@app.get("/model/schema", tags=["Model"])
def model_schema():
    try:
        champion = model_service.get_model()
    except ModelUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    return {
        "input_schema": getattr(champion, "input_schema", {}),
        "output_schema": getattr(champion, "output_schema", {}),
    }


@app.get("/buildings", tags=["Data"])
def list_buildings():
    try:
        champion = model_service.get_model()
    except ModelUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    buildings = sorted(str(value) for value in champion.known_buildings)
    return {"buildings": buildings}


@app.get("/data/history", tags=["Data"])
def get_history(
    building_id: str = Query(...),
    start_date: str | None = Query(None),
    end_date: str | None = Query(None),
    limit: int = Query(500, ge=1, le=5000),
    offset: int = Query(0, ge=0),
):
    try:
        champion = model_service.get_model()
    except ModelUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    known = {str(value) for value in champion.known_buildings}
    if known and building_id not in known:
        raise HTTPException(status_code=404, detail=f"Bâtiment '{building_id}' introuvable.")

    sys_path = Path(__file__).resolve().parent.parent / "projet"
    if str(sys_path) not in __import__("sys").path:
        __import__("sys").path.insert(0, str(sys_path))
    from monprojet import config

    data_path = Path(config.DATA_PATH)
    if not data_path.exists():
        raise HTTPException(
            status_code=404,
            detail="Aucune source historique locale n'est disponible.",
        )
    frame = pd.read_parquet(data_path) if data_path.suffix == ".parquet" else pd.read_csv(data_path)
    frame = frame.loc[frame["building_id"].astype(str) == building_id].copy()
    if start_date:
        try:
            frame = frame.loc[pd.to_datetime(frame["timestamp"]) >= pd.Timestamp(start_date)]
        except (TypeError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=f"Période invalide: {exc}")
    if end_date:
        try:
            frame = frame.loc[pd.to_datetime(frame["timestamp"]) <= pd.Timestamp(end_date)]
        except (TypeError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=f"Période invalide: {exc}")
    frame = frame.sort_values("timestamp")
    total = len(frame)
    frame = frame.iloc[offset:offset + limit]
    data = [
        {
            "timestamp": str(row["timestamp"]),
            "consumption": row.get("meter_reading"),
            "temperature": row.get("air_temperature"),
        }
        for _, row in frame.iterrows()
    ]
    return {
        "building_id": building_id,
        "start_date": start_date,
        "end_date": end_date,
        "limit": limit,
        "offset": offset,
        "total": total,
        "data": data,
    }


@app.post("/predict", response_model=PredictResponse, tags=["Prediction"])
def predict(request: PredictRequest):
    return predict_single_day(request)


@app.post("/predict/batch", response_model=BatchPredictResponse, tags=["Prediction"])
def predict_batch(payload: BatchPredictRequest):
    if len(payload.requests) > settings.max_batch_size:
        raise HTTPException(
            status_code=422,
            detail=f"Taille du lot ({len(payload.requests)}) > limite ({settings.max_batch_size}).",
        )
    results: list[BatchItemResult] = []
    succeeded = 0
    failed = 0
    for idx, req in enumerate(payload.requests):
        try:
            res = predict_single_day(req)
            results.append(
                BatchItemResult(
                    index=idx,
                    building_id=req.building_id,
                    forecast_date=req.forecast_date,
                    status="ok",
                    data=res,
                )
            )
            succeeded += 1
        except HTTPException as exc:
            results.append(
                BatchItemResult(
                    index=idx,
                    building_id=req.building_id,
                    forecast_date=req.forecast_date,
                    status="error",
                    error=str(exc.detail),
                )
            )
            failed += 1
    return BatchPredictResponse(
        total=len(payload.requests),
        succeeded=succeeded,
        failed=failed,
        results=results,
    )
