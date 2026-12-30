import mlflow
import pytest

from monprojet.mlops import promotion, registry, tracking, validation

LIMITS = {"min_gain_vs_seasonal": 0.10, "coverage_min": 0.75, "coverage_max": 0.85}
GOOD = {"gain_vs_seasonal": 0.2, "coverage": 0.8, "quantile_crossings": 0}


def document_evaluation(run_id, block):
    """Evaluation FICTIVE, uniquement pour exercer les regles de decision."""
    sha = tracking.client().get_run(run_id).data.tags["data_sha256"]
    with mlflow.start_run(run_id=run_id):
        mlflow.log_dict({"data_sha256": sha, "validation": block, "test": block},
                        "evaluation/evaluation.json")


@pytest.mark.parametrize("change", [{"gain_vs_seasonal": 0.05}, {"coverage": 0.6},
                                    {"gain_vs_seasonal": None}, {"quantile_crossings": 1}])
def test_thresholds_reject(change):
    block = {**GOOD, **change}
    assert not all(validation.check_performance({"validation": block, "test": block}, LIMITS).values())


def test_promotion_then_invalid_candidate_keeps_champion(logged_run, trained_dir):
    from monprojet.mlops import pipeline
    document_evaluation(logged_run, GOOD)
    registry.register(logged_run)
    decision = promotion.promote(test_runner=lambda: True)
    assert decision["accepted"], decision
    assert registry.alias_version("champion").tags["source_run_id"] == logged_run

    bad = tracking.log_training(pipeline.training_sample(), trained_dir)
    document_evaluation(bad, {**GOOD, "gain_vs_seasonal": 0.01})
    registry.register(bad)
    assert not promotion.promote(test_runner=lambda: True)["accepted"]
    assert str(registry.alias_version("champion").version) == "1"
    assert str(registry.alias_version("candidate").version) == "2"


def test_failed_tests_block_promotion(logged_run):
    document_evaluation(logged_run, GOOD)
    registry.register(logged_run)
    decision = promotion.promote(test_runner=lambda: False)
    assert not decision["accepted"] and not decision["checks"]["tests_passed"]
    assert registry.alias_version("champion") is None


def test_missing_evaluation_blocks_promotion(logged_run):
    registry.register(logged_run)
    decision = promotion.promote(test_runner=lambda: True)
    assert not decision["checks"]["evaluation_documented"] and not decision["accepted"]
