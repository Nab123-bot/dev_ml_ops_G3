"""Configuration centralisee du lot Data Engineering EnergyFlow AI."""
from pathlib import Path
import os

ROOT = Path(__file__).resolve().parent.parent
RAW_DATA_DIR = ROOT / "data" / "raw"
INTERIM_DATA_DIR = ROOT / "data" / "interim"
PROCESSED_DATA_DIR = ROOT / "data" / "processed"
DATA_PATH = PROCESSED_DATA_DIR / "energy_hourly.parquet"
TARGET = "meter_reading"
TIME_COLUMN = "timestamp"
BUILDING_COLUMN = "building_id"
FEATURES = ["building_id", "site_id", "air_temperature", "dew_temperature", "sea_level_pressure", "wind_direction", "wind_speed", "primaryspaceusage", "sqm", "yearbuilt", "numberoffloors"]
TEXT_COLUMN = None
TASK = "regression"
MAIN_METRIC = "mae"
SPLIT = "chronologique"
TEST_SIZE = 0.2
SEED = 42
MODELS_DIR = ROOT / "models"
BDG2_BASE_URL = "https://media.githubusercontent.com/media/buds-lab/building-data-genome-project-2/master"
BDG2_FILES = {"electricity_cleaned.csv": "data/meters/cleaned/electricity_cleaned.csv", "metadata.csv": "data/metadata/metadata.csv", "weather.csv": "data/weather/weather.csv"}
DEFAULT_BUILDING_LIMIT = int(os.getenv("BDG2_BUILDING_LIMIT", "10"))
SELECTED_BUILDINGS = tuple(filter(None, os.getenv("BDG2_BUILDINGS", "").split(",")))
CSV_CHUNK_SIZE = int(os.getenv("BDG2_CHUNK_SIZE", "2000"))
