"""Stage D0: do raw train and raw test look like different capture sessions? (report only; no model choice made here)

Checks
  (a) file order: contiguous label blocks per class in each raw file; and how much of the class the old v1
      "first N rows" rule covered (blocks spanned, share of the class's raw rows)
  (b) exact overlap: raw test rows whose exact 45-feature vector (64-bit hash) also occurs in raw train
  (c) IAT shift: per-class IAT quantiles, v2 train vs v2 test, KS statistic
  (d) adversarial validation: RF trained to tell v2-train rows from v2-test rows, 5-fold CV ROC AUC, per class and
      overall, with 45 features and without IAT. AUC ~0.5 = indistinguishable, ~1.0 = clearly different
  (e) IAT vs position: Spearman correlation between IAT and raw row position inside each class's largest train block
      (a clock-like feature rises with position)

Inputs: data/processed/ciciomt2024/v2_scan_{train,test}.npz, *_multiclass_v2.csv, *_multiclass_v2_meta.csv
Outputs: results/stageD0_blocks.csv, stageD0_overlap.csv, stageD0_iat_shift.csv, stageD0_adversarial_auc.csv,
         stageD0_iat_position.csv
Run:  conda run -n ciciomt python scripts/check_sessions.py
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import ks_2samp, spearmanr
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.metrics import roc_auc_score

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ids import config  # noqa: E402
from ids.schema import feature_columns_from_csv  # noqa: E402

V1_CAPS = {"train": 5000, "test": 1000}
ADV_PARAMS = {"n_estimators": 100, "random_state": config.RANDOM_STATE, "n_jobs": -1}


def load_scan(split):
    z = np.load(config.PROCESSED_DIR / f"v2_scan_{split}.npz", allow_pickle=False)
    return list(z["label_names"]), z["label_codes"], z["row_hashes"]


def block_table(split, names, codes):
    change = np.r_[True, codes[1:] != codes[:-1]]
    block = np.cumsum(change) - 1
    lengths = np.bincount(block)
    block_label = np.array(names)[codes[change]]
    rows = []
    for code, name in enumerate(names):
        lens = lengths[block_label == name]
        first = np.flatnonzero(codes == code)[: V1_CAPS[split]]  # what the v1 "first N rows" rule took
        rows.append({"split": split, "label": name, "raw_rows": int(lens.sum()), "blocks": len(lens),
                     "median_block_len": float(np.median(lens)), "max_block_len": int(lens.max()),
                     "v1_blocks_spanned": int(len(np.unique(block[first]))),
                     "v1_share_of_class": round(len(first) / lens.sum(), 4)})
    return pd.DataFrame(rows)


def overlap_table(train_scan, test_scan):
    tr_names, tr_codes, tr_hash = train_scan
    te_names, te_codes, te_hash = test_scan
    in_train_any = np.isin(te_hash, tr_hash)
    rows = []
    for code, name in enumerate(te_names):
        mask = te_codes == code
        same = tr_hash[tr_codes == tr_names.index(name)] if name in tr_names else np.array([], dtype=np.uint64)
        rows.append({"label": name, "test_raw_rows": int(mask.sum()),
                     "in_raw_train_any_class": int(in_train_any[mask].sum()),
                     "in_raw_train_same_class": int(np.isin(te_hash[mask], same).sum()),
                     "share_in_train": round(float(in_train_any[mask].mean()), 4)})
    return pd.DataFrame(rows)


def iat_table(tr, te):
    rows = []
    for name in sorted(tr["label"].unique()):
        a = tr.loc[tr["label"] == name, "IAT"]
        b = te.loc[te["label"] == name, "IAT"]
        ks = ks_2samp(a, b)
        rows.append({"label": name,
                     "train_q25": a.quantile(0.25), "train_median": a.median(), "train_q75": a.quantile(0.75),
                     "test_q25": b.quantile(0.25), "test_median": b.median(), "test_q75": b.quantile(0.75),
                     "ks_statistic": ks.statistic, "ks_pvalue": ks.pvalue,
                     "test_share_inside_train_range": float(((b >= a.min()) & (b <= a.max())).mean())})
    return pd.DataFrame(rows)


def adversarial_auc(X, is_test):
    """5-fold CV ROC AUC of an RF separating train rows (0) from test rows (1)."""
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=config.RANDOM_STATE)
    proba = cross_val_predict(RandomForestClassifier(**ADV_PARAMS), X, is_test, cv=cv, method="predict_proba")[:, 1]
    return roc_auc_score(is_test, proba)


def adversarial_table(tr, te, features):
    both = pd.concat([tr.assign(_is_test=0), te.assign(_is_test=1)], ignore_index=True)
    no_iat = [f for f in features if f != "IAT"]
    rows = []
    for name in ["(all classes)"] + sorted(both["label"].unique()):
        part = both if name == "(all classes)" else both[both["label"] == name]
        y = part["_is_test"].to_numpy()
        rows.append({"label": name, "train_rows": int((y == 0).sum()), "test_rows": int((y == 1).sum()),
                     "auc_45feat": adversarial_auc(part[features], y),
                     "auc_no_iat": adversarial_auc(part[no_iat], y)})
        print(f"  {name:<20} AUC 45 feat {rows[-1]['auc_45feat']:.3f}   no IAT {rows[-1]['auc_no_iat']:.3f}")
    model = RandomForestClassifier(**ADV_PARAMS).fit(both[features], both["_is_test"])
    top = pd.Series(model.feature_importances_, index=features).sort_values(ascending=False).head(8)
    return pd.DataFrame(rows), top


def iat_position_table(tr, meta):
    df = tr.assign(raw_row_index=meta["raw_row_index"].to_numpy(), block_id=meta["block_id"].to_numpy())
    rows = []
    for name, g in df.groupby("label"):
        largest = g["block_id"].value_counts().idxmax()
        b = g[g["block_id"] == largest]
        rho = spearmanr(b["raw_row_index"], b["IAT"]).statistic if len(b) > 2 else np.nan
        rows.append({"label": name, "block_id": int(largest), "rows": len(b), "spearman_iat_vs_position": rho})
    return pd.DataFrame(rows)


def main():
    out = config.RESULTS_DIR
    features = feature_columns_from_csv(config.TRAIN_MULTICLASS)
    train_scan, test_scan = load_scan("train"), load_scan("test")

    blocks = pd.concat([block_table("train", *train_scan[:2]), block_table("test", *test_scan[:2])])
    blocks.to_csv(out / "stageD0_blocks.csv", index=False)
    print("(a) blocks per class:\n" + blocks.pivot(index="label", columns="split", values="blocks").to_string())
    print("    v1 first-N rule: blocks spanned / share of class (train):")
    print(blocks[blocks.split == "train"][["label", "v1_blocks_spanned", "v1_share_of_class"]].to_string(index=False))

    overlap = overlap_table(train_scan, test_scan)
    overlap.to_csv(out / "stageD0_overlap.csv", index=False)
    print("\n(b) raw test rows with exact vector in raw train:\n" + overlap.to_string(index=False))
    print(f"    total {overlap['in_raw_train_any_class'].sum():,} / {overlap['test_raw_rows'].sum():,}")

    tr = pd.read_csv(config.TRAIN_MULTICLASS_V2)
    te = pd.read_csv(config.TEST_MULTICLASS_V2)
    meta = pd.read_csv(config.PROCESSED_DIR / "train_multiclass_v2_meta.csv")

    iat = iat_table(tr, te)
    iat.to_csv(out / "stageD0_iat_shift.csv", index=False)
    print("\n(c) IAT medians and KS, v2 train vs v2 test:")
    print(iat[["label", "train_median", "test_median", "ks_statistic", "test_share_inside_train_range"]]
          .to_string(index=False, float_format=lambda v: f"{v:,.4g}"))

    print("\n(d) adversarial validation (5-fold CV AUC, train vs test):")
    adv, top = adversarial_table(tr, te, features)
    adv.to_csv(out / "stageD0_adversarial_auc.csv", index=False)
    print("    top features separating train from test (all classes, 45 feat):")
    print(top.round(4).to_string())

    pos = iat_position_table(tr, meta)
    pos.to_csv(out / "stageD0_iat_position.csv", index=False)
    print("\n(e) Spearman(IAT, raw row position) inside each class's largest train block:")
    print(pos.to_string(index=False, float_format=lambda v: f"{v:.3f}"))


if __name__ == "__main__":
    main()
