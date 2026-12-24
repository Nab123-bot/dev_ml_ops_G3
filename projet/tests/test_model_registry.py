import numpy as np
import pytest

from monprojet.data import load_data
from monprojet.mlops import registry, tracking


def test_register_is_versioned_and_idempotent(logged_run, tmp_path):
    first = registry.register(logged_run)
    assert str(first.version) == "1" and registry.CANDIDATE in first.aliases
    assert registry.register(logged_run).version == first.version
    assert first.tags["source_run_id"] == logged_run
    assert list(registry.compare().version) == [first.version]
    bundle = registry.download(1, tmp_path / "download")
    assert (bundle / "model.joblib").exists()


def test_load_specific_version_and_forecast(logged_run, tmp_path):
    registry.register(logged_run)
    loaded = registry.load_model(1, cache_dir=tmp_path / "cache")
    data = load_data()
    day = data.timestamp.max().normalize()
    result = loaded.forecast_day(data[(data.building_id == "B1") & (data.timestamp < day)], day)
    assert len(result) == 24 and np.isfinite(result.prediction).all()
    assert loaded.output_schema == ["prediction", "q10", "q50", "q90"]


def test_no_champion_no_fallback(mlflow_store):
    tracking.client()
    with pytest.raises(LookupError):
        registry.load_model()
    with pytest.raises(ValueError):
        registry.get_version(99)
