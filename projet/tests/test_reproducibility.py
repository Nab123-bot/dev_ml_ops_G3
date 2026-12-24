"""dvc repro de bout en bout sur donnees synthetiques, dans un dossier temporaire."""
import copy
import json
import sys
import tempfile
from pathlib import Path

import pandas as pd
import pytest
import yaml
from mlops_fixtures import isolated_project, remove_tree

from monprojet import config
from scripts.validate_pipeline import missing_outputs, validate_params


def test_params():
    assert validate_params(config.PARAMS) == []
    assert config.SEED == config.PARAMS["project"]["seed"]
    bad = copy.deepcopy(config.PARAMS)
    bad["split"]["validation_size"] = 0.9
    del bad["acceptance"]
    assert len(validate_params(bad)) == 2


def test_missing_outputs_detected(tmp_path):
    (tmp_path / "dvc.yaml").write_text("stages:\n  a:\n    cmd: x\n    outs: [data.csv]\n")
    assert missing_outputs(tmp_path) == ["data.csv"]


@pytest.fixture
def short_tmp():
    """tmp_path est trop long pour le cache DVC sous Windows (limite de 260 caracteres)."""
    path = Path(tempfile.mkdtemp(prefix="ef"))
    yield path
    remove_tree(path)


def test_dvc_pipeline_end_to_end(short_tmp):
    project, run = isolated_project(short_tmp)
    dvc = (sys.executable, "-m", "dvc")
    run(*dvc, "repro")
    assert missing_outputs(project) == []
    first = json.loads((project / "reports/evaluation.json").read_text())
    assert "didn't change" in run(*dvc, "repro", "train")  # cache reutilise
    assert "up to date" in run(*dvc, "status")

    run(*dvc, "repro", "--force", "--single-item", "train")
    run(*dvc, "repro", "--force", "--single-item", "evaluate")
    second = json.loads((project / "reports/evaluation.json").read_text())
    for part in ("validation", "test"):
        assert second[part]["mae"] == pytest.approx(first[part]["mae"], rel=1e-6)

    features = pd.read_parquet(project / "data/processed/features.parquet")
    one = features[features.building_id == "Synth_A"].set_index("timestamp")
    moment = one.index[200]
    assert one.lag_24[moment] == one.meter_reading[moment - pd.Timedelta(hours=24)]  # pas de fuite

    # hyperparametre modifie : train relance, preparation inchangee
    params = yaml.safe_load((project / "params.yaml").read_text())
    params["training"]["tuning_iterations"] += 1
    (project / "params.yaml").write_text(yaml.safe_dump(params))
    status = json.loads(run(*dvc, "status", "--json"))
    assert "train" in status and "prepare" not in status

    # donnees modifiees : les etapes dependantes sont signalees
    path = project / "data/raw/electricity_cleaned.csv"
    path.write_text(path.read_text().replace("2017-01-01 05", "2017-01-01 04", 1))
    status = json.loads(run(*dvc, "status", "--json"))
    assert {"validate", "prepare"} <= status.keys()

    # push puis pull sur un remote local temporaire
    run(*dvc, "checkout", "--force")
    run(*dvc, "remote", "add", "-d", "--local", "test", str(short_tmp / "remote"))
    run(*dvc, "push")
    model = project / "models/model.joblib"
    content = model.read_bytes()
    model.unlink()
    remove_tree(project / ".dvc/cache")
    run(*dvc, "pull", "train")
    assert model.read_bytes() == content
