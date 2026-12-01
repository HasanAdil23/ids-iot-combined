"""Shared training/validation helpers (moved unchanged from scripts/export_ids_model.py in Stage D0).

Used by scripts/export_ids_model.py (Stage A) and scripts/compare_v2_validation.py (Stage D0).
"""

import time

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, classification_report, precision_recall_fscore_support
from sklearn.model_selection import StratifiedGroupKFold

from ids.config import BENIGN_LABEL, RANDOM_STATE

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


def duplicate_groups(X):
    """Group id per row: rows with an identical feature vector share one id (exact match, no hashing)."""
    return X.groupby(list(X.columns), sort=False).ngroup().to_numpy()


def grouped_split(X, y, groups, n_splits=N_SPLITS, random_state=RANDOM_STATE):
    """Fold 0 of StratifiedGroupKFold. Returns (train_idx, val_idx); no group is on both sides."""
    sgkf = StratifiedGroupKFold(n_splits=n_splits, shuffle=True, random_state=random_state)
    train_idx, val_idx = next(sgkf.split(X, y, groups))
    shared = set(np.asarray(groups)[train_idx]) & set(np.asarray(groups)[val_idx])
    assert not shared, f"{len(shared)} groups on both sides of the grouped split"
    return train_idx, val_idx


def per_class_group_split(y, groups, val_frac=0.2, random_state=RANDOM_STATE):
    """For each class separately, put a seeded random val_frac (at least one) of its groups in validation.

    Unlike StratifiedGroupKFold, this guarantees every class with >= 2 groups appears on both sides, at ~val_frac of
    its groups. Classes with a single group cannot be split; they are returned in `unsplittable` and kept in train.
    Requires that no group spans two classes. Returns (train_idx, val_idx, unsplittable).
    """
    y = np.asarray(y)
    groups = np.asarray(groups)
    per_group_classes = pd.Series(y).groupby(groups).nunique()
    if (per_group_classes > 1).any():
        raise ValueError("A group spans more than one class; per-class group split is undefined")
    rng = np.random.default_rng(random_state)
    val_groups, unsplittable = [], []
    for cls in sorted(set(y)):
        g = np.unique(groups[y == cls])
        if len(g) < 2:
            unsplittable.append(cls)
            continue
        k = max(1, int(round(val_frac * len(g))))
        val_groups.extend(rng.choice(g, size=k, replace=False))
    is_val = np.isin(groups, val_groups)
    return np.flatnonzero(~is_val), np.flatnonzero(is_val), unsplittable


def split_coverage(y, groups, train_idx, val_idx):
    """Per class: number of groups, rows in train/val, val share. Used to flag classes a grouped split cannot split."""
    y = pd.Series(np.asarray(y))
    groups = pd.Series(np.asarray(groups))
    side = pd.Series("train", index=y.index)
    side.iloc[val_idx] = "val"
    table = pd.DataFrame({
        "groups": groups.groupby(y).nunique(),
        "train_rows": y[side == "train"].value_counts(),
        "val_rows": y[side == "val"].value_counts(),
    }).fillna(0).astype(int)
    table["val_share"] = (table["val_rows"] / (table["train_rows"] + table["val_rows"])).round(3)
    return table.sort_index()


def segment_groups_from_codes(label_codes, block_id, raw_row_index, n_segments=10):
    """Group = (block, contiguous segment of that block). Moved unchanged from scripts/compare_v2_validation.py.

    label_codes: label code of every raw train row in file order (from v2_scan_train.npz). A block is a run of equal
    codes. Each sampled row (block_id, raw_row_index) goes to one of n_segments equal-length stretches of its block.
    """
    codes = np.asarray(label_codes)
    change = np.r_[True, codes[1:] != codes[:-1]]
    starts = np.flatnonzero(change)
    lengths = np.diff(np.r_[starts, len(codes)])
    block = np.asarray(block_id)
    pos = np.asarray(raw_row_index) - starts[block]
    segment = np.minimum((pos * n_segments) // lengths[block], n_segments - 1)
    return block * n_segments + segment


def segment_groups(meta, n_segments=10):
    """ADR-009 groups for the v2 train sample. `meta` is train_multiclass_v2_meta.csv (block_id, raw_row_index)."""
    from ids.config import PROCESSED_DIR
    z = np.load(PROCESSED_DIR / "v2_scan_train.npz", allow_pickle=False)
    return segment_groups_from_codes(z["label_codes"], meta["block_id"], meta["raw_row_index"], n_segments)
