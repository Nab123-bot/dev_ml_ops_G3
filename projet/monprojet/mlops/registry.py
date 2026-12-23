"""Model Registry : enregistrement, consultation, telechargement et chargement."""
from __future__ import annotations

import json
import tempfile
import warnings
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import mlflow
import numpy as np
import pandas as pd
from mlflow.exceptions import MlflowException

from monprojet import config
from monprojet.mlops import tracking

CANDIDATE, CHAMPION = "candidate", "champion"
# Variables d'entree fournies par l'appelant ; les autres sont calculees par build_features.
RAW_COLUMNS = tuple(config.FEATURES) + ("precipDepth1HR", "cloudCoverage")
CACHE_DIR = config.ROOT / "models" / "registry_cache"


def register(run_id: str):
    """Enregistre le modele d'un run (une seule version par run) et pose l'alias candidate."""
    api, name = tracking.client(), tracking.model_name()
    version = next((v for v in list_versions() if v.run_id == run_id), None)
    if version is None:
        run = api.get_run(run_id)
        version = mlflow.register_model(run.data.tags["model_uri"], name)
        for key in ("data_sha256", "data_origin", "git_commit", "git_dirty", "code_sha256", "algorithm"):
            api.set_model_version_tag(name, version.version, key, run.data.tags[key])
        api.set_model_version_tag(name, version.version, "source_run_id", run_id)
    api.set_registered_model_alias(name, CANDIDATE, version.version)
    return api.get_model_version(name, version.version)


def list_versions() -> list:
    api = tracking.client()
    found = api.search_model_versions(f"name='{tracking.model_name()}'")
    return sorted((api.get_model_version(v.name, v.version) for v in found), key=lambda v: int(v.version))


def get_version(version: str | int):
    try:
        return tracking.client().get_model_version(tracking.model_name(), str(version))
    except MlflowException as error:
        raise ValueError(f"Version {version} introuvable dans {tracking.model_name()}") from error


def alias_version(alias: str):
    """Version portant l'alias, ou None. Les pannes du serveur remontent."""
    for item in list_versions():
        if alias in item.aliases:
            return item
    return None


def run_metrics(version) -> dict:
    return tracking.client().get_run(version.run_id).data.metrics


def compare(versions: list | None = None) -> pd.DataFrame:
    rows = []
    for item in versions or list_versions():
        metrics = run_metrics(item)
        rows.append({"version": int(item.version), "aliases": ",".join(item.aliases),
                     "algorithm": item.tags.get("algorithm"),
                     "origin": item.tags.get("data_origin"), "data": item.tags.get("data_sha256", "")[:12],
                     **{k: metrics.get(k) for k in ("val_mae", "test_mae", "test_coverage")}})
    return pd.DataFrame(rows)


def download(version: str | int, destination: Path) -> Path:
    """Telecharge les artefacts complets d'une version precise et retourne le dossier bundle."""
    item = get_version(version)
    Path(destination).mkdir(parents=True, exist_ok=True)
    return Path(mlflow.artifacts.download_artifacts(
        run_id=item.run_id, artifact_path="bundle", dst_path=str(destination)))


def check_history(history, day, features: list, known_buildings: set) -> None:
    """Refuse une entree inexploitable (ValueError) ; avertit si la prevision est degradee."""
    if not isinstance(history, pd.DataFrame):
        raise ValueError("history doit etre un DataFrame pandas.")
    required = {config.TIME_COLUMN, config.BUILDING_COLUMN, config.TARGET} | (
        set(features) & set(RAW_COLUMNS))
    missing = required - set(history.columns)
    if missing:
        raise ValueError(f"Colonnes absentes de l'historique : {sorted(missing)}")
    try:
        day = pd.Timestamp(day)
        times = pd.to_datetime(history[config.TIME_COLUMN])
    except (ValueError, TypeError) as error:
        raise ValueError(f"Date invalide : {error}") from error
    if pd.isna(day) or day.tz is not None or getattr(times.dt, "tz", None) is not None:
        raise ValueError("Dates locales du site attendues, sans fuseau horaire.")
    if not times.eq(times.dt.floor("h")).all():
        raise ValueError("Horodatages attendus a l'heure pile, sans valeur manquante.")
    target = history[config.TARGET]
    if not pd.api.types.is_numeric_dtype(target):
        raise ValueError("meter_reading doit etre numerique (kWh).")
    known = target.dropna()
    if not np.isfinite(known).all() or (known < 0).any():
        raise ValueError("meter_reading doit etre fini et positif ou nul (kWh).")
    measured = times[target.notna()]
    if len(measured):
        if day - measured.max() > pd.Timedelta(hours=24):
            warnings.warn("Derniere mesure a plus de 24 h du jour prevu : prevision degradee.")
        if measured.min() > day - pd.Timedelta(hours=168):
            warnings.warn("Moins de 168 h d'historique : retards hebdomadaires imputes.")
    unknown = set(history[config.BUILDING_COLUMN].dropna().astype(str)) - known_buildings
    if unknown:
        warnings.warn(f"Batiment absent de l'entrainement : {sorted(unknown)} ; qualite inconnue.")


@dataclass(frozen=True)
class ApprovedModel:
    """Contrat fourni a l'API (personne 4)."""
    version: int
    model: object
    directory: Path
    input_schema: dict
    output_schema: list
    metrics: dict

    @property
    def known_buildings(self) -> set:
        """Batiments vus a l'entrainement, lus dans l'encodeur du modele."""
        for _, transformer, columns in self.model[0].transformers_:
            if config.BUILDING_COLUMN in columns:
                return set(transformer[-1].categories_[list(columns).index(config.BUILDING_COLUMN)])
        return set()

    def forecast_day(self, history: pd.DataFrame, day) -> pd.DataFrame:
        """24 lignes horaires ordonnees de `day` 00:00 a 23:00 (kWh)."""
        from monprojet.predict import forecast_day
        check_history(history, day, self.input_schema["features"], self.known_buildings)
        return forecast_day(history, day, models_dir=self.directory)


def load_model(version: str | int | None = None, cache_dir: Path | None = None) -> ApprovedModel:
    """Sans argument : charge le champion. Ne se replie jamais sur un fichier local."""
    item = alias_version(CHAMPION) if version is None else get_version(version)
    if item is None:
        raise LookupError("Aucun modele champion : promouvoir une version d'abord.")
    # Un dossier propre par run evite de melanger deux registres.
    target = Path(cache_dir or CACHE_DIR) / item.run_id
    directory = target / "bundle"
    if not (directory / "download_complete").exists():
        directory = download(item.version, target)
        (directory / "download_complete").write_text("ok", encoding="utf-8")
    model = mlflow.sklearn.load_model(f"models:/{tracking.model_name()}/{item.version}")
    schema = tracking.read_json(directory / "feature_schema.json")
    # Le serveur HTTP renvoie une chaine, SQLite un entier.
    return ApprovedModel(int(item.version), model, directory, schema, schema["output"], run_metrics(item))


def journal(event: dict) -> None:
    """Trace une decision dans le registre (partage) et dans un fichier local."""
    event = {"at": datetime.now(timezone.utc).isoformat(), **event}
    api, name = tracking.client(), tracking.model_name()
    key = "decision." + event["at"].replace(":", "-").replace("+", "_")
    api.set_registered_model_tag(name, key, json.dumps(event, ensure_ascii=False)[:4500])
    path = Path(tempfile.gettempdir()) if config.MODELS_DIR != config.ROOT / "models" else config.ROOT / "reports"
    path.mkdir(parents=True, exist_ok=True)
    with (path / "decisions.jsonl").open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(event, ensure_ascii=False) + "\n")
