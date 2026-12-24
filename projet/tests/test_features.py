import pandas as pd

from monprojet import config
from monprojet.features import build_features


def test_lags_use_only_past_values_per_building():
    frame = pd.DataFrame({
        config.TIME_COLUMN: pd.date_range("2020-01-01", periods=8, freq="h").tolist() * 2,
        config.BUILDING_COLUMN: ["A"] * 8 + ["B"] * 8,
        config.TARGET: list(range(8)) + list(range(20, 28)),
    })
    featured = build_features(frame)
    a = featured[featured[config.BUILDING_COLUMN] == "A"].sort_values(config.TIME_COLUMN)
    b = featured[featured[config.BUILDING_COLUMN] == "B"].sort_values(config.TIME_COLUMN)
    assert pd.isna(a.iloc[0]["lag_1"])
    assert a.iloc[1]["lag_1"] == 0
    assert pd.isna(b.iloc[0]["lag_1"])
    assert b.iloc[1]["lag_1"] == 20


def test_rolling_features_do_not_include_current_target():
    frame = pd.DataFrame({
        config.TIME_COLUMN: pd.date_range("2020-01-01", periods=30, freq="h"),
        config.BUILDING_COLUMN: ["A"] * 30,
        config.TARGET: range(30),
    })
    featured = build_features(frame)
    assert featured.loc[1, "rolling_mean_24"] == 0.0
