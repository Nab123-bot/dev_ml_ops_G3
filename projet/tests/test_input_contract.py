"""Contrat fourni a la personne 4 : entrees refusees, avertissements, ordre des sorties."""
import warnings

import numpy as np
import pandas as pd
import pytest

from monprojet.data import load_data
from monprojet.mlops import registry


@pytest.fixture
def served(logged_run, tmp_path):
    registry.register(logged_run)
    model = registry.load_model(1, cache_dir=tmp_path / "cache")
    data = load_data()
    day = data.timestamp.max().normalize()
    return model, data[(data.building_id == "B1") & (data.timestamp < day)], day


def test_output_is_ordered_and_quantiles_do_not_cross(served):
    model, history, day = served
    result = model.forecast_day(history.sample(frac=1, random_state=0), day)
    assert list(result.timestamp) == list(pd.date_range(day, periods=24, freq="h"))
    assert (result.q10 <= result.q50).all() and (result.q50 <= result.q90).all()
    assert model.known_buildings == {"B1", "B2"}


@pytest.mark.parametrize("change", [
    lambda h: h.drop(columns="meter_reading"),
    lambda h: h.drop(columns="site_id"),
    lambda h: h.assign(meter_reading=-1.0),
    lambda h: h.assign(meter_reading=np.inf),
    lambda h: h.assign(meter_reading="abc"),
    lambda h: h.assign(timestamp=h.timestamp + pd.Timedelta(minutes=30)),
    lambda h: h.assign(timestamp=h.timestamp.dt.tz_localize("UTC")),
    lambda h: h.head(0),
    lambda h: pd.concat([h, h.tail(1)]),
    lambda h: h.to_dict(),
])
def test_invalid_history_is_refused(served, change):
    model, history, day = served
    with pytest.raises(ValueError):
        model.forecast_day(change(history), day)


@pytest.mark.parametrize("day", ["pas une date", None, pd.Timestamp("2017-01-10 12:00"),
                                 pd.Timestamp("2017-01-02")])
def test_invalid_day_is_refused(served, day):
    model, history, _ = served
    with pytest.raises(ValueError):
        model.forecast_day(history, day)


def test_degraded_forecasts_are_flagged(served):
    model, history, day = served
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        registry.check_history(history.tail(24).assign(building_id="Inconnu"), day + pd.Timedelta(days=3),
                               model.input_schema["features"], model.known_buildings)
    messages = " ".join(str(item.message) for item in caught)
    assert all(text in messages for text in ("24 h", "168 h", "Inconnu"))
