import numpy as np
import pytest
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, precision_score, recall_score

from ids.evaluation import alert_metrics, multiclass_metrics, policy_alerts

TRUTH = np.array(["benign", "benign", "benign", "benign", "DDoS UDP", "DDoS UDP", "DoS SYN", "DoS SYN", "DoS SYN"])
PRED = np.array(["benign", "ARP Spoofing", "benign", "benign", "DDoS UDP", "DoS SYN", "DoS SYN", "benign", "DoS SYN"])
ATTACK_PROBA = np.array([0.1, 0.65, 0.2, 0.75, 0.99, 0.9, 0.95, 0.4, 0.8])


def test_multiclass_matches_sklearn():
    mc, per_class, cm = multiclass_metrics(TRUTH, PRED)
    labels = sorted(set(TRUTH) | set(PRED))
    assert mc["accuracy"] == pytest.approx(accuracy_score(TRUTH, PRED))
    for key, fn in [("macro_precision", precision_score), ("macro_recall", recall_score), ("macro_f1", f1_score)]:
        assert mc[key] == pytest.approx(fn(TRUTH, PRED, labels=labels, average="macro", zero_division=0))
    assert (cm.to_numpy() == confusion_matrix(TRUTH, PRED, labels=labels)).all()
    assert per_class.loc["DoS SYN", "recall"] == pytest.approx(2 / 3)


def test_alert_metrics_by_hand():
    # Default policy: alerts where pred != benign -> benign rows: 1 false alert of 4; attacks: 4 of 5 detected.
    m = alert_metrics(TRUTH, policy_alerts(PRED, ATTACK_PROBA, "predicted_attack"))
    assert (m["n_benign"], m["n_attack"]) == (4, 5)
    assert m["false_alerts"] == 1 and m["benign_fpr"] == pytest.approx(0.25)
    assert m["detected_attacks"] == 4 and m["missed_attacks"] == 1
    assert m["attack_detection_rate"] == pytest.approx(0.8) and m["missed_attack_rate"] == pytest.approx(0.2)
    assert m["alerts"] == 5 and m["alert_precision"] == pytest.approx(0.8)


def test_threshold_policy_from_same_predictions():
    # t = 0.70: benign row with 0.75 is a false alert, the 0.65 one is not; attack with 0.4 is missed.
    m = alert_metrics(TRUTH, policy_alerts(PRED, ATTACK_PROBA, "attack_proba_threshold", 0.70))
    assert m["false_alerts"] == 1 and m["detected_attacks"] == 4 and m["alerts"] == 5
