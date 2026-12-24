"""Validation globale du projet : controle ce qui est verifiable ici et maintenant.

python scripts/validate_project.py [--tests] [--no-stack]

--tests     execute aussi toute la suite pytest (plusieurs minutes)
--no-stack  ne controle pas les conteneurs ; MLflow doit quand meme repondre (start_mlflow.ps1)

Resultat : tableau a l'ecran et reports/validation.json. Code retour 1 au premier critere obligatoire
non satisfait. Rien n'est repute valide sans avoir ete execute.
"""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("MLFLOW_HTTP_REQUEST_MAX_RETRIES", "2")

COMPONENTS = {
    "Data Engineering (sprints 1-2)": ["monprojet/ingestion.py", "monprojet/cleaning.py", "monprojet/validation.py"],
    "Features et modele (sprints 3-4)": ["monprojet/features.py", "monprojet/train.py", "monprojet/predict.py"],
    "MLflow et DVC (sprints 5-6)": ["monprojet/mlops/registry.py", "dvc.yaml", "dvc.lock"],
    "API et interface (sprints 7-8)": ["api/main.py", "frontend/app.py"],
    "Docker et CI (sprint 9)": ["docker-compose.yml", "docker-compose.16gb.yml", "../.github/workflows/ci.yml"],
    "Monitoring (sprint 10)": ["monitoring/prometheus/alerts.yml", "monitoring/drift/report.py",
                               "monitoring/retraining.py", "monitoring/grafana/dashboards/api.json"],
}  # fmt: skip
FORBIDDEN = (".env", ".joblib", ".parquet", ".pkl", "mlflow.db", "electricity_cleaned.csv", "weather.csv")


class Skipped(Exception):
    """Controle impossible dans cet environnement : ni reussi ni echoue."""


def run(*args: str, timeout: int = 120) -> str:
    done = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, timeout=timeout)
    if done.returncode:
        raise RuntimeError((done.stderr or done.stdout).strip()[-400:])
    return done.stdout.strip()


def components() -> str:
    missing = [path for paths in COMPONENTS.values() for path in paths if not (ROOT / path).exists()]
    if missing:
        raise RuntimeError(f"absents : {missing}")
    return f"{len(COMPONENTS)} lots presents"


def params() -> str:
    from monprojet import config
    from scripts.validate_pipeline import validate_params

    errors = validate_params(config.PARAMS)
    if errors:
        raise RuntimeError("; ".join(errors))
    return f"seuils : {config.PARAMS['acceptance']}"


def repository() -> str:
    if not shutil.which("git"):
        raise Skipped("git absent")
    tracked = run("git", "ls-files", ".").splitlines()
    wrong = [name for name in tracked if Path(name).name.endswith(FORBIDDEN)]
    if wrong:
        raise RuntimeError(f"secrets, donnees ou modeles suivis par Git : {wrong[:5]}")
    return f"{len(tracked)} fichiers suivis, aucun secret ni jeu de donnees"


def pipeline() -> str:
    """Compare les fichiers a dvc.lock, y compris quand le cache DVC est vide (archive, copie)."""
    status = json.loads(run(sys.executable, "-m", "dvc", "status", "--json", "dvc.yaml"))
    changes = [change for stage in status.values() for change in stage]
    uncached = {
        path
        for change in changes
        if isinstance(change, dict)
        for path, state in change.get("changed outs", {}).items()
        if state == "not in cache"
    }
    others = [c for c in changes if not (isinstance(c, dict) and set(c.get("changed outs", {})) <= uncached)]
    others += [c for c in changes if isinstance(c, dict) and set(c) != {"changed outs"}]
    if others:
        raise RuntimeError(f"pipeline a relancer (dvc repro) : {str(others)[:300]}")
    if not uncached:
        return "donnees, code, modeles et dvc.lock coherents"
    # Sans cache, DVC ne dit pas si un fichier a ete modifie : comparer les empreintes directement.
    lock = yaml.safe_load((ROOT / "dvc.lock").read_text(encoding="utf-8"))
    expected = {out["path"]: out["md5"] for stage in lock["stages"].values() for out in stage.get("outs", [])}
    wrong = []
    for path in sorted(uncached):
        with (ROOT / path).open("rb") as handle:
            if hashlib.file_digest(handle, "md5").hexdigest() != expected[Path(path).as_posix()]:
                wrong.append(path)
    if wrong:
        raise RuntimeError(f"fichiers differents de dvc.lock : {wrong}")
    return f"{len(uncached)} fichiers identiques a dvc.lock (cache DVC local vide)"


def champion() -> str:
    """Relit les criteres d'acceptation dans le registre, sur l'evaluation du champion."""
    import mlflow

    from monprojet.mlops import registry, validation

    item = registry.alias_version(registry.CHAMPION)
    if item is None:
        raise RuntimeError("aucun champion dans le registre")
    if item.tags.get("data_origin") != "BDG2":
        raise RuntimeError(f"champion entraine sur {item.tags.get('data_origin')}, pas sur BDG2")
    evaluation = mlflow.artifacts.load_dict(f"runs:/{item.run_id}/evaluation/evaluation.json")
    failed = [name for name, ok in validation.check_performance(evaluation).items() if not ok]
    if failed:
        raise RuntimeError(f"criteres non satisfaits : {failed}")
    test = evaluation["test"]
    return (f"version {item.version}, MAE {test['mae']:.3f} kWh, gain {test['gain_vs_seasonal']:.2%}, "
            f"couverture {test['coverage']:.2%}")  # fmt: skip


def compose() -> str:
    if not shutil.which("docker"):
        raise Skipped("Docker absent")
    run("docker", "compose", "-f", "docker-compose.yml", "-f", "docker-compose.16gb.yml",
        "--profile", "monitoring", "--profile", "jobs", "config", "--quiet")  # fmt: skip
    return "docker-compose.yml et profil 16 Go valides"


def containers() -> str:
    if not shutil.which("docker"):
        raise Skipped("Docker absent")
    lines = run("docker", "compose", "--profile", "monitoring", "ps", "-a", "--format", "json").splitlines()
    rows = [json.loads(line) for line in lines]
    if not rows:
        raise RuntimeError("aucun service demarre : docker compose --profile monitoring up -d")
    bad = [
        row["Service"] for row in rows if row["State"] != "running" or row["Health"] not in ("healthy", "")
    ]
    if bad:
        raise RuntimeError(f"services en defaut : {bad}")
    return f"{len(rows)} services en marche : {', '.join(sorted(row['Service'] for row in rows))}"


def smoke() -> str:
    return run(sys.executable, "scripts/smoke_test.py", "--monitoring", timeout=300).splitlines()[-1]


def tests() -> str:
    return run(sys.executable, "-m", "pytest", "-q", "-W", "ignore", timeout=3600).splitlines()[-1]


def reports() -> str:
    from monitoring.settings import monitoring_dir

    directory = monitoring_dir() / "reports"
    if not (directory / "drift_latest.json").exists():
        raise RuntimeError("aucun rapport : docker compose run --rm drift")
    drift = json.loads((directory / "drift_latest.json").read_text(encoding="utf-8"))
    result = json.loads((directory / "performance_latest.json").read_text(encoding="utf-8"))
    return f"donnees : {drift['data_drift']['status']} ; performance : {result['status']}"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--tests", action="store_true")
    parser.add_argument("--no-stack", action="store_true")
    args = parser.parse_args(argv)
    steps = [("Composants des dix sprints", components), ("params.yaml", params), ("Depot Git", repository),
             ("Pipeline DVC", pipeline), ("Champion MLflow", champion), ("Docker Compose", compose)]  # fmt: skip
    if not args.no_stack:
        steps += [
            ("Conteneurs", containers),
            ("Chaine en service", smoke),
            ("Rapports de monitoring", reports),
        ]
    if args.tests:
        steps.append(("Tests automatises", tests))
    results = []
    for name, check in steps:
        try:
            state, detail = "OK", check()
        except Skipped as reason:
            state, detail = "NON VERIFIE", str(reason)
        except Exception as error:  # un controle en panne est un controle en echec
            state, detail = "ECHEC", f"{type(error).__name__} : {error}"
        results.append({"check": name, "state": state, "detail": detail})
        print(f"{state:<12} {name} : {detail}", flush=True)
    if not args.tests:
        results.append({"check": "Tests automatises", "state": "NON VERIFIE", "detail": "option --tests"})
        print("NON VERIFIE  Tests automatises : ajouter --tests")
    failed = sum(row["state"] == "ECHEC" for row in results)
    content = {"at": datetime.now(UTC).isoformat(timespec="seconds"), "failed": failed, "results": results}
    path = ROOT / "reports" / "validation.json"
    path.write_text(json.dumps(content, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(f"{failed} echec(s). Detail : {path}")
    return int(failed > 0)


if __name__ == "__main__":
    raise SystemExit(main())
