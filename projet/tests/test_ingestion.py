import pandas as pd
import pytest
from monprojet.ingestion import read_table, iter_bdg2_electricity

def test_read_valid_csv(tmp_path):
    path = tmp_path / "valid.csv"
    pd.DataFrame({"timestamp": ["2017-01-01"], "value": [1]}).to_csv(path, index=False)
    assert len(read_table(path, required_columns=("timestamp",))) == 1

def test_missing_file_and_column(tmp_path):
    with pytest.raises(FileNotFoundError):
        read_table(tmp_path / "absent.csv")
    path = tmp_path / "invalid.csv"
    pd.DataFrame({"x": [1]}).to_csv(path, index=False)
    with pytest.raises(ValueError, match="obligatoires"):
        read_table(path, required_columns=("timestamp",))

def test_wide_bdg2_to_long(tmp_path):
    path = tmp_path / "electricity.csv"
    pd.DataFrame({"timestamp": ["2017-01-01"], "B1": [2.5]}).to_csv(path, index=False)
    result = pd.concat(iter_bdg2_electricity(path, ["B1"]))
    assert result.iloc[0].to_dict()["meter_reading"] == 2.5
