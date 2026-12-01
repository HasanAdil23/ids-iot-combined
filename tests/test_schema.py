import numpy as np
import pytest

from ids.model_io import load_bundle
from ids.schema import SchemaError, validate_features


def test_label_columns_dropped_and_order_kept(test_rows, feature_columns):
    out = validate_features(test_rows, feature_columns)
    assert list(out.columns) == feature_columns
    assert "label" not in out.columns and "binary_label" not in out.columns


def test_reordered_columns_give_same_predictions(test_rows, feature_columns, tiny_bundle_dir):
    model = load_bundle("tiny", model_dir=tiny_bundle_dir).model
    reordered = test_rows[list(reversed(test_rows.columns))]
    expected = model.predict(validate_features(test_rows, feature_columns))
    got = model.predict(validate_features(reordered, feature_columns))
    assert (expected == got).all()


def test_missing_column_raises(test_rows, feature_columns):
    with pytest.raises(SchemaError, match="Missing.*IAT"):
        validate_features(test_rows.drop(columns=["IAT"]), feature_columns)


def test_unknown_extra_column_raises(test_rows, feature_columns):
    df = test_rows.assign(src_ip="10.0.0.1")
    with pytest.raises(SchemaError, match="Unexpected.*src_ip"):
        validate_features(df, feature_columns)


@pytest.mark.parametrize("bad_value", [np.nan, np.inf, -np.inf])
def test_nan_inf_raises(test_rows, feature_columns, bad_value):
    df = test_rows.copy()
    df.loc[3, "Rate"] = bad_value
    with pytest.raises(SchemaError, match="NaN/inf.*Rate"):
        validate_features(df, feature_columns)


def test_non_numeric_raises(test_rows, feature_columns):
    df = test_rows.copy()
    df["Rate"] = df["Rate"].astype(str)
    with pytest.raises(SchemaError, match="Non-numeric.*Rate"):
        validate_features(df, feature_columns)


def test_bool_column_raises(test_rows, feature_columns):
    df = test_rows.copy()
    df["TCP"] = df["TCP"] > 0
    with pytest.raises(SchemaError, match="Non-numeric.*TCP"):
        validate_features(df, feature_columns)
