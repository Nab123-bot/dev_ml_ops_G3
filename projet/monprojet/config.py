"""Configuration centralisee du lot Data Engineering EnergyFlow AI."""
from pathlib import Path
import os

import yaml

ROOT = Path(__file__).resolve().parent.parent
PARAMS = yaml.safe_load((ROOT / "params.yaml").read_text(encoding="utf-8"))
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
MAIN_METRIC = PARAMS["training"]["metric"]
SPLIT = "chronologique"
TEST_SIZE = 0.2
VALIDATION_SIZE = PARAMS["split"]["validation_size"]
SEED = PARAMS["project"]["seed"]
TUNING_ITERATIONS = PARAMS["training"]["tuning_iterations"]
MODELS_DIR = ROOT / "models"
BDG2_BASE_URL = "https://media.githubusercontent.com/media/buds-lab/building-data-genome-project-2/master"
BDG2_FILES = {"electricity_cleaned.csv": "data/meters/cleaned/electricity_cleaned.csv", "metadata.csv": "data/metadata/metadata.csv", "weather.csv": "data/weather/weather.csv"}
# Empreintes officielles (pointeurs Git LFS du depot BDG2, relevees le 22 decembre 2026).
BDG2_SHA256 = {
    "electricity_cleaned.csv": "b6ffc9b4dfcefe5c753594730a08ae822b0d50fec6815abb8f185591e6c630a3",
    "metadata.csv": "992d0b29f24f96ad4332bc4dbb534b7bdd7dd2689aad093f94e93068ecddca02",
    "weather.csv": "a8189f1c6acdf3b9933a9e6354b8e7c1278cd56a7075929623a17565d44f04bd",
}
DEFAULT_BUILDING_LIMIT = int(os.getenv("BDG2_BUILDING_LIMIT", PARAMS["data"]["building_limit"]))
SELECTED_BUILDINGS = tuple(filter(None, os.getenv("BDG2_BUILDINGS", ",".join(PARAMS["data"]["buildings"])).split(",")))
CSV_CHUNK_SIZE = int(os.getenv("BDG2_CHUNK_SIZE", PARAMS["data"]["chunk_size"]))
