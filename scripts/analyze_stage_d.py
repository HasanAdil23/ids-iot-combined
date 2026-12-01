"""Stage D: feature time/session dependence, feature-set ablation, benign vs ARP Spoofing.

Everything model-related uses v2 TRAIN only, split by the ADR-009 segment-grouped method (10 contiguous segments per
raw block; per class a seeded 20% of segments go to validation). test_multiclass_v2.csv is read ONLY in part
`iat`, and only its IAT column, as a provenance check (where in time the test rows sit). No model or choice uses it.

Analysis-only fits: nothing is saved or exported, no bundle changes.

Parts
  iat      decode IAT as a capture timestamp (IAT * 10 = Unix seconds for the window-10 classes)
           -> results/stageD_iat_decoded.csv
  drift    per feature: within-class KS (train segments vs validation segments) and Spearman with raw row position
           inside each raw block -> results/stageD_time_dependence.csv
  ablation RF200 on train segments, scored on validation segments, for several feature sets
           -> results/stageD_ablation.csv, results/stageD_ablation_per_class.csv
  arp      benign vs ARP Spoofing on the validation segments: per-feature distributions, binary separability (ROC AUC
           of a benign-vs-ARP RF fit on train segments), duplicate / nearest-neighbour overlap
           -> results/stageD_arp_features.csv, results/stageD_arp_separability.csv, results/stageD_arp_overlap.csv

Run:  conda run -n ciciomt python scripts/analyze_stage_d.py [--parts iat drift ablation arp]
"""

import argparse
import datetime as dt
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import ks_2samp, spearmanr
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import roc_auc_score
from sklearn.neighbors import NearestNeighbors
from sklearn.preprocessing import StandardScaler

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ids import config  # noqa: E402
from ids.schema import feature_columns_from_csv, validate_features  # noqa: E402
from ids.training import fit_and_score, per_class_group_split, segment_groups  # noqa: E402

ARP_LABEL = "ARP Spoofing"
OUT = config.RESULTS_DIR

# Feature classes from docs/FEATURES.md ("Time / session dependence"). Keep the two in sync.
#   (b) depends on the capture clock, on flow/capture-file state accumulated since capture start, on extractor
#       batching, or is a lab-device fingerprint (TTL)
CLASS_B = ["IAT", "Header_Length", "Duration", "ack_count", "syn_count", "fin_count", "rst_count", "Number", "Weight"]
#   (c) behavioural in principle, but the flow/window scope or exact formula for CICIoMT2024 is unsourced
CLASS_C = ["Rate", "Srate", "Drate", "Tot sum", "Min", "Max", "AVG", "Std", "Magnitue", "Radius", "Covariance",
           "Variance"]
# everything else is (a): per-packet TCP flags, protocol indicators, Protocol Type and packet length (Tot size),
# averaged over the packet window


def class_a(features):
    return [f for f in features if f not in CLASS_B and f not in CLASS_C]


def load_v2_split():
    features = feature_columns_from_csv(config.TRAIN_MULTICLASS_V2)
    df = pd.read_csv(config.TRAIN_MULTICLASS_V2)
    meta = pd.read_csv(config.PROCESSED_DIR / "train_multiclass_v2_meta.csv")
    assert len(meta) == len(df), "sidecar not aligned with v2 sample"
    X, y = validate_features(df, features), df["label"]
    tr, val, unsplit = per_class_group_split(y, segment_groups(meta))
    assert not unsplit, unsplit
    return features, X, y, meta, tr, val


def utc(seconds):
    return dt.datetime.fromtimestamp(seconds, dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def part_iat(y):
    """IAT values above 1e6 decoded as IAT * 10 = Unix time (window-10 classes). Flood classes are listed with their
    raw values only: their windows are larger and no single factor is sourced, so they are not decoded."""
    rows = []
    for split, path in [("train", config.TRAIN_MULTICLASS_V2), ("test", config.TEST_MULTICLASS_V2)]:
        d = pd.read_csv(path, usecols=["IAT", "label"])
        for lab, g in d.groupby("label"):
            big = g.loc[g["IAT"] > 1e6, "IAT"]
            row = {"split": split, "label": lab, "n": len(g), "frac_iat_gt_1e6": round(len(big) / len(g), 4),
                   "iat_small_median": g.loc[g["IAT"] <= 1e6, "IAT"].median(),
                   "iat_big_min": big.min(), "iat_big_max": big.max()}
            if len(big) and big.median() > 1.5e8:  # window-10 classes
                row.update(decoded_start_utc=utc(big.min() * 10), decoded_end_utc=utc(big.max() * 10),
                           decoded_span_hours=round((big.max() - big.min()) * 10 / 3600, 3))
            rows.append(row)
    out = pd.DataFrame(rows)
    out.to_csv(OUT / "stageD_iat_decoded.csv", index=False)
    print(out.to_string(index=False))


def part_drift(features, X, y, meta, tr, val):
    rows = []
    blocks = meta["block_id"].to_numpy()
    pos = meta["raw_row_index"].to_numpy()
    yv = y.to_numpy()
    is_tr = np.zeros(len(y), bool)
    is_tr[tr] = True
    for f in features:
        x = X[f].to_numpy()
        ks, rho = [], []
        for lab in np.unique(yv):
            m = yv == lab
            a, b = x[m & is_tr], x[m & ~is_tr]
            ks.append(ks_2samp(a, b).statistic if np.ptp(x[m]) > 0 else 0.0)
        for blk in np.unique(blocks):
            m = blocks == blk
            if m.sum() >= 200 and np.ptp(x[m]) > 0:
                rho.append(abs(spearmanr(x[m], pos[m]).statistic))
        rows.append({"feature": f, "ks_trainseg_vs_valseg_median": np.median(ks), "ks_trainseg_vs_valseg_max": max(ks),
                     "abs_spearman_vs_position_median": np.median(rho) if rho else np.nan,
                     "abs_spearman_vs_position_max": max(rho) if rho else np.nan, "n_blocks_used": len(rho),
                     "feature_class": "b" if f in CLASS_B else ("c" if f in CLASS_C else "a")})
    out = pd.DataFrame(rows).sort_values("ks_trainseg_vs_valseg_median", ascending=False)
    out.to_csv(OUT / "stageD_time_dependence.csv", index=False, float_format="%.4f")
    print(out.to_string(index=False, float_format=lambda v: f"{v:.3f}"))


def feature_sets(features):
    return {
        "all_45": features,
        "no_IAT": [f for f in features if f != "IAT"],
        "no_IAT_Rate_Srate": [f for f in features if f not in ("IAT", "Rate", "Srate")],
        "no_class_b": [f for f in features if f not in CLASS_B],
        "class_a_only": class_a(features),
    }


def part_ablation(features, X, y, tr, val):
    summary, per_class = [], []
    for name, cols in feature_sets(features).items():
        model, m, pc = fit_and_score(name, X[cols], y, tr, val)
        pred = model.predict(X.iloc[val][cols])
        is_benign = y.iloc[val].to_numpy() == config.BENIGN_LABEL
        m["benign_pred_as_arp"] = int((pred[is_benign] == ARP_LABEL).sum())
        m["n_benign_val"] = int(is_benign.sum())
        m["features"] = ";".join(cols)
        summary.append(m)
        per_class += pc
    cols = ["fit", "n_features", "n_train", "n_val", "accuracy", "macro_f1", "benign_fpr", "attack_detection_rate",
            "benign_pred_as_arp", "n_benign_val", "fit_seconds", "features"]
    pd.DataFrame(summary)[cols].to_csv(OUT / "stageD_ablation.csv", index=False, float_format="%.4f")
    pd.DataFrame(per_class).to_csv(OUT / "stageD_ablation_per_class.csv", index=False, float_format="%.4f")


def part_arp(features, X, y, tr, val):
    lab = y.to_numpy()
    sel = np.isin(lab, [config.BENIGN_LABEL, ARP_LABEL])
    tr_m = np.zeros(len(y), bool)
    tr_m[tr] = True
    val_m = np.zeros(len(y), bool)
    val_m[val] = True
    ben_v, arp_v = X[sel & val_m & (lab == config.BENIGN_LABEL)], X[sel & val_m & (lab == ARP_LABEL)]
    ben_t = X[sel & tr_m & (lab == config.BENIGN_LABEL)]

    # per-feature distributions on validation segments
    rows = []
    for f in features:
        a, b = ben_v[f], arp_v[f]
        rows.append({"feature": f, "benign_median": a.median(), "benign_q25": a.quantile(.25),
                     "benign_q75": a.quantile(.75), "arp_median": b.median(), "arp_q25": b.quantile(.25),
                     "arp_q75": b.quantile(.75), "benign_frac_nonzero": (a != 0).mean(),
                     "arp_frac_nonzero": (b != 0).mean(),
                     "ks": ks_2samp(a, b).statistic if pd.concat([a, b]).nunique() > 1 else 0.0})
    feat = pd.DataFrame(rows).sort_values("ks", ascending=False)
    feat.to_csv(OUT / "stageD_arp_features.csv", index=False, float_format="%.6g")
    print(feat.head(20).to_string(index=False, float_format=lambda v: f"{v:.4g}"))

    # binary separability: RF fit on train segments (benign + ARP only), ROC AUC on validation segments
    y_bin = (lab == ARP_LABEL).astype(int)
    sets = {"all_45": features, "no_IAT": [f for f in features if f != "IAT"], "class_a_only": class_a(features)}
    sep = []
    for name, cols in sets.items():
        rf = RandomForestClassifier(n_estimators=200, random_state=config.RANDOM_STATE, n_jobs=-1)
        rf.fit(X.loc[sel & tr_m, cols], y_bin[sel & tr_m])
        p = rf.predict_proba(X.loc[sel & val_m, cols])[:, 1]
        yt = y_bin[sel & val_m]
        pred = p >= 0.5
        sep.append({"features": name, "n_features": len(cols), "val_roc_auc": roc_auc_score(yt, p),
                    "benign_pred_arp_rate": pred[yt == 0].mean(), "arp_recall": pred[yt == 1].mean(),
                    "n_val_benign": int((yt == 0).sum()), "n_val_arp": int((yt == 1).sum()),
                    "top5_importances": ";".join(f"{c}={v:.3f}" for c, v in sorted(
                        zip(cols, rf.feature_importances_), key=lambda t: -t[1])[:5])})
    sep = pd.DataFrame(sep)
    sep.to_csv(OUT / "stageD_arp_separability.csv", index=False, float_format="%.4f")
    print(sep.to_string(index=False))

    # overlap: exact duplicates, and nearest-neighbour distance to benign train rows (standardised, no IAT)
    cols = [f for f in features if f != "IAT"]
    ben_all = X.loc[lab == config.BENIGN_LABEL, cols]
    keys = set(map(tuple, ben_all.to_numpy()))
    exact = int(sum(tuple(r) in keys for r in arp_v[cols].to_numpy()))
    sc = StandardScaler().fit(ben_t[cols])
    nn = NearestNeighbors(n_neighbors=1).fit(sc.transform(ben_t[cols]))
    d_ben = nn.kneighbors(sc.transform(ben_v[cols]))[0][:, 0]
    d_arp = nn.kneighbors(sc.transform(arp_v[cols]))[0][:, 0]
    ref = np.median(d_ben)
    overlap = pd.DataFrame([{
        "n_val_arp": len(arp_v), "arp_val_exact_dup_of_any_benign_row": exact,
        "benign_val_nn_dist_median": ref, "arp_val_nn_dist_median": np.median(d_arp),
        "arp_val_frac_within_benign_median_nn_dist": (d_arp <= ref).mean(),
        "benign_val_frac_within_benign_median_nn_dist": (d_ben <= ref).mean(),
        "arp_val_frac_ARP_flag_nonzero": (arp_v["ARP"] != 0).mean(),
        "benign_val_frac_ARP_flag_nonzero": (ben_v["ARP"] != 0).mean(),
        "note": "NN distance = Euclidean on features standardised on benign train segments, 44 features (no IAT)",
    }])
    overlap.to_csv(OUT / "stageD_arp_overlap.csv", index=False, float_format="%.4f")
    print(overlap.T.to_string())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--parts", nargs="+", default=["iat", "drift", "ablation", "arp"],
                    choices=["iat", "drift", "ablation", "arp"])
    args = ap.parse_args()
    features, X, y, meta, tr, val = load_v2_split()
    print(f"v2 train {len(y)} rows; segment-grouped split: {len(tr)} train / {len(val)} validation\n")
    if "iat" in args.parts:
        print("== IAT decode"); part_iat(y)
    if "drift" in args.parts:
        print("\n== drift"); part_drift(features, X, y, meta, tr, val)
    if "ablation" in args.parts:
        print("\n== ablation"); part_ablation(features, X, y, tr, val)
    if "arp" in args.parts:
        print("\n== ARP vs benign"); part_arp(features, X, y, tr, val)


if __name__ == "__main__":
    main()
