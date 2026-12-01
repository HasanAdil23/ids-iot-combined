"""Shared fixtures. Unit tests use a tiny RF trained on 2,000 train rows, so they don't need the real export."""

import pandas as pd
import pytest
from sklearn.ensemble import RandomForestClassifier

from ids.config import TEST_MULTICLASS, TRAIN_MULTICLASS
from ids.model_io import save_bundle
from ids.schema import feature_columns_from_csv


@pytest.fixture(scope="session")
def feature_columns():
    return feature_columns_from_csv(TRAIN_MULTICLASS)


@pytest.fixture(scope="session")
def test_rows():
    """First 20 rows of the test sample (features + labels), for prediction checks."""
    return pd.read_csv(TEST_MULTICLASS, nrows=20)


@pytest.fixture(scope="session")
def tiny_bundle_dir(tmp_path_factory, feature_columns):
    train = pd.read_csv(TRAIN_MULTICLASS, nrows=2000)
    model = RandomForestClassifier(n_estimators=10, random_state=42, n_jobs=1)
    model.fit(train[feature_columns], train["label"])
    model_dir = tmp_path_factory.mktemp("models")
    save_bundle(model, "tiny", {"bundle_role": "test"}, model_dir=model_dir)
    return model_dir
