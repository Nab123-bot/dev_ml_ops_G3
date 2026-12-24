from datetime import date, datetime
from typing import Any, Optional

from pydantic import BaseModel, Field, model_validator

from api.config import settings


class HealthResponse(BaseModel):
    status: str = "ok"
    timestamp: datetime


class ReadyResponse(BaseModel):
    status: str
    model_loaded: bool
    model_name: str
    model_version: Optional[str] = None


class ModelInfoResponse(BaseModel):
    model_name: str
    champion_version: str
    algorithm: str
    training_date: Optional[str] = None
    mlflow_run_id: Optional[str] = None
    data_origin: Optional[str] = None
    forecast_horizon_hours: int = 24
    unit: str = "kWh"


class ModelMetricsResponse(BaseModel):
    validation: dict[str, Any] = Field(default_factory=dict)
    test: dict[str, Any] = Field(default_factory=dict)
    baseline_improvement: dict[str, Any] = Field(default_factory=dict)


class HistoryPoint(BaseModel):
    """Une heure mesurée. Une valeur absente (null) est permise, une valeur infinie non."""

    timestamp: datetime
    consumption: Optional[float] = Field(default=None, allow_inf_nan=False)
    temperature: Optional[float] = Field(default=None, allow_inf_nan=False)
    dew_temperature: Optional[float] = Field(default=None, allow_inf_nan=False)
    sea_level_pressure: Optional[float] = Field(default=None, allow_inf_nan=False)
    wind_direction: Optional[float] = Field(default=None, allow_inf_nan=False)
    wind_speed: Optional[float] = Field(default=None, allow_inf_nan=False)
    precipDepth1HR: Optional[float] = Field(default=None, allow_inf_nan=False)
    cloudCoverage: Optional[float] = Field(default=None, allow_inf_nan=False)


class BuildingInfo(BaseModel):
    """Caractéristiques du bâtiment. Inutile pour un bâtiment déjà présent dans les données BDG2."""

    site_id: Optional[str] = Field(default=None, max_length=100)
    primaryspaceusage: Optional[str] = Field(default=None, max_length=100)
    sqm: Optional[float] = Field(default=None, gt=0, allow_inf_nan=False)
    yearbuilt: Optional[float] = Field(default=None, allow_inf_nan=False)
    numberoffloors: Optional[float] = Field(default=None, allow_inf_nan=False)


class PredictRequest(BaseModel):
    building_id: str = Field(..., min_length=1, max_length=100, pattern=r"^[A-Za-z0-9_-]+$")
    forecast_date: date
    history: list[HistoryPoint] = Field(..., min_length=1)
    building: Optional[BuildingInfo] = None
    unit: str = Field(default="kWh", max_length=20)

    @model_validator(mode="after")
    def bounded_history(self) -> "PredictRequest":
        if len(self.history) > settings.max_history_points:
            raise ValueError(f"historique limité à {settings.max_history_points} heures")
        return self


class HourlyPrediction(BaseModel):
    timestamp: datetime
    prediction: float
    q10: float
    q50: float
    q90: float
    building_id: str
    model_version: str
    unit: str


class PredictResponse(BaseModel):
    building_id: str
    forecast_date: date
    model_version: str
    unit: str
    predictions: list[HourlyPrediction]
    warnings: list[str] = Field(default_factory=list)


class BatchPredictRequest(BaseModel):
    requests: list[PredictRequest] = Field(..., min_length=1)


class BatchItemResult(BaseModel):
    index: int
    building_id: str
    forecast_date: date
    status: str
    data: Optional[PredictResponse] = None
    error: Optional[str] = None


class BatchPredictResponse(BaseModel):
    total: int
    succeeded: int
    failed: int
    results: list[BatchItemResult]
