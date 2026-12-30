"""Etapes DVC, promotion et rollback executes dans le processus, sur donnees SYNTHETIQUES.

test_reproducibility.py execute les memes etapes par `dvc repro`, donc dans des sous-processus que la
couverture ne mesure pas. Ici, chaque etape est appelee directement et son resultat controle.
"""

import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from mlops_fixtures import BUILDINGS, write_raw
from test_promotion import GOOD, document_evaluation

from monitoring import container_exporter
from monprojet import config, data, eda, features, ingestion, models
from monprojet.mlops import pipeline, promotion, registry, rollback, tracking


@pytest.fixture
def project(tmp_path, monkeypatch, mlflow_store):
    """Dossiers du projet rediriges vers un dossier temporaire contenant 40 jours synthetiques."""
    root = tmp_path / "projet"
    paths = {"ROOT": root, "RAW_DATA_DIR": root / "raw", "INTERIM_DATA_DIR": root / "interim",
             "PROCESSED_DATA_DIR": root / "processed", "MODELS_DIR": root / "models",
             "DATA_PATH": root / "processed" / "energy_hourly.parquet"}  # fmt: skip
    for name, path in paths.items():
        monkeypatch.setattr(config, name, path)
    write_raw(config.RAW_DATA_DIR, days=40)
    return root


def test_every_stage_produces_its_output(project, capsys):
    from scripts import prepare_data

    pipeline.main(["validate"])
    raw = json.loads((project / "reports" / "raw_validation.json").read_text(encoding="utf-8"))
    assert raw["data_origin"] == tracking.OTHER_DATA  # jamais presente comme BDG2
    assert (
        raw["electricity_cleaned.csv"] | {"rows": 960, "invalid_timestamps": 0}
        == raw["electricity_cleaned.csv"]
    )

    prepare_data.main()
    pipeline.main(["features"])
    pipeline.check_features()
    eda.analyze()
    assert (project / "artifacts" / "figures" / "seasonality.png").stat().st_size > 0

    pipeline.main(["train"])
    pipeline.main(["evaluate"])
    pipeline.main(["register"])
    summary = json.loads((project / "reports" / "evaluation.json").read_text(encoding="utf-8"))
    saved = pd.read_parquet(config.MODELS_DIR / "predictions_test.parquet")
    assert summary["test"]["mae"] == pytest.approx((saved.actual - saved.prediction).abs().mean())
    assert summary["test"]["coverage"] == pytest.approx(saved.actual.between(saved.q10, saved.q90).mean())
    assert (project / "artifacts" / "figures" / "quantiles.png").exists()
    forecasts = pd.read_parquet(config.MODELS_DIR / "forecast_daily.parquet")
    assert forecasts.groupby(["building_id", forecasts.timestamp.dt.date]).size().eq(24).all()

    decision = json.loads((project / "reports" / "decision.json").read_text(encoding="utf-8"))
    run = tracking.client().get_run(decision["run_id"])
    assert run.data.metrics["test_gain_vs_seasonal"] == pytest.approx(summary["test"]["gain_vs_seasonal"])
    assert registry.alias_version(registry.CANDIDATE).version == decision["version"]
    assert registry.alias_version(registry.CHAMPION) is None  # aucune promotion automatique


def test_features_differing_from_saved_ones_stop_training(project):
    from scripts import prepare_data

    prepare_data.main()
    pipeline.main(["features"])
    path = config.PROCESSED_DATA_DIR / "features.parquet"
    frame = pd.read_parquet(path)
    frame.loc[200, "lag_24"] += 1
    frame.to_parquet(path, index=False)
    with pytest.raises(AssertionError):
        pipeline.check_features()


@pytest.mark.parametrize("change, error", [("missing", FileNotFoundError), ("column", ValueError)])
def test_invalid_sources_are_refused(project, change, error):
    weather = config.RAW_DATA_DIR / "weather.csv"
    if change == "missing":
        weather.unlink()
    else:
        pd.read_csv(weather).drop(columns="site_id").to_csv(weather, index=False)
    with pytest.raises(error, match="weather.csv"):
        pipeline.validate_raw()


def test_promotion_and_rollback_commands(logged_run, trained_dir, monkeypatch, capsys):
    commands = []

    def fake_run(command, **_):
        commands.append(command[1:3])
        return SimpleNamespace(returncode=0)

    # Seul le lancement imbrique de pytest est remplace : le reste de la promotion est reel.
    monkeypatch.setattr(promotion, "subprocess", SimpleNamespace(run=fake_run))
    second = tracking.log_training(pipeline.training_sample(), trained_dir)
    for run_id in (logged_run, second):
        document_evaluation(run_id, GOOD)
        registry.register(run_id)
        assert promotion.main([]) == 0
    assert commands == [["-m", "pytest"]] * 2  # les tests du projet conditionnent chaque promotion
    assert rollback.main(["--version", "1"]) == 0
    assert registry.alias_version(registry.CHAMPION).version in (1, "1")
    capsys.readouterr()
    assert rollback.main(["--list"]) == 0
    assert "version" in capsys.readouterr().out

    third = tracking.log_training(pipeline.training_sample(), trained_dir)
    document_evaluation(third, {**GOOD, "coverage": 0.5})
    registry.register(third)
    assert promotion.main([]) == 1
    assert registry.alias_version(registry.CHAMPION).version in (1, "1")


def test_promotion_without_candidate(mlflow_store):
    with pytest.raises(LookupError):
        promotion.promote(test_runner=lambda: True)


def hours(count: int, step: str = "h") -> pd.DataFrame:
    return pd.DataFrame({"timestamp": pd.date_range("2017-01-01", periods=count, freq=step),
                         "building_id": "B1", config.TARGET: np.arange(count, dtype=float)})  # fmt: skip


def test_loading_rejects_unusable_files(tmp_path):
    frame = hours(3)
    frame.loc[1, config.TARGET] = None
    frame.to_csv(tmp_path / "ok.csv", index=False)
    assert len(data.load_data(tmp_path / "ok.csv")) == 2  # une cible absente n'est jamais imputee
    with pytest.raises(FileNotFoundError):
        data.load_data(tmp_path / "absent.csv")
    (tmp_path / "notes.txt").write_text("x")
    with pytest.raises(ValueError, match="Format"):
        data.load_data(tmp_path / "notes.txt")
    frame.drop(columns=config.TARGET).to_csv(tmp_path / "sans_cible.csv", index=False)
    with pytest.raises(ValueError, match="cible"):
        data.load_data(tmp_path / "sans_cible.csv")


@pytest.mark.parametrize("splitter", [data.split, data.temporal_three_way_split])
def test_splits_reject_bad_dates(splitter):
    with pytest.raises(ValueError, match="TIME_COLUMN"):
        splitter(hours(10).drop(columns="timestamp"))
    broken = hours(10).astype({"timestamp": str})
    broken.loc[2, "timestamp"] = "pas une date"
    with pytest.raises(ValueError, match="invalides"):
        splitter(broken)


def test_split_modes(monkeypatch):
    with pytest.raises(ValueError, match="quatre jours"):
        data.temporal_three_way_split(hours(24))
    with pytest.raises(ValueError, match="TEST_SIZE"):
        monkeypatch.setattr(config, "TEST_SIZE", 10)
        data.split(hours(10))
    monkeypatch.setattr(config, "TEST_SIZE", 0.2)
    monkeypatch.setattr(config, "SPLIT", "random")
    assert [len(part) for part in data.split(hours(10))] == [8, 2, 8, 2]
    monkeypatch.setattr(config, "SPLIT", "autre")
    with pytest.raises(ValueError, match="SPLIT"):
        data.split(hours(10))


@pytest.mark.parametrize("step, expected", [("h", "hourly"), ("D", "daily"), ("7D", "other")])
def test_frequency(step, expected):
    assert features.infer_frequency(hours(5, step)) == expected


def test_features_need_valid_dates(capsys):
    assert features.infer_frequency(hours(1)) == "unknown"
    with pytest.raises(ValueError, match="absente"):
        features.build_features(hours(5).drop(columns="timestamp"))
    broken = hours(5).astype({"timestamp": str})
    broken.loc[2, "timestamp"] = "pas une date"
    with pytest.raises(ValueError, match="invalides"):
        features.build_features(broken)
    features.main()
    assert "Buildings: 2" in capsys.readouterr().out


def test_ingestion_errors_and_selection(tmp_path):
    write_raw(tmp_path, days=1)
    source = tmp_path / "electricity_cleaned.csv"
    assert ingestion.select_buildings(source, limit=1) == BUILDINGS[:1]
    assert ingestion.select_buildings(source, BUILDINGS[1:]) == BUILDINGS[1:]
    with pytest.raises(ValueError, match="absents"):
        ingestion.select_buildings(source, ["Inconnu"])
    with pytest.raises(FileNotFoundError):
        ingestion.read_table(tmp_path / "absent.csv")
    with pytest.raises(ValueError, match="obligatoires"):
        ingestion.read_table(source, ["site_id"])
    (tmp_path / "a.xlsx").write_text("x")
    with pytest.raises(ValueError, match="Format"):
        ingestion.read_table(tmp_path / "a.xlsx")


def test_model_candidates_follow_the_task(monkeypatch):
    monkeypatch.setattr(config, "TASK", "classification")
    assert "random_forest" in models.candidates()
    monkeypatch.setattr(config, "TASK", "autre")
    with pytest.raises(ValueError):
        models.candidates()


@pytest.mark.skipif(sys.platform == "win32", reason="socket Unix : l'exporter tourne sous Linux")
def test_exporter_reads_the_docker_socket(tmp_path, monkeypatch):
    """Vrai echange HTTP sur un socket Unix, avec un faux serveur Docker."""
    from socketserver import ThreadingUnixStreamServer

    class Docker(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            found = self.path == "/containers/json"
            self.send_response(200 if found else 404)
            self.end_headers()
            self.wfile.write(b'[{"Id": "abc"}]')

        def log_message(self, *_):
            pass

    path = os.path.relpath(tmp_path / "docker.sock")  # un chemin de socket est limite a 108 caracteres
    with ThreadingUnixStreamServer(path, Docker) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        monkeypatch.setenv("DOCKER_SOCKET", path)
        assert container_exporter.docker_get("/containers/json") == [{"Id": "abc"}]
        with pytest.raises(OSError, match="404"):
            container_exporter.docker_get("/absent")
        server.shutdown()
