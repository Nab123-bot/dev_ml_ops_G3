from monprojet import config
from monprojet.data import load_data, temporal_three_way_split


def test_three_way_split_is_chronological_and_exclusive():
    frame = load_data()
    train, validation, test, y_train, y_validation, y_test = temporal_three_way_split(frame)
    assert len(train) + len(validation) + len(test) == len(frame)
    assert set(train.index).isdisjoint(set(validation.index))
    assert set(validation.index).isdisjoint(set(test.index))
    assert len(train) == len(y_train)
    assert len(validation) == len(y_validation)
    assert len(test) == len(y_test)
    assert config.TARGET not in train.columns
