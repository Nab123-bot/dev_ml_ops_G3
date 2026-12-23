from datetime import date, datetime
from typing import Any, Optional
from pydantic import BaseModel, Field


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
    forecast_horizon_hours: int = 24
    unit: str = "kWh"


class ModelMetricsResponse(BaseModel):
    validation: dict[str, Any] = Field(default_factory=dict)
    test: dict[str, Any] = Field(default_factory=dict)
    baseline_improvement: dict[str, Any] = Field(default_factory=dict)


class HistoryPoint(BaseModel):
    timestamp: datetime
    consumption: Optional[float] = None
    meter_reading: Optional[float] = Field(default=None, ge=0)
    building_id: Optional[str] = None
    site_id: Optional[str] = None
    air_temperature: Optional[float] = None
    dew_temperature: Optional[float] = None
    sea_level_pressure: Optional[float] = None
    wind_direction: Optional[float] = None
    wind_speed: Optional[float] = None
    precipDepth1HR: Optional[float] = None
    cloudCoverage: Optional[float] = None
    primaryspaceusage: Optional[str] = None
    sqm: Optional[float] = None
    yearbuilt: Optional[float] = None
    numberoffloors: Optional[float] = None

    @property
    def effective_reading(self) -> Optional[float]:
        return self.meter_reading if self.meter_reading is not None else self.consumption


class PredictRequest(BaseModel):
    building_id: str = Field(..., min_length=1)
    forecast_date: date
    history: list[HistoryPoint] = Field(..., min_length=1)
    unit: str = Field(default="kWh")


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
