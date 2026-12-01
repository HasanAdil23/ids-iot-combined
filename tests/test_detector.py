import numpy as np
import pandas as pd
import pytest

from ids.detector import OUTPUT_COLUMNS, Detector, apply_alert_policy
from ids.schema import SchemaError, validate_features


@pytest.fixture(scope="module")
def detector(tiny_bundle_dir):
    return Detector.from_bundle("tiny", model_dir=tiny_bundle_dir)


def test_output_shape_columns_index(detector, test_rows):
    df = test_rows.set_index(pd.RangeIndex(100, 120))
    out = detector.predict(df)
    assert list(out.columns) == OUTPUT_COLUMNS
    assert len(out) == 20
    assert out.index.equals(df.index)
    assert out["is_attack"].dtype == bool and out["alert"].dtype == bool


def test_predicted_class_matches_model_predict(detector, test_rows):
    out = detector.predict(test_rows)
    expected = detector.model.predict(validate_features(test_rows, detector.feature_columns))
    assert (out["predicted_class"].to_numpy() == expected).all()


def test_benign_mapping_and_probabilities(detector, test_rows):
    out = detector.predict(test_rows)
    assert (out["is_attack"] == (out["predicted_class"] != "benign")).all()
    assert np.allclose(out["attack_proba"], 1 - out["benign_proba"])
    assert ((out["max_proba"] >= 0) & (out["max_proba"] <= 1)).all()
    proba = detector.model.predict_proba(validate_features(test_rows, detector.feature_columns))
    assert np.allclose(proba.sum(axis=1), 1)


def test_default_policy_alert_equals_is_attack(detector, test_rows):
    out = detector.predict(test_rows)
    assert detector.policy == "predicted_attack"
    assert (out["alert"] == out["is_attack"]).all()


def test_threshold_policy_on_synthetic_frame():
    predicted = np.array(["benign", "benign", "DDoS SYN", "DDoS SYN"])
    attack_proba = np.array([0.10, 0.49, 0.50, 0.51])
    assert apply_alert_policy(predicted, attack_proba, "attack_proba_threshold", 0.5).tolist() == \
        [False, False, True, True]
    assert apply_alert_policy(predicted, attack_proba, "predicted_attack").tolist() == \
        [False, False, True, True]
    # A benign prediction can still alert under the threshold policy if attack mass is high enough.
    assert apply_alert_policy(predicted, attack_proba, "attack_proba_threshold", 0.4).tolist() == \
        [False, True, True, True]


@pytest.mark.parametrize("policy,t", [("nonsense", None), ("attack_proba_threshold", 1.5),
                                      ("attack_proba_threshold", -0.1)])
def test_bad_policy_raises(tiny_bundle_dir, policy, t):
    with pytest.raises(ValueError):
        Detector.from_bundle("tiny", model_dir=tiny_bundle_dir, policy=policy, min_attack_proba=t)


def test_threshold_policy_without_value_raises():
    with pytest.raises(ValueError):
        apply_alert_policy(np.array(["benign"]), np.array([0.2]), "attack_proba_threshold", None)


def test_inference_is_single_threaded(detector):
    assert detector.model.n_jobs == 1


def test_threshold_policy_uses_config_value(tiny_bundle_dir, test_rows):
    det = Detector.from_bundle("tiny", model_dir=tiny_bundle_dir, policy="attack_proba_threshold")
    assert det.min_attack_proba == 0.70
    out = det.predict(test_rows)
    assert (out["alert"] == (out["attack_proba"] >= 0.70)).all()


def test_deterministic(detector, test_rows):
    pd.testing.assert_frame_equal(detector.predict(test_rows), detector.predict(test_rows))


def test_missing_column_raises(detector, test_rows):
    with pytest.raises(SchemaError):
        detector.predict(test_rows.drop(columns=["Rate"]))
