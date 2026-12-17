import json
import pandas as pd
import pandera.errors
import pytest
from monprojet.quality_report import build_quality_report, write_quality_report
from monprojet.validation import validate_energy_data

def valid_frame():
    return pd.DataFrame({"timestamp": pd.date_range("2017-01-01", periods=2, freq="h"), "building_id": ["B1", "B1"], "meter_reading": [1.0, 2.0]})

def test_schema_accepts_valid_data_and_rejects_bad_types():
    assert len(validate_energy_data(valid_frame())) == 2
    invalid = valid_frame()
    invalid["meter_reading"] = invalid["meter_reading"].astype(object)
    invalid.loc[0, "meter_reading"] = "bad"
    with pytest.raises(pandera.errors.SchemaErrors):
        validate_energy_data(invalid)

def test_schema_rejects_duplicate_key():
    duplicate = pd.concat([valid_frame().iloc[[0]], valid_frame().iloc[[0]]], ignore_index=True)
    with pytest.raises(pandera.errors.SchemaErrors):
        validate_energy_data(duplicate)

def test_parquet_and_quality_report(tmp_path):
    frame = validate_energy_data(valid_frame())
    parquet = tmp_path / "result.parquet"
    frame.to_parquet(parquet, index=False)
    assert len(pd.read_parquet(parquet)) == 2
    report = build_quality_report(frame, frame, {"duplicates": 0}, {"pandera": "passed"}, 0.1)
    output = write_quality_report(report, tmp_path / "quality.json")
    assert json.loads(output.read_text(encoding="utf-8"))["validation"]["pandera"] == "passed"
