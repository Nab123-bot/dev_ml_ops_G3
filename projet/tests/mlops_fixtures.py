"""Donnees SYNTHETIQUES au format BDG2 et projet temporaire isole."""
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from monprojet import config

BUILDINGS = ["Synth_A", "Synth_B"]


def write_raw(directory: Path, days: int = 30) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(0)
    time = pd.date_range("2017-01-01", periods=24 * days, freq="h")
    wave = np.sin(np.arange(len(time)) * 2 * np.pi / 24)
    electricity = pd.DataFrame({"timestamp": time})
    for rank, name in enumerate(BUILDINGS, 1):
        electricity[name] = 50 * rank + 10 * wave + rng.normal(0, 2, len(time))
    electricity.to_csv(directory / "electricity_cleaned.csv", index=False)
    # Colonne de remplissage : download_data ignore les fichiers de plus de 1024 octets.
    pd.DataFrame({"building_id": BUILDINGS, "site_id": "Synth", "primaryspaceusage": "Office",
                  "sqm": [1000, 2000], "yearbuilt": 2000, "numberoffloors": 2,
                  "note": "synthetique " * 60}).to_csv(directory / "metadata.csv", index=False)
    pd.DataFrame({"timestamp": time, "site_id": "Synth", "airTemperature": 15 + 5 * wave,
                  "dewTemperature": 5.0, "seaLvlPressure": 1013.0, "windDirection": 180.0,
                  "windSpeed": 3.0, "precipDepth1HR": 0.0, "cloudCoverage": 2.0}
                 ).to_csv(directory / "weather.csv", index=False)


def remove_tree(path: Path) -> None:
    """DVC met son cache en lecture seule ; Windows refuse alors de supprimer les fichiers."""
    def make_writable(function, name, _):
        os.chmod(name, stat.S_IWRITE | stat.S_IREAD)
        function(name)
    shutil.rmtree(path, onexc=make_writable)


def isolated_project(tmp: Path):
    """Copie le code dans tmp avec Git, DVC et un MLflow SQLite propres."""
    project = tmp / "projet"
    ignore = shutil.ignore_patterns("__pycache__", "data", "models", "mlflow_data", "*.dvc", "reports",
                                    "artifacts", "docker-output", ".venv", "dvc.lock", ".gitignore",
                                    ".git", ".dvc", ".dvcignore")
    shutil.copytree(config.ROOT, project, ignore=ignore)
    write_raw(project / "data" / "raw")
    env = {**os.environ, "MLFLOW_TRACKING_URI": f"sqlite:///{(tmp / 'mlflow.db').as_posix()}",
           "MLFLOW_ARTIFACT_ROOT": (tmp / "artifacts").as_uri(), "DVC_NO_ANALYTICS": "1",
           "PATH": str(Path(sys.executable).parent) + os.pathsep + os.environ["PATH"],
           "PYTHONPATH": str(project)}
    for name in ("BDG2_BUILDINGS", "BDG2_BUILDING_LIMIT", "BDG2_CHUNK_SIZE",
                 "MLFLOW_EXPERIMENT_NAME", "MLFLOW_MODEL_NAME"):
        env.pop(name, None)

    def run(*args):
        done = subprocess.run(args, cwd=project, env=env, capture_output=True, text=True)
        assert done.returncode == 0, f"{args}\n{done.stdout[-3000:]}\n{done.stderr[-5000:]}"
        return done.stdout

    run("git", "init", "-q")
    run(sys.executable, "-m", "dvc", "init", "-q")
    return project, run
