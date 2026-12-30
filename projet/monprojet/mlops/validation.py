"""Criteres d'acceptation d'un candidat (fonctions pures + controle des artefacts)."""
from __future__ import annotations

import math
from pathlib import Path

import mlflow

from monprojet import config
from monprojet.mlops import registry, tracking

REQUIRED_ARTIFACTS = tuple(f"bundle/{name}" for name in tracking.BUNDLE_FILES) + (
    "evaluation/evaluation.json", "signature.json", "environment.json")


def check_performance(evaluation: dict, thresholds: dict | None = None) -> dict:
    """Retourne {critere: bool}. Une valeur absente ou non finie echoue."""
    limits = thresholds or config.PARAMS["acceptance"]
    checks = {}

    def finite(value):
        return isinstance(value, (int, float)) and math.isfinite(value)

    for part in ("validation", "test"):
        block = evaluation.get(part) or {}
        gain, coverage = block.get("gain_vs_seasonal"), block.get("coverage")
        checks[f"{part}_gain"] = finite(gain) and gain >= limits["min_gain_vs_seasonal"]
        checks[f"{part}_coverage"] = finite(coverage) and (
            limits["coverage_min"] <= coverage <= limits["coverage_max"])
        checks[f"{part}_no_crossing"] = block.get("quantile_crossings") == 0
    return checks


def artifact_paths(run_id: str) -> set:
    api, found, pending = tracking.client(), set(), [""]
    while pending:
        for item in api.list_artifacts(run_id, pending.pop() or None):
            pending.append(item.path) if item.is_dir else found.add(item.path)
    return found


def check_candidate(version) -> dict:
    """Controle artefacts, schema, evaluation et performances depuis le registre."""
    found = artifact_paths(version.run_id)
    checks = {"artifacts_available": set(REQUIRED_ARTIFACTS) <= found,
              "evaluation_documented": "evaluation/evaluation.json" in found}
    if not checks["artifacts_available"]:
        return {**checks, "input_schema": False}
    schema = mlflow.artifacts.load_dict(f"runs:/{version.run_id}/bundle/feature_schema.json")
    model_uri = f"models:/{tracking.model_name()}/{version.version}"
    signature = mlflow.models.get_model_info(model_uri).signature
    model = mlflow.sklearn.load_model(model_uri)
    checks["input_schema"] = bool(
        signature and signature.inputs.input_names() == schema["features"]
        == list(model.feature_names_in_))
    evaluation = mlflow.artifacts.load_dict(f"runs:/{version.run_id}/evaluation/evaluation.json")
    checks["evaluation_matches_data"] = evaluation.get("data_sha256") == version.tags.get("data_sha256")
    checks.update(check_performance(evaluation))
    champion = registry.alias_version(registry.CHAMPION)
    # Comparaison au champion sur la VALIDATION uniquement, et a donnees identiques.
    if champion and champion.tags.get("data_sha256") == version.tags.get("data_sha256"):
        checks["not_worse_than_champion"] = (
            registry.run_metrics(version)["val_mae"] <= registry.run_metrics(champion)["val_mae"])
    return checks
