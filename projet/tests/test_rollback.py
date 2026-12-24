import pytest
from test_promotion import GOOD, document_evaluation

from monprojet.mlops import pipeline, promotion, registry, rollback, tracking


def test_rollback(logged_run, trained_dir, tmp_path):
    runs = [logged_run, tracking.log_training(pipeline.training_sample(), trained_dir)]
    for run_id in runs:
        document_evaluation(run_id, GOOD)
        registry.register(run_id)
        assert promotion.promote(test_runner=lambda: True)["accepted"]
    assert registry.load_model(cache_dir=tmp_path / "c").version == 2
    decision = rollback.rollback(1)
    assert decision["previous_champion"] == 2 and decision["new_champion"] == 1
    assert registry.load_model(cache_dir=tmp_path / "c").version == 1
    tags = tracking.client().get_registered_model(tracking.model_name()).tags
    assert any('"rollback"' in value for value in tags.values())


def test_rollback_refuses_unknown_or_unapproved(logged_run):
    registry.register(logged_run)
    with pytest.raises(ValueError, match="introuvable"):
        rollback.rollback(9)
    with pytest.raises(ValueError, match="approuvee"):
        rollback.rollback(1)
