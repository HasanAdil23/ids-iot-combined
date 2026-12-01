"""Stage A: export the RF200 IDS model bundles and report honest validation scores.

Uses only train_multiclass.csv. The test file is never read here.

Outputs
  models/rf200_trainval.joblib + .meta.json   RF200 fit on the grouped-train split (selection-time model)
  models/rf200_full.joblib     + .meta.json   RF200 fit on 100% of train (deployable / replay model)
  models/rf200_val_indices.npy                row indices of the grouped validation split
  results/stageA_duplicates_per_class.csv
  results/stageA_validation_summary.csv
  results/stageA_per_class.csv

Fits
  (a) grouped split, 45 features   -> the honest validation score; saved as rf200_trainval
  (b) random stratified split      -> comparison only (identical vectors can be on both sides)
  (c) grouped split, without IAT   -> report only
  (d) all train rows, 45 features  -> saved as rf200_full

Run from the repo root:  conda run -n ciciomt python scripts/export_ids_model.py
"""

import hashlib
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, classification_report, precision_recall_fscore_support
from sklearn.model_selection import StratifiedGroupKFold, train_test_split

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # make `ids` importable when run as a script

from ids.config import BENIGN_LABEL, MODEL_DIR, RANDOM_STATE, RESULTS_DIR, TRAIN_MULTICLASS  # noqa: E402
from ids.model_io import file_sha256, save_bundle  # noqa: E402
from ids.schema import feature_columns_from_csv, validate_features  # noqa: E402

RF_PARAMS = {"n_estimators": 200, "random_state": RANDOM_STATE, "n_jobs": -1}
N_SPLITS = 5  # fold 0 of 5 -> about 20% validation


def make_rf():
    return RandomForestClassifier(**RF_PARAMS)


def evaluate(y_true, y_pred):
    """Multiclass metrics plus the two binary operating numbers we care about."""
    y_true = np.asarray(y_true)
    y_pred = np.asarray(y_pred)
    p, r, f1, _ = precision_recall_fscore_support(y_true, y_pred, average="macro", zero_division=0)
    is_benign = y_true == BENIGN_LABEL
    return {
        "accuracy": accuracy_score(y_true, y_pred),
        "macro_precision": p,
        "macro_recall": r,
        "macro_f1": f1,
        # benign rows predicted as any attack class
        "benign_fpr": float(np.mean(y_pred[is_benign] != BENIGN_LABEL)),
        # attack rows predicted as any attack class (right or wrong class)
        "attack_detection_rate": float(np.mean(y_pred[~is_benign] != BENIGN_LABEL)),
        "n_val": int(len(y_true)),
    }


def per_class_rows(fit_name, y_true, y_pred):
    report = classification_report(y_true, y_pred, output_dict=True, zero_division=0)
    rows = []
    for label, m in report.items():
        if isinstance(m, dict) and label not in ("macro avg", "weighted avg"):
            rows.append({"fit": fit_name, "label": label, "precision": m["precision"],
                         "recall": m["recall"], "f1": m["f1-score"], "support": int(m["support"])})
    return rows


def fit_and_score(name, X, y, train_idx, val_idx):
    model = make_rf()
    start = time.time()
    model.fit(X.iloc[train_idx], y.iloc[train_idx])
    fit_s = time.time() - start
    y_val = y.iloc[val_idx]
    y_pred = model.predict(X.iloc[val_idx])
    metrics = evaluate(y_val, y_pred)
    metrics.update({"fit": name, "n_features": X.shape[1], "n_train": len(train_idx), "fit_seconds": round(fit_s, 2)})
    print(f"  {name:<28} acc {metrics['accuracy']:.4f}  macroF1 {metrics['macro_f1']:.4f}  "
          f"benignFPR {metrics['benign_fpr']:.4f}  attackDR {metrics['attack_detection_rate']:.4f}  ({fit_s:.1f}s)")
    return model, metrics, per_class_rows(name, y_val, y_pred)


def main():
    RESULTS_DIR.mkdir(exist_ok=True)

    # 1. Load and validate
    feature_columns = feature_columns_from_csv(TRAIN_MULTICLASS)
    df = pd.read_csv(TRAIN_MULTICLASS)
    X = validate_features(df, feature_columns)
    y = df["label"]
    train_sha = file_sha256(TRAIN_MULTICLASS)
    print(f"Loaded {TRAIN_MULTICLASS.name}: {len(df)} rows, {len(feature_columns)} features")

    # 2. Duplicate groups: rows with an identical 45-value vector share a group id (exact match, no hashing)
    groups = X.groupby(feature_columns, sort=False).ngroup().to_numpy()
    dup = pd.DataFrame({"label": y, "group": groups})
    dup_table = dup.groupby("label").agg(
        rows=("group", "size"),
        unique_vectors=("group", "nunique"),
        largest_group=("group", lambda g: int(g.value_counts().max())),
    )
    dup_table["duplicate_rows"] = dup_table["rows"] - dup_table["unique_vectors"]
    dup_table = dup_table[["rows", "unique_vectors", "duplicate_rows", "largest_group"]]
    dup_table.to_csv(RESULTS_DIR / "stageA_duplicates_per_class.csv")
    print(f"\nDuplicate vectors per class (train): total rows {len(df)}, unique vectors {dup['group'].nunique()}")
    print(dup_table.to_string())

    # 3. Grouped stratified split (fold 0 of 5)
    sgkf = StratifiedGroupKFold(n_splits=N_SPLITS, shuffle=True, random_state=RANDOM_STATE)
    g_train, g_val = next(sgkf.split(X, y, groups))
    shared = set(groups[g_train]) & set(groups[g_val])
    assert not shared, f"{len(shared)} groups on both sides of the grouped split"
    np.save(MODEL_DIR / "rf200_val_indices.npy", g_val)
    val_idx_sha = hashlib.sha256(np.sort(g_val).astype(np.int64).tobytes()).hexdigest()

    split_counts = pd.DataFrame({
        "train": y.iloc[g_train].value_counts(),
        "val": y.iloc[g_val].value_counts(),
    }).fillna(0).astype(int)
    split_counts["val_share"] = (split_counts["val"] / (split_counts["train"] + split_counts["val"])).round(3)
    print(f"\nGrouped split: train {len(g_train)}, val {len(g_val)}, groups on both sides: 0")
    print(split_counts.to_string())

    # Random stratified split, for comparison
    r_train, r_val = train_test_split(np.arange(len(df)), test_size=0.2, stratify=y, random_state=RANDOM_STATE)
    leaked = int(np.isin(groups[r_val], groups[r_train]).sum())
    print(f"\nRandom split: train {len(r_train)}, val {len(r_val)}; "
          f"val rows whose exact vector is also in train: {leaked} ({leaked / len(r_val):.1%})")

    # 4. Fits
    print("\nValidation scores (train_multiclass.csv only; test file not used):")
    summary, per_class = [], []

    model_a, m_a, pc = fit_and_score("a_grouped_45feat", X, y, g_train, g_val)
    summary.append(m_a); per_class += pc

    _, m_b, pc = fit_and_score("b_random_45feat", X, y, r_train, r_val)
    m_b["val_rows_with_vector_in_train"] = leaked
    summary.append(m_b); per_class += pc

    X_no_iat = X.drop(columns=["IAT"])
    _, m_c, pc = fit_and_score("c_grouped_noIAT_44feat", X_no_iat, y, g_train, g_val)
    summary.append(m_c); per_class += pc

    pd.DataFrame(summary).to_csv(RESULTS_DIR / "stageA_validation_summary.csv", index=False)
    pd.DataFrame(per_class).to_csv(RESULTS_DIR / "stageA_per_class.csv", index=False)

    val_metrics = {k: m_a[k] for k in ("accuracy", "macro_precision", "macro_recall", "macro_f1",
                                       "benign_fpr", "attack_detection_rate", "n_val")}
    common = {
        "training_file": TRAIN_MULTICLASS.name,
        "training_file_rows": len(df),
        "training_file_sha256": train_sha,
        "split": {
            "method": "StratifiedGroupKFold fold 0, groups = identical 45-feature vectors",
            "n_splits": N_SPLITS,
            "random_state": RANDOM_STATE,
            "val_indices_file": "rf200_val_indices.npy",
            "val_indices_sha256": val_idx_sha,
            "n_train": len(g_train),
            "n_val": len(g_val),
        },
        "validation_metrics": val_metrics,
        "sibling_bundles": ["rf200_trainval", "rf200_full"],
        "notes": "Offline, sampled data. Validation scores are on a grouped split of train_multiclass.csv. "
                 "Probabilities are NOT calibrated.",
    }

    # 5. Save rf200_trainval (model a)
    _, _, meta_tv = save_bundle(model_a, "rf200_trainval", {
        **common,
        "bundle_role": "selection",
        "rows_used_for_fit": len(g_train),
        "validation_metrics_source": "this model, on the grouped validation split",
    })

    # 6. Fit and save rf200_full (deployable)
    print("\nFitting rf200_full on all train rows...")
    model_d = make_rf()
    start = time.time()
    model_d.fit(X, y)
    print(f"  done in {time.time() - start:.1f}s")
    _, _, meta_full = save_bundle(model_d, "rf200_full", {
        **common,
        "bundle_role": "deployable",
        "rows_used_for_fit": len(df),
        "validation_metrics_source": "sibling rf200_trainval (same hyperparameters, fit on the grouped-train "
                                     "split); this model saw the validation rows, so it has no own validation score",
    })

    for meta in (meta_tv, meta_full):
        print(f"Saved models/{meta['model_file']}: {meta['model_size_mb']} MB, sha256 {meta['model_sha256'][:12]}...")
    print(f"Feature hash: {meta_full['feature_hash_sha256']}")


if __name__ == "__main__":
    main()
