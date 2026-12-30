"""Reentrainement controle : derive ou deterioration -> candidat -> comparaison -> promotion.

python -m monitoring.retraining                      # affiche le plan, ne lance rien
python -m monitoring.retraining --execute            # entraine et enregistre un candidat
python -m monitoring.retraining --execute --promote  # promeut ensuite, si TOUS les criteres passent
python -m monitoring.retraining --reason "nouvelles donnees 2018" --execute

La promotion et le rollback sont ceux de la personne 3 (monprojet.mlops.promotion et rollback).
Avant de lancer : deposer les nouvelles sources BDG2 dans data/raw/.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import httpx

from monitoring.settings import monitoring_dir
from monprojet import config
from monprojet.baselines import paired_errors
from monprojet.data import load_data, temporal_three_way_split
from monprojet.features import build_features
from monprojet.mlops import promotion, registry

Runner = Callable[..., None]


def journal(event: str, **details) -> None:
    path = monitoring_dir() / "journal" / "retraining.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    line = {"at": datetime.now(UTC).isoformat(timespec="seconds"), "event": event, **details}
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(line, ensure_ascii=False) + "\n")
    print(json.dumps(line, ensure_ascii=False))


def triggers(reports: Path) -> list[str]:
    """Motifs issus des derniers rapports. Un rapport absent n'est pas un motif."""

    def read(name: str) -> dict:
        path = reports / name
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}

    drift, performance = read("drift_latest.json"), read("performance_latest.json")
    reasons = []
    if drift.get("data_drift", {}).get("detected"):
        reasons.append("derive importante des donnees")
    if performance.get("degraded"):
        reasons.append("deterioration confirmee des performances")
    if performance.get("coverage_in_range") is False:
        reasons.append("couverture probabiliste hors criteres")
    return reasons


def dvc_repro(*stages: str) -> None:
    subprocess.run([sys.executable, "-m", "dvc", "repro", *stages], cwd=config.ROOT, check=True)  # noqa: S603


def data_hash() -> str:
    return hashlib.sha256(config.DATA_PATH.read_bytes()).hexdigest()


def compare(champion, candidate) -> dict:
    """Champion et candidat sur les MEMES heures : la periode de test des donnees actuelles."""
    _, _, X, _, _, y = temporal_three_way_split(build_features(load_data(), daily=True))
    result: dict = {"rows": len(X)}
    for name, model in (("champion", champion), ("candidate", candidate)):
        predicted = model.model.predict(X[model.input_schema["features"]])
        gain = paired_errors(X, y, predicted)["gain"]
        result[name] = {
            "version": model.version,
            "mae": float((y - predicted).abs().mean()),
            "gain_vs_seasonal": None if gain is None else float(gain),
        }
    result["candidate_not_worse"] = result["candidate"]["mae"] <= result["champion"]["mae"]
    return result


def reload_api(expected_version: int) -> bool:
    """Demande a l'API de charger le nouveau champion, puis verifie la version servie."""
    url, token = os.getenv("API_BASE_URL", "http://127.0.0.1:8000"), os.getenv("API_ADMIN_TOKEN", "")
    try:
        answer = httpx.post(f"{url}/model/reload", headers={"X-API-Key": token}, timeout=120)
        served = httpx.get(f"{url}/ready", timeout=10)
        ok = answer.status_code == 200 and served.json().get("model_version") == str(expected_version)
        journal("api_reload", ok=ok, http_status=answer.status_code)
    except (httpx.HTTPError, ValueError) as error:
        ok = False
        journal("api_reload", ok=False, error=type(error).__name__)
    return ok


def retrain(
    reasons: list[str],
    promote: bool = False,
    run_dvc: Runner = dvc_repro,
    test_runner: Callable[[], bool] = promotion.run_tests,
    reload: Callable[[int], bool] = reload_api,
) -> dict:
    """Execute la chaine. Toute etape en echec arrete tout : le champion en service ne change pas."""
    current = registry.alias_version(registry.CHAMPION)
    journal("started", reasons=reasons, champion=int(current.version) if current else None, promote=promote)
    try:
        run_dvc("prepare")  # empreintes, colonnes, Pandera : bloque des donnees invalides
        unchanged = bool(current and current.tags.get("data_sha256") == data_hash())
        journal("data_validated", data_changed=not unchanged)
        run_dvc("register")
    except subprocess.CalledProcessError as error:
        journal("stopped", step=str(error.cmd[-1]), returncode=error.returncode)
        return {"outcome": "pipeline_failed", "step": str(error.cmd[-1])}

    item = registry.alias_version(registry.CANDIDATE)
    if item is None or (current and item.version == current.version):
        journal("no_new_candidate", note="donnees, code et parametres inchanges : rien a reentrainer")
        return {"outcome": "no_new_candidate"}

    version = int(item.version)
    comparison = None
    if current:
        comparison = compare(registry.load_model(current.version), registry.load_model(version))
        journal("compared", **comparison)
        if not comparison["candidate_not_worse"]:
            journal("rejected", version=version, reason="candidat moins bon que le champion")
            return {"outcome": "rejected", "version": version, "comparison": comparison}
    if not promote:
        journal("awaiting_approval", version=version,
                command=f"python -m monprojet.mlops.promotion --version {version}")  # fmt: skip
        return {"outcome": "awaiting_approval", "version": version, "comparison": comparison}

    decision = promotion.promote(version, test_runner=test_runner)
    journal("promotion", version=version, accepted=decision["accepted"], checks=decision["checks"])
    if not decision["accepted"]:
        return {"outcome": "rejected", "version": version, "decision": decision, "comparison": comparison}
    reloaded = reload(version)
    return {"outcome": "promoted", "version": version, "api_reloaded": reloaded, "comparison": comparison}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--execute", action="store_true", help="sans cette option, affiche seulement le plan")
    parser.add_argument("--promote", action="store_true", help="promeut si tous les criteres sont satisfaits")
    parser.add_argument("--reason", help="motif d'un reentrainement demande par l'equipe")
    args = parser.parse_args(argv)
    reasons = triggers(monitoring_dir() / "reports") + ([args.reason] if args.reason else [])
    if not reasons:
        print("Aucun motif de reentrainement dans les derniers rapports.")
        return 0
    if not args.execute:
        print(f"Motifs : {'; '.join(reasons)}\nPlan : dvc repro prepare, dvc repro register, comparaison au "
              "champion, puis promotion seulement avec --promote.\nRelancer avec --execute.")  # fmt: skip
        return 0
    outcome = retrain(reasons, promote=args.promote)
    print(json.dumps(outcome, indent=2, ensure_ascii=False, default=str))
    return 1 if outcome["outcome"] in {"pipeline_failed", "rejected"} else 0


if __name__ == "__main__":
    raise SystemExit(main())
