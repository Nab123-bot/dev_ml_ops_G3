"""Seuils actifs : monitoring/config.yaml, variables d'environnement et criteres de params.yaml."""

from __future__ import annotations

import os
from pathlib import Path

import yaml

from monprojet import config

PREFIX = "ENERGYFLOW_THRESHOLD_"
CONFIG_PATH = Path(__file__).with_name("config.yaml")


def monitoring_dir() -> Path:
    return Path(os.getenv("MONITORING_DIR") or config.ROOT / "monitoring_data")


def load_thresholds() -> dict[str, float]:
    values = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))["thresholds"]
    for name in values:
        raw = os.getenv(PREFIX + name.upper())
        if raw:
            try:
                values[name] = float(raw)
            except ValueError as error:
                raise ValueError(f"{PREFIX}{name.upper()} doit etre un nombre : {raw!r}") from error
    # Source unique des criteres d'acceptation : jamais assouplis par une variable d'environnement.
    acceptance = config.PARAMS["acceptance"]
    return {name: float(value) for name, value in {**values, **acceptance}.items()}
