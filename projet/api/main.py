import asyncio
import contextlib
import logging
import time
import uuid
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from api import metrics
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
from api.security import BodyLimitMiddleware, require_admin
from api.services.data_service import DataUnavailableError, data_service
from api.services.model_service import ModelUnavailableError, model_service
from api.services.prediction_service import predict_single_day

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("energyflow.api")


async def load_until_ready() -> None:
    """Reprise automatique : réessaie tant qu'aucun champion n'est chargé (MLflow arrêté, etc.)."""
    while not await asyncio.to_thread(model_service.load_champion):
        await asyncio.sleep(settings.model_retry_seconds)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # En tâche de fond : /health répond même si MLflow tarde ou est absent.
    task = asyncio.create_task(load_until_ready())
    yield
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task


app = FastAPI(
    title="EnergyFlow AI API",
    description="API REST de prévision de consommation énergétique",
    version="1.0.0",
    lifespan=lifespan,
)
app.add_middleware(BodyLimitMiddleware)
if settings.allowed_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "X-API-Key"],
    )


@app.middleware("http")
async def logging_middleware(request: Request, call_next):
    request_id = str(uuid.uuid4())
    start = time.perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        response.headers["X-Request-ID"] = request_id
        return response
    finally:
        elapsed = time.perf_counter() - start
        # Modèle de route et non chemin réel : le nombre de séries reste borné.
        endpoint = getattr(request.scope.get("route"), "path", "unmatched")
        if endpoint != "/metrics":
            metrics.observe_request(request.method, endpoint, status, elapsed)
            version = getattr(model_service._champion, "version", "none")
            logger.info(
                "request_id=%s method=%s endpoint=%s status=%d duration_ms=%.2f model_version=%s",
                request_id,
                request.method,
                endpoint,
                status,
                elapsed * 1000,
                version,
            )


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error("Erreur interne non gérée sur %s: %s", request.url.path, type(exc).__name__)
    return JSONResponse(status_code=500, content={"detail": "Erreur interne du serveur."})


@app.get("/health", response_model=HealthResponse, tags=["System"])
def health():
    return HealthResponse(status="ok", timestamp=datetime.now(UTC))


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


@app.get("/metrics", tags=["System"], include_in_schema=False)
def prometheus_metrics():
    metrics.MODEL_LOADED.set(int(model_service.is_ready))
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post("/model/reload", tags=["Model"], dependencies=[Depends(require_admin)])
def reload_model():
    if not model_service.reload():
        kept = " L'ancienne version reste en service." if model_service.is_ready else ""
        raise HTTPException(status_code=503, detail=f"Échec du rechargement du modèle.{kept}")
    return {"status": "reloaded", "version": getattr(model_service.get_model(), "version", "unknown")}


@app.get("/model/info", response_model=ModelInfoResponse, tags=["Model"])
def model_info():
    try:
        champion = model_service.get_model()
    except ModelUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return ModelInfoResponse(
        model_name=settings.mlflow_model_name,
        champion_version=str(getattr(champion, "version", "unknown")),
        algorithm=model_service.details.get("algorithm", "unknown"),
        training_date=model_service.details.get("trained_at"),
        mlflow_run_id=model_service.details.get("run_id"),
        data_origin=model_service.details.get("data_origin"),
        forecast_horizon_hours=settings.forecast_horizon_hours,
        unit=settings.energy_unit,
    )


@app.get("/model/metrics", response_model=ModelMetricsResponse, tags=["Model"])
def model_metrics():
    try:
        champion = model_service.get_model()
    except ModelUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    # Le registre MLflow stocke des clés plates : val_mae, test_mae, test_gain_vs_seasonal...
    values = champion.metrics
    gain = "gain_vs_seasonal"

    def group(prefix: str) -> dict:
        return {
            key.removeprefix(prefix): value
            for key, value in values.items()
            if key.startswith(prefix) and not key.endswith(gain)
        }

    return ModelMetricsResponse(
        validation=group("val_"),
        test=group("test_"),
        baseline_improvement={
            name: values[key]
            for name, key in (("validation", f"val_{gain}"), ("test", f"test_{gain}"))
            if key in values
        },
    )


@app.get("/model/schema", tags=["Model"])
def model_schema():
    try:
        champion = model_service.get_model()
    except ModelUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return {
        "input_schema": getattr(champion, "input_schema", {}),
        "output_schema": getattr(champion, "output_schema", {}),
    }


@app.get("/buildings", tags=["Data"])
def list_buildings():
    try:
        return {"buildings": data_service.buildings()}
    except DataUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get("/data/history", tags=["Data"])
def get_history(
    building_id: str = Query(..., max_length=100),
    start_date: date | None = Query(None),
    end_date: date | None = Query(None),
    limit: int = Query(500, ge=1, le=5000),
    offset: int = Query(0, ge=0),
):
    try:
        total, rows = data_service.history(building_id, start_date, end_date, limit, offset)
    except DataUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if not total and data_service.building(building_id) is None:
        raise HTTPException(status_code=404, detail="Bâtiment inconnu.")
    return {
        "building_id": building_id,
        "start_date": start_date,
        "end_date": end_date,
        "limit": limit,
        "offset": offset,
        "total": total,
        "data": rows,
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
    metrics.BATCH_SIZE.observe(len(payload.requests))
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
