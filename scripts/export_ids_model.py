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
from sklearn.model_selection import StratifiedGroupKFold, train_test_split

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # make `ids` importable when run as a script

from ids.config import MODEL_DIR, RANDOM_STATE, RESULTS_DIR, TRAIN_MULTICLASS  # noqa: E402
from ids.model_io import file_sha256, save_bundle  # noqa: E402
from ids.schema import feature_columns_from_csv, validate_features  # noqa: E402
# Helpers moved unchanged to ids/training.py in Stage D0 so the v2 comparison uses identical code.
from ids.training import N_SPLITS, fit_and_score, make_rf  # noqa: E402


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
