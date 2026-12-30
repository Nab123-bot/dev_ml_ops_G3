import pandas as pd
from monprojet.cleaning import clean_energy_data

def test_cleaning_handles_duplicates_invalid_dates_and_negative_values():
    raw = pd.DataFrame({"timestamp": ["2017-01-01", "2017-01-01", "bad", "2017-01-02"], "building_id": [" B 1 "] * 4, "meter_reading": [1.0, 1.0, 2.0, -1.0]})
    cleaned, stats = clean_energy_data(raw)
    assert len(cleaned) == 1
    assert cleaned.iloc[0]["building_id"] == "B1"
    assert stats == {"input_rows": 4, "duplicates": 1, "invalid_dates": 1, "negative_readings": 1, "output_rows": 1}

def test_missing_reading_is_not_imputed():
    raw = pd.DataFrame({"timestamp": ["2017-01-01"], "building_id": ["B1"], "meter_reading": [None]})
    cleaned, _ = clean_energy_data(raw)
    assert cleaned.empty
