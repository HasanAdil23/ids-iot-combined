"""Stage D0: compare validation methods on v1 and v2, plus a REPORT-ONLY test evaluation of a v2-trained model.

Same RF200 settings and code as Stage A (ids/training.py). No bundle is saved here (the v2 bundle is exported by scripts/export_v2_model.py).

Fits
  v1  a grouped (identical vectors), 45 feat     re-run; must reproduce results/stageA_validation_summary.csv
  v1  b random stratified, 45 feat               re-run; ditto
  v1  c grouped, no IAT                          re-run; ditto
  v2  a grouped (identical vectors), 45 feat
  v2  b random stratified, 45 feat
  v2  c grouped, no IAT
  v2  d block-grouped (groups = contiguous label block in the raw file), 45 feat
        -> only computable if every class has >= 2 blocks; otherwise reported as NOT COMPUTABLE with the classes
  v2  e segment-grouped, 45 feat: each raw block is cut into 10 contiguous segments by raw row position;
        per class, a seeded 20% of its segments go to validation (ids.training.per_class_group_split; chosen
        because StratifiedGroupKFold left benign with no validation rows). Validation rows come from stretches
        of a capture not used for training.
        A substitute for (d), labelled as such. It is a held-out-time proxy, not a different session.
  v2  f segment-grouped, no IAT

Test (REPORT ONLY): RF200 fit on all of train_multiclass_v2.csv, scored on test_multiclass_v2.csv.
  No threshold, feature or hyperparameter choice may be based on it.

Outputs: results/stageD0_validation_comparison.csv, stageD0_per_class.csv, stageD0_split_coverage.csv,
         stageD0_test_v2_metrics.json, stageD0_test_v2_per_class.csv, stageD0_test_v2_confusion_matrix.csv
Run:  conda run -n ciciomt python scripts/compare_v2_validation.py
"""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ids import config  # noqa: E402
from ids.evaluation import multiclass_metrics  # noqa: E402
from ids.schema import feature_columns_from_csv, validate_features  # noqa: E402
from ids.training import (  # noqa: E402
    duplicate_groups, evaluate, fit_and_score, grouped_split, make_rf, per_class_group_split, split_coverage,
)

N_SEGMENTS = 10
METRICS = ["accuracy", "macro_precision", "macro_recall", "macro_f1", "benign_fpr", "attack_detection_rate"]


def segment_groups(meta, n_segments=N_SEGMENTS):
    """Group = (block, contiguous segment of that block). Block start/length come from the raw train scan."""
    z = np.load(config.PROCESSED_DIR / "v2_scan_train.npz", allow_pickle=False)
    codes = z["label_codes"]
    change = np.r_[True, codes[1:] != codes[:-1]]
    starts = np.flatnonzero(change)
    lengths = np.diff(np.r_[starts, len(codes)])
    block = meta["block_id"].to_numpy()
    pos = meta["raw_row_index"].to_numpy() - starts[block]
    segment = np.minimum((pos * n_segments) // lengths[block], n_segments - 1)
    return block * n_segments + segment


def run_three(tag, X, y, groups):
    """Stage A fits a, b, c on one dataset."""
    rows, per_class = [], []
    g_tr, g_val = grouped_split(X, y, groups)
    r_tr, r_val = train_test_split(np.arange(len(y)), test_size=0.2, stratify=y, random_state=config.RANDOM_STATE)
    leaked = int(np.isin(groups[r_val], groups[r_tr]).sum())
    for name, Xf, tr, val in [("a_grouped_45feat", X, g_tr, g_val), ("b_random_45feat", X, r_tr, r_val),
                              ("c_grouped_noIAT_44feat", X.drop(columns=["IAT"]), g_tr, g_val)]:
        _, m, pc = fit_and_score(f"{tag}:{name}", Xf, y, tr, val)
        m.update(dataset=tag, fit=name)
        if name.startswith("b_"):
            m["val_rows_with_vector_in_train"] = leaked
        rows.append(m)
        per_class += [{**r, "dataset": tag, "fit": name} for r in pc]
    return rows, per_class


def main():
    out = config.RESULTS_DIR
    features = feature_columns_from_csv(config.TRAIN_MULTICLASS)
    summary, per_class, coverage = [], [], []

    # ---- v1: re-run Stage A fits with the moved helpers; must match the saved Stage A numbers ----
    print("v1 (train_multiclass.csv), re-run of Stage A fits:")
    v1 = pd.read_csv(config.TRAIN_MULTICLASS)
    X1, y1 = validate_features(v1, features), v1["label"]
    rows, pc = run_three("v1", X1, y1, duplicate_groups(X1))
    stage_a = pd.read_csv(out / "stageA_validation_summary.csv").set_index("fit")
    for r in rows:
        diff = max(abs(r[k] - stage_a.loc[r["fit"], k]) for k in METRICS)
        if diff > 1e-12:
            sys.exit(f"v1 {r['fit']} does not reproduce Stage A (max diff {diff}); refactor changed behaviour")
    print("  -> v1 numbers reproduce results/stageA_validation_summary.csv exactly")
    summary += rows
    per_class += pc

    # ---- v2 ----
    print("\nv2 (train_multiclass_v2.csv):")
    v2 = pd.read_csv(config.TRAIN_MULTICLASS_V2)
    meta = pd.read_csv(config.PROCESSED_DIR / "train_multiclass_v2_meta.csv")
    assert len(meta) == len(v2), "sidecar not aligned with v2 sample"
    X2, y2 = validate_features(v2, features), v2["label"]
    dup2 = duplicate_groups(X2)
    rows, pc = run_three("v2", X2, y2, dup2)
    summary += rows
    per_class += pc

    # (d) block-grouped: only if every class has >= 2 blocks
    blocks = meta["block_id"].to_numpy()
    n_blocks = pd.Series(blocks).groupby(y2.to_numpy()).nunique().sort_index()
    single = sorted(n_blocks[n_blocks < 2].index)
    print(f"\n  blocks per class (v2 train): {n_blocks.to_dict()}")
    coverage.append(n_blocks.rename("groups").to_frame().assign(dataset="v2", split="d_block_grouped",
                                                                 computable=lambda t: t["groups"] >= 2))
    d_row = {"dataset": "v2", "fit": "d_block_grouped_45feat", "n_features": 45}
    if single:
        reason = (f"NOT COMPUTABLE: {len(single)} of {len(n_blocks)} classes have only one contiguous block in raw "
                  f"train, so a block-grouped split puts each of them entirely in train or entirely in validation: "
                  f"{single}")
        print(f"  (d) {reason}")
        d_row["note"] = reason
    else:
        g_tr, g_val = grouped_split(X2, y2, blocks)
        _, m, pc = fit_and_score("v2:d_block_grouped_45feat", X2, y2, g_tr, g_val)
        d_row.update(m)
        per_class += [{**r, "dataset": "v2", "fit": "d_block_grouped_45feat"} for r in pc]
    summary.append(d_row)

    # (e, f) segment-grouped substitute
    seg = segment_groups(meta)
    s_tr, s_val, unsplit = per_class_group_split(y2, seg)
    assert not unsplit, f"classes with a single segment: {unsplit}"
    cov = split_coverage(y2, seg, s_tr, s_val)
    print(f"\n  segment-grouped split ({N_SEGMENTS} contiguous segments per raw block): coverage per class")
    print(cov.to_string())
    coverage.append(cov.assign(dataset="v2", split="e_segment_grouped"))
    seg_leak = int(np.isin(dup2[s_val], dup2[s_tr]).sum())
    for name, Xf in [("e_segment_grouped_45feat", X2), ("f_segment_grouped_noIAT_44feat", X2.drop(columns=["IAT"]))]:
        _, m, pc = fit_and_score(f"v2:{name}", Xf, y2, s_tr, s_val)
        m.update(dataset="v2", fit=name, val_rows_with_vector_in_train=seg_leak,
                 note=f"substitute for (d): groups = {N_SEGMENTS} contiguous segments per raw block")
        summary.append(m)
        per_class += [{**r, "dataset": "v2", "fit": name} for r in pc]

    cols = ["dataset", "fit", "n_features", "n_train", "n_val", *METRICS, "val_rows_with_vector_in_train", "note"]
    pd.DataFrame(summary).reindex(columns=cols).to_csv(out / "stageD0_validation_comparison.csv", index=False)
    pd.DataFrame(per_class).to_csv(out / "stageD0_per_class.csv", index=False)
    pd.concat(coverage).to_csv(out / "stageD0_split_coverage.csv")

    # ---- REPORT ONLY: v2-trained model on v2 test ----
    print("\nREPORT ONLY: RF200 fit on all v2 train, scored on test_multiclass_v2.csv")
    te = pd.read_csv(config.TEST_MULTICLASS_V2)
    model = make_rf().fit(X2, y2)
    pred = model.predict(validate_features(te, features))
    m = evaluate(te["label"], pred)
    mc, pcr, cm = multiclass_metrics(te["label"], pred)
    benign_row = cm.loc[config.BENIGN_LABEL]
    report = {"note": "TEST-SET evaluation for reporting only. No threshold, feature or hyperparameter choice may be "
                      "based on it. Sampled 17,186-row v2 multiclass test subset.",
              "train_file": config.TRAIN_MULTICLASS_V2.name, "test_file": config.TEST_MULTICLASS_V2.name,
              **{k: m[k] for k in METRICS}, "n_test": m["n_val"],
              "benign_predictions": {k: int(v) for k, v in benign_row[benign_row > 0].items()}}
    (out / "stageD0_test_v2_metrics.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    pcr.to_csv(out / "stageD0_test_v2_per_class.csv", float_format="%.4f")
    cm.to_csv(out / "stageD0_test_v2_confusion_matrix.csv")
    print("  " + "  ".join(f"{k} {m[k]:.4f}" for k in METRICS))
    print(f"  benign predicted as: {report['benign_predictions']}")

    print("\nSummary (validation; test row is report-only):")
    table = pd.DataFrame(summary).reindex(columns=["dataset", "fit", *METRICS])
    print(table.to_string(index=False, float_format=lambda v: f"{v:.4f}"))


if __name__ == "__main__":
    main()
