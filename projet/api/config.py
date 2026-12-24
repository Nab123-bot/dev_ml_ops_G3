"""Configuration de l'API, validee au demarrage (variables d'environnement ou fichier .env)."""

import os
from pathlib import Path

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_DIR = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", env_ignore_empty=True)

    mlflow_tracking_uri: str = "http://127.0.0.1:5000"
    mlflow_model_name: str = "EnergyFlow-Forecaster"
    max_batch_size: int = Field(default=50, ge=1, le=500)
    min_history_hours: int = Field(default=168, ge=1)
    max_history_points: int = Field(default=2208, ge=24)
    max_body_bytes: int = Field(default=5_000_000, ge=1_000)
    energy_unit: str = "kWh"
    forecast_horizon_hours: int = 24

    # Sans jeton, les operations d'administration (rechargement du modele) sont desactivees.
    api_admin_token: SecretStr | None = None
    # Origines separees par des virgules ; vide = aucune origine tierce autorisee.
    cors_origins: str = ""
    model_retry_seconds: float = Field(default=30, gt=0)
    prediction_log: bool = True
    monitoring_dir: Path = PROJECT_DIR / "monitoring_data"

    @field_validator("mlflow_tracking_uri")
    @classmethod
    def known_scheme(cls, value: str) -> str:
        if not value.startswith(("http://", "https://", "sqlite:///")):
            raise ValueError("MLFLOW_TRACKING_URI doit commencer par http://, https:// ou sqlite:///")
        return value

    @field_validator("api_admin_token")
    @classmethod
    def strong_token(cls, value: SecretStr | None) -> SecretStr | None:
        if value is not None and len(value.get_secret_value()) < 16:
            raise ValueError("API_ADMIN_TOKEN doit contenir au moins 16 caracteres")
        return value

    @property
    def allowed_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


settings = Settings()
# monprojet.mlops lit directement l'environnement : lui transmettre les valeurs venues de .env.
os.environ.setdefault("MLFLOW_TRACKING_URI", settings.mlflow_tracking_uri)
os.environ.setdefault("MLFLOW_MODEL_NAME", settings.mlflow_model_name)
