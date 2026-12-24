"""Reentrainement controle sur un registre MLflow temporaire (dvc repro remplace par un entrainement direct)."""

import json
import subprocess

import httpx
import pytest
from test_promotion import GOOD, document_evaluation

from monitoring import retraining
from monprojet.mlops import pipeline, promotion, registry, rollback, tracking


@pytest.fixture
def workspace(monkeypatch, tmp_path, mlflow_store, trained_dir):
    monkeypatch.setenv("MONITORING_DIR", str(tmp_path / "monitoring"))
    monkeypatch.setattr(registry, "CACHE_DIR", tmp_path / "cache")
    return tmp_path


def train(evaluation=GOOD):
    """Remplace `dvc repro register` : cree un run evalue et pose l'alias candidate."""

    def run(*stages):
        if stages == ("register",):
            run_id = tracking.log_training(pipeline.training_sample(), retraining.config.MODELS_DIR)
            document_evaluation(run_id, evaluation)
            registry.register(run_id)

    return run


def events(workspace):
    lines = (workspace / "monitoring/journal/retraining.jsonl").read_text(encoding="utf-8").splitlines()
    return [json.loads(line)["event"] for line in lines]


def champion_version():
    item = registry.alias_version(registry.CHAMPION)
    return int(item.version) if item else None


def test_full_cycle_promotion_reload_and_rollback(workspace):
    reloads = []
    options = {"run_dvc": train(), "test_runner": lambda: True, "reload": lambda v: reloads.append(v) or True}
    assert retraining.retrain(["premier"], promote=True, **options)["outcome"] == "promoted"
    second = retraining.retrain(["derive"], promote=True, **options)
    assert second["outcome"] == "promoted" and second["comparison"]["candidate_not_worse"]
    assert reloads == [1, 2] and champion_version() == 2
    assert events(workspace)[-1] == "promotion"
    assert rollback.rollback(1)["new_champion"] == 1 and champion_version() == 1


def test_candidate_waits_for_approval_by_default(workspace):
    result = retraining.retrain(["derive"], run_dvc=train())
    assert result["outcome"] == "awaiting_approval" and champion_version() is None


@pytest.mark.parametrize("failure", ["criteres", "tests"])
def test_unvalidated_model_is_never_promoted(workspace, failure):
    bad = {**GOOD, "gain_vs_seasonal": 0.01}
    result = retraining.retrain(["derive"], promote=True, run_dvc=train(bad if failure == "criteres" else GOOD),
                                test_runner=lambda: failure != "tests", reload=pytest.fail)  # fmt: skip
    assert result["outcome"] == "rejected" and champion_version() is None


def test_worse_candidate_is_rejected_before_promotion(workspace, monkeypatch):
    retraining.retrain(
        ["premier"], promote=True, run_dvc=train(), test_runner=lambda: True, reload=lambda v: True
    )
    monkeypatch.setattr(retraining, "compare", lambda a, b: {"candidate_not_worse": False})
    result = retraining.retrain(["derive"], promote=True, run_dvc=train(), test_runner=pytest.fail)
    assert result["outcome"] == "rejected" and champion_version() == 1


def test_invalid_data_stop_the_chain(workspace):
    def failing(*stages):
        raise subprocess.CalledProcessError(1, ["dvc", "repro", *stages])

    result = retraining.retrain(["derive"], promote=True, run_dvc=failing)
    assert result == {"outcome": "pipeline_failed", "step": "prepare"} and events(workspace)[-1] == "stopped"


def test_nothing_new_to_train(workspace):
    retraining.retrain(
        ["premier"], promote=True, run_dvc=train(), test_runner=lambda: True, reload=lambda v: True
    )
    result = retraining.retrain(["encore"], promote=True, run_dvc=lambda *stages: None)
    assert result["outcome"] == "no_new_candidate" and champion_version() == 1


def test_triggers_and_plan(workspace, capsys, monkeypatch):
    reports = workspace / "monitoring/reports"
    assert retraining.main([]) == 0 and "Aucun motif" in capsys.readouterr().out
    reports.mkdir(parents=True)
    (reports / "drift_latest.json").write_text(json.dumps({"data_drift": {"detected": True}}))
    (reports / "performance_latest.json").write_text(
        json.dumps({"degraded": True, "coverage_in_range": False})
    )
    assert len(retraining.triggers(reports)) == 3
    monkeypatch.setattr(retraining, "retrain", pytest.fail)
    assert retraining.main([]) == 0 and "Relancer avec --execute" in capsys.readouterr().out
    monkeypatch.setattr(
        retraining, "retrain", lambda reasons, promote: {"outcome": "rejected", "n": len(reasons)}
    )
    assert retraining.main(["--execute", "--reason", "demande"]) == 1


def test_api_reload_checks_the_served_version(workspace, monkeypatch):
    def transport(version, code=200):
        def handler(request):
            assert request.url.path != "/model/reload" or request.headers["X-API-Key"] == "jeton"
            return httpx.Response(code, json={"model_version": version})

        client = httpx.Client(transport=httpx.MockTransport(handler))
        monkeypatch.setattr(retraining.httpx, "post", client.post)
        monkeypatch.setattr(retraining.httpx, "get", client.get)

    monkeypatch.setenv("API_ADMIN_TOKEN", "jeton")
    transport("2")
    assert retraining.reload_api(2) is True
    assert retraining.reload_api(3) is False
    transport("2", code=503)
    assert retraining.reload_api(2) is False

    def down(*args, **kwargs):
        raise httpx.ConnectError("arret")

    monkeypatch.setattr(retraining.httpx, "post", down)
    assert retraining.reload_api(2) is False


def test_same_promotion_mechanism_is_used():
    assert retraining.promotion.promote is promotion.promote
