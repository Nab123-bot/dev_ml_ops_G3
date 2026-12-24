"""Verifie en moins d'une minute que la pile demarree fonctionne vraiment.

python scripts/smoke_test.py [--monitoring] [--allow-no-model]

Adresses : API_URL, STREAMLIT_URL, MLFLOW_URL, PROMETHEUS_URL, GRAFANA_URL (defaut : ports de .env).
Code retour 1 si un controle echoue.
"""

import argparse
import os
import sys
import time
from datetime import date, timedelta
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]


def read_env(path: Path = ROOT / ".env") -> dict:
    if not path.exists():
        return {}
    lines = (line.strip() for line in path.read_text(encoding="utf-8").splitlines())
    return dict(line.split("=", 1) for line in lines if line and not line.startswith("#") and "=" in line)


def addresses() -> dict:
    env = {**read_env(), **os.environ}
    ports = {"API": 8000, "STREAMLIT": 8501, "MLFLOW": 5000, "PROMETHEUS": 9090, "GRAFANA": 3000}
    return {
        name: env.get(f"{name}_URL") or f"http://127.0.0.1:{env.get(f'{name}_PORT') or port}"
        for name, port in ports.items()
    }


def wait_ready(http: httpx.Client, url: str, seconds: float) -> httpx.Response | None:
    """Le champion est charge en tache de fond : laisse quelques secondes au demarrage."""
    response, limit = None, time.monotonic() + seconds
    while time.monotonic() < limit:
        try:
            response = http.get(f"{url}/ready")
            if response.status_code == 200:
                break
        except httpx.HTTPError:
            pass
        time.sleep(1)
    return response


def expect(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def forecast_payload(http: httpx.Client, api: str) -> dict:
    """Vraie demande : 14 jours mesures d'un batiment BDG2 avant son dernier jour disponible."""
    building = http.get(f"{api}/buildings").json()["buildings"][0]
    day = date.fromisoformat(building["last"][:10])
    history = http.get(f"{api}/data/history", params={
        "building_id": building["building_id"], "start_date": str(day - timedelta(days=14)),
        "end_date": str(day - timedelta(days=1))}).json()["data"]  # fmt: skip
    return {"building_id": building["building_id"], "forecast_date": str(day), "history": history}


def checks(http: httpx.Client, url: dict, monitoring: bool, need_model: bool):
    def api_health():
        expect(http.get(f"{url['API']}/health").status_code == 200, "HTTP inattendu")
        return "HTTP 200"

    def champion():
        response = wait_ready(http, url["API"], 60)
        expect(response is not None and response.status_code == 200, "aucun champion charge")
        info = http.get(f"{url['API']}/model/info").json()
        return f"version {info['champion_version']}, {info['algorithm']}, donnees {info['data_origin']}"

    def prediction():
        body = http.post(f"{url['API']}/predict", json=forecast_payload(http, url["API"]))
        expect(body.status_code == 200, f"HTTP {body.status_code} : {body.text[:200]}")
        rows = body.json()["predictions"]
        expect(len(rows) == 24, f"{len(rows)} heures au lieu de 24")
        expect(all(row["q10"] <= row["q50"] <= row["q90"] for row in rows), "quantiles croises")
        return f"24 heures pour {rows[0]['building_id']}, {body.elapsed.total_seconds():.2f} s"

    def no_model():
        expect(http.get(f"{url['API']}/ready").status_code == 503, "/ready devrait repondre 503")
        return "503 explicite sans champion"

    def protected():
        code = http.post(f"{url['API']}/model/reload").status_code
        expect(code in (401, 403), f"rechargement accepte sans jeton (HTTP {code})")
        return f"HTTP {code} sans jeton"

    def simple(target, path):
        def run():
            code = http.get(f"{url[target]}{path}").status_code
            expect(code == 200, f"HTTP {code}")
            return "HTTP 200"

        return run

    def targets():
        for _ in range(45):  # premiere collecte : 15 a 30 s apres le demarrage
            rows = http.get(f"{url['PROMETHEUS']}/api/v1/targets").json()["data"]["activeTargets"]
            down = [row["labels"]["job"] for row in rows if row["health"] != "up"]
            if rows and not down:
                break
            time.sleep(1)
        expect(bool(rows) and not down, f"cibles en echec : {down}")
        return f"{len(rows)} cibles collectees"

    def rules():
        groups = http.get(f"{url['PROMETHEUS']}/api/v1/rules").json()["data"]["groups"]
        count = sum(len(group["rules"]) for group in groups)
        expect(count > 0, "aucune regle")
        return f"{count} alertes chargees"

    yield "API en vie", api_health
    if need_model:
        yield "Champion charge depuis MLflow", champion
        yield "Prevision reelle", prediction
    else:
        yield "Absence de champion signalee", no_model
    yield "Rechargement protege", protected
    yield "Metriques Prometheus", simple("API", "/metrics")
    yield "Streamlit", simple("STREAMLIT", "/_stcore/health")
    yield "MLflow", simple("MLFLOW", "/health")
    if monitoring:
        yield "Prometheus", targets
        yield "Alertes", rules
        yield "Grafana", simple("GRAFANA", "/api/health")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--monitoring", action="store_true", help="controle aussi Prometheus et Grafana")
    parser.add_argument("--allow-no-model", action="store_true", help="registre vide (CI)")
    args = parser.parse_args(argv)
    failed = 0
    with httpx.Client(timeout=60, trust_env=False) as http:
        for name, run in checks(http, addresses(), args.monitoring, not args.allow_no_model):
            try:
                print(f"OK     {name} : {run()}")
            except (httpx.HTTPError, RuntimeError, KeyError, IndexError, ValueError) as error:
                failed += 1
                print(f"ECHEC  {name} : {error or type(error).__name__}")
    print("Tous les controles passent." if not failed else f"{failed} controle(s) en echec.")
    return int(failed > 0)


if __name__ == "__main__":
    sys.exit(main())
