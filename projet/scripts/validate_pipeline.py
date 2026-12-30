"""Verifie params.yaml, les sources et les artefacts ; code retour 1 si incomplet."""
import argparse
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from monprojet import config


def validate_params(params: dict) -> list:
    errors = []
    try:
        if not 0 < params["split"]["validation_size"] < 0.5:
            errors.append("split.validation_size doit etre entre 0 et 0.5")
        if params["training"]["metric"] != "mae":
            errors.append("training.metric : seule mae pilote la selection dans train.py")
        if params["training"]["tuning_iterations"] < 1:
            errors.append("training.tuning_iterations doit etre >= 1")
        if params["data"]["building_limit"] < 1:
            errors.append("data.building_limit doit etre >= 1")
        limits = params["acceptance"]
        if not 0 <= limits["coverage_min"] < limits["coverage_max"] <= 1:
            errors.append("acceptance : intervalle de couverture invalide")
    except (KeyError, TypeError) as error:
        errors.append(f"parametre manquant ou invalide : {error}")
    return errors


def missing_outputs(root: Path) -> list:
    stages = yaml.safe_load((root / "dvc.yaml").read_text(encoding="utf-8"))["stages"]
    paths = []
    for stage in stages.values():
        for item in stage.get("outs", []) + stage.get("metrics", []):
            paths.append(item if isinstance(item, str) else next(iter(item)))
    return [path for path in paths if not (root / path).exists()]


def registry_errors() -> list:
    """DVC ne voit pas le registre MLflow : verifie que le run et la version du depot y existent."""
    from mlflow.exceptions import MlflowException
    from monprojet.mlops import registry, tracking
    try:
        run_id = tracking.read_json(config.MODELS_DIR / "mlflow_run.json")["run_id"]
        found = [v for v in registry.list_versions() if v.run_id == run_id]
        tracking.client().get_run(run_id)
    except (OSError, MlflowException) as error:
        return [f"registre MLflow : {error} ; relancer dvc repro --force train"]
    return [] if found else ["registre MLflow : version absente ; relancer dvc repro --force register"]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", action="store_true", help="controle aussi le registre MLflow")
    args = parser.parse_args(argv)
    errors = validate_params(config.PARAMS)
    errors += [f"absent : {path}" for path in missing_outputs(config.ROOT)]
    errors += registry_errors() if args.registry else []
    print("\n".join(errors) if errors else "Pipeline complet.")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
