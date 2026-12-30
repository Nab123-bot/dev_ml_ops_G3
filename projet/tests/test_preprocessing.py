import pandas as pd

from monprojet.preprocessing import build_preprocessing


def test_preprocessing_handles_numeric_and_categorical_columns():
    frame = pd.DataFrame({
        "numeric": [1.0, None, 3.0],
        "category": ["A", None, "B"],
    })
    preprocessing = build_preprocessing(frame)
    transformed = preprocessing.fit_transform(frame)
    assert transformed.shape[0] == len(frame)
    assert transformed.shape[1] >= 3


def test_train_only():
    pipeline = build_preprocessing(pd.DataFrame(dict(x=[1,3], cat=["a","b"])))
    pipeline.fit(pd.DataFrame(dict(x=[1,3], cat=["a","b"])))
    result = pipeline.transform(pd.DataFrame(dict(x=[101], cat=["new"])))
    assert result[0, 0] == 99
