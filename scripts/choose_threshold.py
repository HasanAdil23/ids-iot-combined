"""Stage B: sweep the attack-probability alert threshold on VALIDATION data only.

Two validation views (the test file is never read):
  grouped : rf200_trainval scored on the saved grouped validation rows (models/rf200_val_indices.npy)
  random  : RF200 refit on a plain stratified 80/20 random split of train (seed 42), not saved

For each threshold t, the alert rule is attack_proba = 1 - P(benign) >= t (ids.detector.apply_alert_policy).
Reported: benign FPR, attack recall (binary: was the attack flagged at all), missed attacks, alert count.
Also one reference row per split for the default policy (predicted class != benign).

Plus a 10-bin calibration table for attack_proba on the grouped split (report only).

Outputs: results/stageB_threshold_sweep.csv, results/stageB_calibration_bins.csv
Run from the repo root:  conda run -n ciciomt python scripts/choose_threshold.py
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ids.config import BENIGN_LABEL, MODEL_DIR, RANDOM_STATE, RESULTS_DIR, TRAIN_MULTICLASS  # noqa: E402
from ids.detector import Detector, apply_alert_policy  # noqa: E402
from ids.model_io import Bundle, load_bundle  # noqa: E402
from ids.schema import validate_features  # noqa: E402

THRESHOLDS = [round(t, 2) for t in np.arange(0.05, 0.951, 0.05)] + [0.99]


def operating_point(split, policy, t, is_benign, alert):
    n_benign, n_attack = int(is_benign.sum()), int((~is_benign).sum())
    false_alerts = int(alert[is_benign].sum())
    caught = int(alert[~is_benign].sum())
    return {
        "split": split, "policy": policy, "threshold": t,
        "benign_fpr": false_alerts / n_benign,
        "attack_recall": caught / n_attack,
        "false_alerts": false_alerts, "missed_attacks": n_attack - caught,
        "alerts": int(alert.sum()), "n_benign": n_benign, "n_attack": n_attack,
    }


def sweep(split, out, y_val):
    is_benign = (np.asarray(y_val) == BENIGN_LABEL)
    rows = [operating_point(split, "predicted_attack", None, is_benign,
                            apply_alert_policy(out["predicted_class"], out["attack_proba"], "predicted_attack"))]
    for t in THRESHOLDS:
        alert = apply_alert_policy(out["predicted_class"], out["attack_proba"], "attack_proba_threshold", t)
        rows.append(operating_point(split, "attack_proba_threshold", t, is_benign, alert))
    return rows


def calibration_bins(attack_proba, is_attack, n_bins=10):
    bins = np.minimum((np.asarray(attack_proba) * n_bins).astype(int), n_bins - 1)
    df = pd.DataFrame({"bin": bins, "p": attack_proba, "y": is_attack.astype(int)})
    g = df.groupby("bin").agg(n=("y", "size"), mean_attack_proba=("p", "mean"), observed_attack_share=("y", "mean"))
    g.index = [f"[{b / n_bins:.1f}, {(b + 1) / n_bins:.1f}{']' if b == n_bins - 1 else ')'}" for b in g.index]
    g.index.name = "attack_proba_bin"
    return g


def main():
    df = pd.read_csv(TRAIN_MULTICLASS)
    y = df["label"]

    # Grouped split: the selection model and its saved validation rows
    trainval = load_bundle("rf200_trainval")
    g_val = np.load(MODEL_DIR / "rf200_val_indices.npy")
    det_g = Detector(trainval)
    out_g = det_g.predict(df.iloc[g_val])
    rows = sweep("grouped", out_g, y.iloc[g_val])

    # Random split: refit RF200 on the random-train part (same call as scripts/export_ids_model.py)
    X = validate_features(df, trainval.feature_columns)
    r_train, r_val = train_test_split(np.arange(len(df)), test_size=0.2, stratify=y, random_state=RANDOM_STATE)
    rf = RandomForestClassifier(**{k: trainval.meta["hyperparameters"][k]
                                   for k in ("n_estimators", "random_state", "n_jobs")})
    rf.fit(X.iloc[r_train], y.iloc[r_train])
    det_r = Detector(Bundle(model=rf, meta={}, feature_columns=trainval.feature_columns, path=None))
    out_r = det_r.predict(df.iloc[r_val])
    rows += sweep("random", out_r, y.iloc[r_val])

    table = pd.DataFrame(rows)
    table.to_csv(RESULTS_DIR / "stageB_threshold_sweep.csv", index=False)

    side = table.pivot_table(index=["policy", "threshold"], columns="split",
                             values=["benign_fpr", "attack_recall", "false_alerts", "missed_attacks"],
                             dropna=False).sort_index(level=["policy", "threshold"], ascending=[False, True])
    side = side.dropna(how="all")
    side.columns = [f"{m}_{s}" for m, s in side.columns]
    order = ["benign_fpr_grouped", "attack_recall_grouped", "false_alerts_grouped", "missed_attacks_grouped",
             "benign_fpr_random", "attack_recall_random", "false_alerts_random", "missed_attacks_random"]
    print("Threshold sweep (validation only; rule: attack_proba >= t)")
    print(f"grouped: n_benign {rows[0]['n_benign']}, n_attack {rows[0]['n_attack']}")
    print(f"random:  n_benign {table[table.split == 'random'].n_benign.iloc[0]}, "
          f"n_attack {table[table.split == 'random'].n_attack.iloc[0]}")
    print(side[order].to_string(float_format=lambda v: f"{v:.4f}"))

    cal = calibration_bins(out_g["attack_proba"].to_numpy(), (y.iloc[g_val] != BENIGN_LABEL).to_numpy())
    cal.to_csv(RESULTS_DIR / "stageB_calibration_bins.csv")
    print("\nCalibration of attack_proba (grouped validation):")
    print(cal.to_string(float_format=lambda v: f"{v:.4f}"))


if __name__ == "__main__":
    main()
