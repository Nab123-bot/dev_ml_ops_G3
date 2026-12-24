"""Prepare un sous-ensemble reel et reproductible de BDG2 au format Parquet."""
import logging
import sys
from pathlib import Path
from time import perf_counter
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from monprojet import config
from monprojet.cleaning import clean_energy_data
from monprojet.ingestion import iter_bdg2_electricity, read_table, select_buildings
from monprojet.quality_report import build_quality_report, write_quality_report
from monprojet.validation import validate_energy_data
logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
LOGGER = logging.getLogger(__name__)

def _metadata_for(metadata, buildings):
    building_key = next((c for c in ("building_id", "building_id_kaggle") if c in metadata.columns), None)
    if building_key is None:
        raise ValueError("Les metadonnees ne contiennent pas d'identifiant de batiment.")
    metadata = metadata.rename(columns={building_key: "building_id"})
    metadata["building_id"] = metadata["building_id"].astype(str)
    return metadata[metadata["building_id"].isin(buildings)].copy()

def main():
    started = perf_counter()
    electricity_path = config.RAW_DATA_DIR / "electricity_cleaned.csv"
    metadata_path = config.RAW_DATA_DIR / "metadata.csv"
    weather_path = config.RAW_DATA_DIR / "weather.csv"
    for path in (electricity_path, metadata_path, weather_path):
        if not path.exists():
            raise FileNotFoundError(f"{path} absent; executez d'abord python scripts/download_data.py")
    buildings = select_buildings(electricity_path, config.SELECTED_BUILDINGS, config.DEFAULT_BUILDING_LIMIT)
    LOGGER.info("Batiments selectionnes: %s", ", ".join(buildings))
    raw = pd.concat(iter_bdg2_electricity(electricity_path, buildings, config.CSV_CHUNK_SIZE), ignore_index=True)
    cleaned, cleaning_stats = clean_energy_data(raw)
    metadata = _metadata_for(read_table(metadata_path), buildings)
    if "site" in metadata.columns and "site_id" not in metadata.columns:
        metadata = metadata.rename(columns={"site": "site_id"})
    merged = cleaned.merge(metadata, on="building_id", how="left", validate="many_to_one", indicator=True)
    unmatched_metadata = int(merged["_merge"].ne("both").sum())
    merged = merged.drop(columns="_merge")
    weather = read_table(weather_path, required_columns=("timestamp", "site_id"))
    weather["timestamp"] = pd.to_datetime(weather["timestamp"], errors="coerce")
    weather = weather.rename(columns={"airTemperature": "air_temperature", "dewTemperature": "dew_temperature", "seaLvlPressure": "sea_level_pressure", "windDirection": "wind_direction", "windSpeed": "wind_speed"})
    before_join = len(merged)
    merged = merged.merge(weather, on=["timestamp", "site_id"], how="left", validate="many_to_one")
    if len(merged) != before_join:
        raise RuntimeError("La jointure meteo a artificiellement duplique des observations.")
    validated = validate_energy_data(merged)
    config.INTERIM_DATA_DIR.mkdir(parents=True, exist_ok=True)
    config.PROCESSED_DATA_DIR.mkdir(parents=True, exist_ok=True)
    cleaned.to_parquet(config.INTERIM_DATA_DIR / "electricity_harmonized.parquet", index=False)
    validated.to_parquet(config.DATA_PATH, index=False)
    temperature_columns = validated.filter(like="temperature")
    unmatched_weather = int(temperature_columns.isna().all(axis=1).sum()) if len(temperature_columns.columns) else len(validated)
    report = build_quality_report(raw, validated, cleaning_stats, {"pandera": "passed", "unmatched_metadata_rows": unmatched_metadata, "unmatched_weather_rows": unmatched_weather}, perf_counter() - started)
    write_quality_report(report, config.PROCESSED_DATA_DIR / "quality_report.json")
    LOGGER.info("Produit: %s (%d lignes)", config.DATA_PATH, len(validated))

if __name__ == "__main__":
    main()
