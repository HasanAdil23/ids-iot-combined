"""Metrics for a replay run. Pure functions on arrays, so tests can compare them with sklearn on a tiny fixture.

Two views:
  multiclass_metrics()  18-class: accuracy, macro precision/recall/F1, per-class report, confusion matrix
  alert_metrics()       binary alerting view for one alert policy:
                          benign FPR       = benign records that raised an alert / benign records
                          detection rate   = attack records that raised an alert / attack records
                                             (an attack counts as detected whatever attack class was predicted)
                          missed-attack    = 1 - detection rate
                          alert volume     = number of alerts (and false alerts)
"""

import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, precision_recall_fscore_support

from ids import config
from ids.detector import apply_alert_policy


def multiclass_metrics(truth, pred):
    truth = np.asarray(truth)
    pred = np.asarray(pred)
    labels = sorted(set(truth) | set(pred))
    p, r, f1, _ = precision_recall_fscore_support(truth, pred, labels=labels, average="macro", zero_division=0)
    report = classification_report(truth, pred, labels=labels, output_dict=True, zero_division=0)
    per_class = pd.DataFrame({k: v for k, v in report.items() if k in labels}).T
    per_class = per_class.rename(columns={"f1-score": "f1"})
    per_class["support"] = per_class["support"].astype(int)
    cm = pd.DataFrame(confusion_matrix(truth, pred, labels=labels), index=labels, columns=labels)
    cm.index.name = "true \\ predicted"
    return {
        "n": int(len(truth)),
        "accuracy": float(accuracy_score(truth, pred)),
        "macro_precision": float(p),
        "macro_recall": float(r),
        "macro_f1": float(f1),
    }, per_class, cm


def alert_metrics(truth, alert):
    truth = np.asarray(truth)
    alert = np.asarray(alert, dtype=bool)
    benign = truth == config.BENIGN_LABEL
    attack = ~benign
    n_benign, n_attack = int(benign.sum()), int(attack.sum())
    false_alerts = int((alert & benign).sum())
    detected = int((alert & attack).sum())
    return {
        "n_benign": n_benign,
        "n_attack": n_attack,
        "alerts": int(alert.sum()),
        "false_alerts": false_alerts,
        "detected_attacks": detected,
        "missed_attacks": n_attack - detected,
        "benign_fpr": false_alerts / n_benign if n_benign else float("nan"),
        "attack_detection_rate": detected / n_attack if n_attack else float("nan"),
        "missed_attack_rate": (n_attack - detected) / n_attack if n_attack else float("nan"),
        "alert_precision": detected / int(alert.sum()) if alert.sum() else float("nan"),
    }


def policy_alerts(predicted_class, attack_proba, policy, min_attack_proba=None):
    """Recompute alert decisions for a policy from stored predictions (same rule as the Detector)."""
    return apply_alert_policy(np.asarray(predicted_class), np.asarray(attack_proba), policy, min_attack_proba)
