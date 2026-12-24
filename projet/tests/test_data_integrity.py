"""Integrite des sources, origine des donnees et dependances du pipeline."""
import hashlib
import json

import pytest
import requests
import yaml
from mlops_fixtures import write_raw

from monprojet import config
from monprojet.mlops import pipeline, registry, tracking
from scripts import download_data


class Response:
    content = b"contenu"

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def raise_for_status(self):
        pass

    def iter_content(self, _):
        yield self.content


def test_download_checks_sha256(tmp_path, monkeypatch):
    monkeypatch.setattr(download_data.requests, "get", lambda *_, **__: Response())
    target = tmp_path / "source.csv"
    with pytest.raises(RuntimeError, match="SHA-256"):
        download_data.download("https://exemple.invalid/a", target, "0" * 64)
    assert not target.exists()
    download_data.download("https://exemple.invalid/a", target, hashlib.sha256(b"contenu").hexdigest())
    assert target.read_bytes() == b"contenu"


def test_network_failure_explains_manual_acquisition(tmp_path, monkeypatch):
    def fail(*_, **__):
        raise requests.ConnectionError("Name or service not known")
    monkeypatch.setattr(download_data.requests, "get", fail)
    with pytest.raises(RuntimeError, match="enregistrer le fichier sous"):
        download_data.download("https://exemple.invalid/a", tmp_path / "source.csv")


def test_only_official_files_are_labelled_bdg2(tmp_path, monkeypatch):
    write_raw(tmp_path / "raw", days=2)
    monkeypatch.setattr(config, "ROOT", tmp_path)
    monkeypatch.setattr(config, "RAW_DATA_DIR", tmp_path / "raw")
    monkeypatch.setattr(config, "DATA_PATH", config.PROCESSED_DATA_DIR / "energy_hourly.parquet")
    assert tracking.data_origin() == tracking.OTHER_DATA  # aucun rapport
    pipeline.validate_raw()
    assert tracking.data_origin() == tracking.OTHER_DATA
    monkeypatch.setattr(config, "BDG2_SHA256", {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in (tmp_path / "raw").iterdir()})
    pipeline.validate_raw()
    assert tracking.data_origin() == tracking.REAL_DATA
    assert json.loads((tmp_path / "reports/raw_validation.json").read_text())["data_origin"] == "BDG2"


def test_synthetic_run_is_tagged(logged_run):
    assert registry.register(logged_run).tags["data_origin"] == tracking.OTHER_DATA


def test_pipeline_dependencies():
    stages = yaml.safe_load((config.ROOT / "dvc.yaml").read_text(encoding="utf-8"))["stages"]
    assert list(stages) == ["ingest", "validate", "prepare", "features", "train", "evaluate", "register"]
    for name, stage in stages.items():
        assert "monprojet/config.py" in stage["deps"], name
        if "mlops.pipeline" in stage["cmd"]:
            assert "monprojet/mlops/pipeline.py" in stage["deps"], name
        if name in ("train", "evaluate", "register"):
            assert "mlflow" in stage["params"] and "monprojet/mlops/tracking.py" in stage["deps"], name
    outputs = [item if isinstance(item, str) else next(iter(item))
               for stage in stages.values() for item in stage.get("outs", []) + stage.get("metrics", [])]
    assert len(outputs) == len(set(outputs))
