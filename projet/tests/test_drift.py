"""Derive (donnees, predictions, concept) et performance sur valeurs reelles."""

import json
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from monitoring.drift import detector, performance, report
from monitoring.settings import load_thresholds

LIMITS = load_thresholds()


def sample(rows=2000, seed=0, shift=0.0, missing=0.0, category="Office"):
    rng = np.random.default_rng(seed)
    temperature = rng.normal(15 + shift, 5, rows)
    temperature[: int(rows * missing)] = np.nan
    return pd.DataFrame({
        "air_temperature": temperature, "meter_reading": rng.gamma(5, 10, rows) + 3 * shift,
        "lag_24": rng.gamma(5, 10, rows) + 3 * shift, "primaryspaceusage": category,
    })  # fmt: skip


def test_same_distribution_is_not_a_drift():
    result = detector.data_drift(sample(seed=1), sample(seed=2), LIMITS)
    assert result["detected"] is False and result["drifted_share"] == 0


def test_shift_missing_values_and_new_category_are_detected():
    result = detector.data_drift(sample(), sample(seed=2, shift=10), LIMITS)
    assert result["detected"] is True and "air_temperature" in result["drifted_features"]
    row = detector.compare_feature("air_temperature", sample().air_temperature,
                                   sample(seed=2, missing=0.2).air_temperature, LIMITS)  # fmt: skip
    assert row["reasons"] == ["valeurs manquantes"]
    row = detector.compare_feature("primaryspaceusage", sample().primaryspaceusage,
                                   sample(category="Hopital").primaryspaceusage, LIMITS)  # fmt: skip
    assert row["new_categories"] == ["Hopital"] and row["drifted"]


def test_too_few_values_are_not_judged():
    result = detector.data_drift(sample(), sample(rows=5), LIMITS)
    assert result["detected"] is None and result["status"] == "non evaluable"


def test_small_samples_rarely_create_false_drifts():
    rng = np.random.default_rng(3)
    pairs = [(pd.Series(rng.normal(size=30)), pd.Series(rng.normal(size=30))) for _ in range(200)]
    false_alarms = sum(detector.compare_feature("x", a, b, LIMITS)["drifted"] for a, b in pairs)
    assert false_alarms <= 0.06 * len(pairs)  # risque vise : 5 %


def test_constant_feature_has_a_finite_psi():
    constant = np.zeros(100)
    assert detector.numeric_psi(constant, constant) == pytest.approx(0)
    assert np.isfinite(detector.numeric_psi(constant, constant + 1))


def observations(days=30, buildings=("A", "B")):
    times = pd.date_range("2017-01-01", periods=24 * days, freq="h")
    rng = np.random.default_rng(0)
    parts = [pd.DataFrame({"timestamp": times, "building_id": name,
                           "meter_reading": 100 + 20 * np.sin(np.arange(len(times)) * 2 * np.pi / 24)
                           + rng.normal(0, 3, len(times))}) for name in buildings]  # fmt: skip
    return pd.concat(parts, ignore_index=True)


def predictions(actual, error=1.0, half_width=2.0, version="1"):
    rng = np.random.default_rng(1)
    center = actual.meter_reading + rng.normal(0, error, len(actual))
    return pd.DataFrame({"logged_at": "2017-02-01T00:00:00+00:00", "building_id": actual.building_id,
                         "timestamp": actual.timestamp, "model_version": version, "prediction": center,
                         "q10": center - half_width, "q50": center, "q90": center + half_width})  # fmt: skip


def last_days(frame, days=14):
    return frame[frame.timestamp >= frame.timestamp.max() - pd.Timedelta(days=days)]


def test_matching_requires_same_building_and_same_hour():
    actual = observations(days=2)
    predicted = predictions(actual)
    predicted.loc[predicted.building_id == "B", "building_id"] = "C"
    assert set(performance.match(predicted, actual).building_id) == {"A"}
    predicted["timestamp"] += pd.Timedelta(minutes=30)
    assert performance.match(predicted, actual).empty
    with pytest.raises(ValueError, match="Plusieurs mesures"):
        performance.match(predicted, pd.concat([actual, actual]))


def test_no_error_is_computed_without_real_value():
    actual = observations(days=2)
    result = performance.evaluate(predictions(actual), actual.assign(meter_reading=np.nan), LIMITS, 5.0)
    assert result["metrics"] == {} and result["degraded"] is None and result["matched_hours"] == 0


def test_metrics_match_a_manual_computation():
    actual = observations()
    recent = last_days(actual)
    predicted = predictions(recent)
    values = performance.evaluate(predicted, actual, LIMITS, 5.0)["metrics"]
    y, p = recent.meter_reading.to_numpy(), predicted.prediction.to_numpy()
    assert values["mae"] == pytest.approx(np.abs(y - p).mean())
    assert values["rmse"] == pytest.approx(np.sqrt(((y - p) ** 2).mean()))
    assert values["r2"] == pytest.approx(1 - ((y - p) ** 2).sum() / ((y - y.mean()) ** 2).sum())
    assert values["coverage"] == pytest.approx((np.abs(y - p) <= 2).mean())
    assert values["mean_interval_width"] == pytest.approx(4)
    assert values["pinball_q50"] == pytest.approx(np.abs(y - p).mean() / 2)
    assert values["quantile_crossing_rate"] == 0


def test_good_model_is_not_degraded_even_under_data_drift():
    actual = observations()
    result = performance.evaluate(predictions(last_days(actual)), actual, LIMITS, 1.0)
    assert result["degraded"] is False
    assert performance.concept_drift(result, True)["detected"] is False  # derive != baisse de performance


def test_bad_model_is_degraded_and_coverage_flagged():
    actual = observations()
    result = performance.evaluate(predictions(last_days(actual), error=30), actual, LIMITS, 1.0)
    assert result["degraded"] is True and result["coverage_in_range"] is False
    assert performance.concept_drift(result, False)["status"] == "probable"
    assert performance.concept_drift(result, True)["status"] == "indeterminee"


def test_short_evidence_stays_provisional():
    actual = observations()
    result = performance.evaluate(predictions(last_days(actual, 1), error=30), actual, LIMITS, 1.0)
    assert result["degraded"] is None and "provisoire" in result["status"]
    assert performance.concept_drift(result, False)["detected"] is None


def test_crossed_quantiles_are_counted():
    actual = observations()
    predicted = predictions(last_days(actual))
    predicted.loc[predicted.index[:10], "q10"] = 1e6
    result = performance.evaluate(predicted, actual, LIMITS, 1.0)
    assert result["metrics"]["quantile_crossing_rate"] == pytest.approx(10 / len(predicted))
    assert result["checks"]["no_crossing"] is False


def test_prediction_log_ignores_truncated_lines_and_keeps_the_latest(tmp_path):
    line = {"logged_at": "1", "building_id": "A", "timestamp": "2017-01-01T00:00:00", "model_version": "1",
            "prediction": 1, "q10": 0, "q50": 1, "q90": 2}  # fmt: skip
    text = json.dumps(line) + "\n" + json.dumps({**line, "logged_at": "2", "prediction": 9}) + '\n{"logged'
    (tmp_path / "a.jsonl").write_text(text)
    frame = performance.load_predictions(tmp_path)
    assert len(frame) == 1 and frame.prediction.iloc[0] == 9
    assert performance.load_predictions(tmp_path / "absent").empty


@pytest.fixture
def champion():
    """Modele minimal : prevoit la consommation de la veille."""
    model = SimpleNamespace(predict=lambda X: X["last_known"].fillna(100).to_numpy())
    return SimpleNamespace(version=1, model=model, input_schema={"features": ["last_known", "lag_24"]},
                           metrics={"test_mae": 5.0})  # fmt: skip


def build(champion, actual, predicted, start="2017-01-20", **options):
    window = (pd.Timestamp("2017-01-15"), pd.Timestamp("2017-01-19 23:00"))
    return report.build_reports(champion, actual, predicted, LIMITS, pd.Timestamp("2017-01-14 23:00"), window,
                                pd.Timestamp(start), **options)  # fmt: skip


def test_reports_are_written_and_reference_precedes_current(champion, tmp_path):
    actual = observations()
    drift, result = build(champion, actual, predictions(actual))
    assert drift["reference"]["end"] < drift["current"]["start"]
    assert drift["prediction_drift"]["source"] == "journal de l'API"
    assert result["matched_hours"] == 2 * 24 * 11 and result["reference_mae"] > 0
    path = report.save(drift, result, tmp_path)
    assert "Data Drift" in path.read_text(encoding="utf-8")
    assert json.loads((tmp_path / "drift_latest.json").read_text())["model_version"] == 1
    assert not list(tmp_path.glob("*.tmp"))


def test_reports_without_logged_predictions(champion):
    actual = observations()
    drift, result = build(champion, actual, predictions(actual).iloc[:0], end=pd.Timestamp("2017-01-25"))
    assert drift["prediction_drift"]["source"] == "champion applique aux observations"
    assert drift["concept_drift"]["status"] == "non evaluable" and result["metrics"] == {}


def test_empty_period_and_unknown_building(champion):
    actual = observations()
    with pytest.raises(ValueError, match="Aucune observation"):
        build(champion, actual, predictions(actual), start="2030-01-01")
    late = actual[(actual.building_id == "A") | (actual.timestamp >= "2017-01-20")]
    drift, _ = build(champion, late, predictions(late))
    assert "B" in drift["notes"][0]


def test_command_line(champion, monkeypatch, tmp_path):
    actual = observations()
    champion.directory = tmp_path
    split = [{"end": "2017-01-14 23:00"}, {}, {"start": "2017-01-15", "end": "2017-01-19 23:00"}]
    (tmp_path / "model_metadata.json").write_text(json.dumps({"split": split}))
    monkeypatch.setenv("MONITORING_DIR", str(tmp_path / "monitoring"))
    monkeypatch.setattr("monprojet.mlops.registry.load_model", lambda: champion)
    monkeypatch.setattr(report, "load_data", lambda path=None: pd.read_parquet(path) if path else actual)
    fresh = actual[actual.timestamp >= "2017-01-25"].assign(meter_reading=lambda f: f.meter_reading * 5)
    fresh.to_parquet(tmp_path / "fresh.parquet")
    assert report.main(["--current-start", "2017-01-15"]) == 0
    code = report.main(["--observations", str(tmp_path / "fresh.parquet"), "--current-start", "2017-01-25"])
    assert code == 2  # consommation multipliee par 5 : derive importante
