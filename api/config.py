from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    mlflow_tracking_uri: str = "http://127.0.0.1:5000"
    mlflow_model_name: str = "EnergyFlow-Forecaster"
    mlflow_model_alias: str = "champion"
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    max_batch_size: int = 50
    min_history_hours: int = 168
    energy_unit: str = "kWh"
    forecast_horizon_hours: int = 24


settings = Settings()
