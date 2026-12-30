"""Mesure les performances de la pile Docker locale et ecrit reports/benchmark.json.

python scripts/benchmark.py [--requests 60] [--concurrency 4] [--restart]

Reserve a la pile locale du projet. --restart redemarre l'API pour mesurer son demarrage.
"""

import argparse
import json
import platform
import statistics
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.smoke_test import ROOT, addresses, forecast_payload, wait_ready

IMAGES = (
    "energyflow-api:1.0.0",
    "energyflow-frontend:1.0.0",
    "energyflow-mlflow:3.19.0",
    "energyflow-ml:py312",
)


def docker(*args: str) -> str:
    return subprocess.run(
        ["docker", *args], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.strip()


def percentile(values: list[float], share: float) -> float:
    ordered = sorted(values)
    return ordered[min(round(share * (len(ordered) - 1)), len(ordered) - 1)]


def summary(seconds: list[float]) -> dict:
    return {"mean_s": round(statistics.mean(seconds), 4), "p50_s": round(percentile(seconds, 0.5), 4),
            "p95_s": round(percentile(seconds, 0.95), 4), "max_s": round(max(seconds), 4)}  # fmt: skip


def container_usage() -> dict:
    lines = docker("stats", "--no-stream", "--format", "{{json .}}").splitlines()
    rows = [json.loads(line) for line in lines]
    return {row["Name"]: {"cpu": row["CPUPerc"], "memory": row["MemUsage"].split(" / ")[0]}
            for row in rows if row["Name"].startswith("energyflow-")}  # fmt: skip


def measure_restart(http: httpx.Client, api: str) -> dict:
    start = time.perf_counter()
    docker("compose", "restart", "api")
    healthy = None
    while time.perf_counter() - start < 120:
        try:
            if healthy is None and http.get(f"{api}/health").status_code == 200:
                healthy = time.perf_counter() - start
            if healthy is not None and http.get(f"{api}/ready").status_code == 200:
                return {"health_s": round(healthy, 2), "ready_s": round(time.perf_counter() - start, 2)}
        except httpx.HTTPError:
            pass
        time.sleep(0.2)
    raise RuntimeError("API non prete apres 120 s")


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--requests", type=int, default=60)
    parser.add_argument("--concurrency", type=int, default=4)
    parser.add_argument("--restart", action="store_true")
    args = parser.parse_args()
    api = addresses()["API"]
    result: dict = {"at": datetime.now(UTC).isoformat(timespec="seconds"), "system": platform.platform(),
                    "docker": docker("version", "--format", "{{.Server.Version}}"),
                    "cpus": docker("info", "--format", "{{.NCPU}}"),
                    "memory_gb": round(int(docker("info", "--format", "{{.MemTotal}}")) / 1e9, 1)}  # fmt: skip
    with httpx.Client(timeout=120, trust_env=False) as http:
        if args.restart:
            result["restart"] = measure_restart(http, api)
        ready = wait_ready(http, api, 60)
        if ready is None or ready.status_code != 200:
            raise SystemExit("Aucun champion charge : mesure impossible.")
        text = http.get(f"{api}/metrics").text
        line = next(row for row in text.splitlines() if row.startswith("energyflow_model_load_seconds "))
        result["model_load_s"] = round(float(line.split()[1]), 2)
        result["idle"] = container_usage()
        payload = forecast_payload(http, api)

        def one(_=None) -> float:
            start = time.perf_counter()
            http.post(f"{api}/predict", json=payload).raise_for_status()
            return time.perf_counter() - start

        one()  # la premiere prevision charge les bibliotheques : mesuree a part
        result["sequential"] = {"requests": args.requests, **summary([one() for _ in range(args.requests)])}
        peak: list[dict] = []
        watcher = threading.Thread(target=lambda: peak.append(container_usage()))
        start = time.perf_counter()
        with ThreadPoolExecutor(args.concurrency) as pool:
            watcher.start()
            timings = list(pool.map(one, range(args.requests)))
        elapsed = time.perf_counter() - start
        watcher.join()
        result["concurrent"] = {"requests": args.requests, "clients": args.concurrency, **summary(timings),
                                "forecasts_per_s": round(args.requests / elapsed, 2)}  # fmt: skip
        result["under_load"] = peak[0]
        size = 20
        start = time.perf_counter()
        http.post(f"{api}/predict/batch", json={"requests": [payload] * size}).raise_for_status()
        result["batch"] = {"size": size, "seconds": round(time.perf_counter() - start, 2)}
    result["image_mb"] = {}
    for name in IMAGES:
        try:
            result["image_mb"][name] = round(
                int(docker("image", "inspect", name, "--format", "{{.Size}}")) / 1e6
            )
        except subprocess.CalledProcessError:
            result["image_mb"][name] = None
    path = ROOT / "reports" / "benchmark.json"
    path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
