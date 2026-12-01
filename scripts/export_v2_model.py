"""Export rf200_v2_full: RF200 (same settings as Stage A) fit on all of train_multiclass_v2.csv (ADR-010).

The v1 bundle rf200_full is kept unchanged. The test file is not read here.

Validation metrics in the metadata come from the ADR-009 validation method (segment-grouped split on v2 train),
copied from results/stageD0_validation_comparison.csv (fit e_segment_grouped_45feat), which was made by
scripts/compare_v2_validation.py with the same RF settings. This model itself saw all v2 train rows, so it has no own
validation score.

Outputs: models/rf200_v2_full.joblib (gitignored) + models/rf200_v2_full.meta.json
Run:  conda run -n ciciomt python scripts/export_v2_model.py
"""

import json
import sys
import time
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ids import config  # noqa: E402
from ids.model_io import file_sha256, save_bundle  # noqa: E402
from ids.schema import feature_columns_from_csv, feature_hash, validate_features  # noqa: E402
from ids.training import make_rf  # noqa: E402

VALIDATION_FIT = "e_segment_grouped_45feat"


def main():
    features = feature_columns_from_csv(config.TRAIN_MULTICLASS_V2)
    if feature_hash(features) != feature_hash(feature_columns_from_csv(config.TRAIN_MULTICLASS)):
        sys.exit("v2 feature columns differ from the v1 contract")
    df = pd.read_csv(config.TRAIN_MULTICLASS_V2)
    X, y = validate_features(df, features), df["label"]
    print(f"Loaded {config.TRAIN_MULTICLASS_V2.name}: {len(df)} rows, {len(features)} features")

    comparison = pd.read_csv(config.RESULTS_DIR / "stageD0_validation_comparison.csv")
    row = comparison[(comparison["dataset"] == "v2") & (comparison["fit"] == VALIDATION_FIT)].iloc[0]
    val_metrics = {k: float(row[k]) for k in ("accuracy", "macro_precision", "macro_recall", "macro_f1",
                                              "benign_fpr", "attack_detection_rate")}
    val_metrics["n_val"] = int(row["n_val"])

    manifest = json.loads((config.RESULTS_DIR / "stageD0_manifest.json").read_text(encoding="utf-8"))

    start = time.time()
    model = make_rf().fit(X, y)
    print(f"Fitted in {time.time() - start:.1f} s")

    _, _, meta = save_bundle(model, config.V2_BUNDLE, {
        "bundle_role": "deployable",
        "training_file": config.TRAIN_MULTICLASS_V2.name,
        "training_file_rows": len(df),
        "training_file_sha256": file_sha256(config.TRAIN_MULTICLASS_V2),
        "rows_used_for_fit": len(df),
        "sampling": {"version": "v2", "method": manifest["train"]["method"], "seed": manifest["train"]["seed"],
                     "manifest": "results/stageD0_manifest.json", "adr": "ADR-008"},
        "validation_method": "segment-grouped split on v2 train (ADR-009): each raw block cut into 10 contiguous "
                             "segments; per class a seeded 20% of segments held out. Holds out capture segments, "
                             "not sessions; optimistic versus a different capture.",
        "validation_metrics": val_metrics,
        "validation_metrics_source": f"results/stageD0_validation_comparison.csv, fit {VALIDATION_FIT} (same RF "
                                     "settings, fit on the segment-grouped train part); this model saw all rows",
        "sibling_bundles": [config.V1_BUNDLE, config.V2_BUNDLE],
        "notes": "Offline, sampled data. Probabilities are NOT calibrated. Still uses IAT (Stage D decision pending).",
    })
    print(f"Saved models/{meta['model_file']}: {meta['model_size_mb']} MB, sha256 {meta['model_sha256'][:12]}...")
    print(f"Validation (ADR-009 split, from {VALIDATION_FIT}): macro F1 {val_metrics['macro_f1']:.4f}, "
          f"benign FPR {val_metrics['benign_fpr']:.4f}")


if __name__ == "__main__":
    main()
