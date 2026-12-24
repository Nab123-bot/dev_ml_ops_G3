import numpy as np
import pandas as pd
import pytest
from monprojet.baselines import paired_errors
from monprojet.evaluate import interval_metrics, pinball_loss
from monprojet.predict import forecast_day


def test_interval():
    y = np.array([1, 4])
    assert pinball_loss(y, y, .1) == 0
    assert interval_metrics(y, np.zeros(2), np.full(2, 2))["coverage"] == .5


def test_common_support():
    X = pd.DataFrame(dict(lag_24=[1, 3], lag_168=[np.nan, 2], last_known=[1, 4]))
    result = paired_errors(X, [1, 1], [9, 1])
    assert result["rows"] == 1 and result["gain"] == 1


def test_rejects_future():
    history = pd.DataFrame(dict(timestamp=["2020-01-01"], building_id=["B"], meter_reading=[1]))
    with pytest.raises(ValueError):
        forecast_day(history, "2020-01-01")
