import pandas as pd
from monprojet.data import feature_columns, temporal_three_way_split
from monprojet.features import build_features
from monprojet.optimization import folds


def sample():
    return pd.DataFrame(dict(timestamp=pd.date_range("2020", periods=240, freq="h"),
                             building_id="A", meter_reading=range(240), air_temperature=range(240)))


def test_daily_origin_and_missing_hours():
    data = sample().drop(index=26)
    first = build_features(data, daily=True)
    data.loc[48:, ["meter_reading", "air_temperature"]] = 999
    second = build_features(data, daily=True)
    columns = feature_columns(first)
    assert "meter_reading" not in columns
    pd.testing.assert_frame_equal(first.iloc[47:71][columns], second.iloc[47:71][columns])
    assert pd.isna(first.iloc[49].lag_24)
    assert first.iloc[70].lag_1 == 47
    assert first.iloc[70].air_temperature == 47


def test_common_cutoffs():
    data = pd.concat([sample(), sample().assign(building_id="B")], ignore_index=True)
    a, b, c = temporal_three_way_split(data)[:3]
    days = data.timestamp.dt.normalize()
    assert days[a.index].max() < days[b.index].min() < days[c.index].min()
    assert days[b.index].max() < days[c.index].min()
    for train, valid in folds(days):
        assert days.iloc[train].max() < days.iloc[valid].min()
