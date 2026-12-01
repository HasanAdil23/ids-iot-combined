"""Paths and constants for the IDS. All paths are relative to the repo root, never hard-coded drive letters."""

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

PROCESSED_DIR = REPO_ROOT / "data" / "processed" / "ciciomt2024"
TRAIN_MULTICLASS = PROCESSED_DIR / "train_multiclass.csv"
TEST_MULTICLASS = PROCESSED_DIR / "test_multiclass.csv"

# Stage D0: raw files (read-only, chunked) and the seeded random v2 samples built from them.
RAW_DIR = REPO_ROOT / "data" / "raw" / "kaggle_ciciomt2024"
RAW_TRAIN = RAW_DIR / "train.csv"
RAW_TEST = RAW_DIR / "test.csv"
TRAIN_MULTICLASS_V2 = PROCESSED_DIR / "train_multiclass_v2.csv"
TEST_MULTICLASS_V2 = PROCESSED_DIR / "test_multiclass_v2.csv"

MODEL_DIR = REPO_ROOT / "models"
RESULTS_DIR = REPO_ROOT / "results"

RANDOM_STATE = 42

# Columns in the processed CSVs that are targets, not model inputs.
# These are the only extra columns validate_features() is allowed to drop.
LABEL_COLUMNS = ("label", "binary_label")

BENIGN_LABEL = "benign"

# Model bundles. v1 = fit on the first-N v1 sample (ADR-002); v2 = fit on the seeded random v2 sample (ADR-010).
V1_BUNDLE = "rf200_full"
V2_BUNDLE = "rf200_v2_full"
DEFAULT_BUNDLE = V2_BUNDLE

# Replay datasets: each pairs a bundle with the test sample of the same sampling version. Default v2 (ADR-010).
REPLAY_DATASETS = {
    "v2": {"bundle": V2_BUNDLE, "data": PROCESSED_DIR / "test_multiclass_v2.csv"},
    "v1": {"bundle": V1_BUNDLE, "data": TEST_MULTICLASS},
}
DEFAULT_REPLAY_DATASET = "v2"

# Alert policy (docs/DECISIONS.md ADR-004).
#   "predicted_attack"        -> alert when the predicted class is not benign (default, used for the replay demo)
#   "attack_proba_threshold"  -> alert when 1 - P(benign) >= MIN_ATTACK_PROBA
# Probabilities are uncalibrated model scores, not trustworthy confidences.
ALERT_POLICIES = ("predicted_attack", "attack_proba_threshold")
ALERT_POLICY = "predicted_attack"
# PROVISIONAL (ADR-004): chosen on validation only; revisit after Stage D0. Used only by "attack_proba_threshold".
# This is the ALERT threshold. IPS blocking (Stage G) will use its own, stricter rule.
MIN_ATTACK_PROBA = 0.70

# Inference threads (ADR-005): single-threaded is faster for every batch size we measured and is closer to the Pi.
INFERENCE_N_JOBS = 1

# Run modes (CLAUDE.md rule 4). Every alert, log line and report carries one of these.
MODE_REPLAY = "REPLAY"
MODE_LIVE = "LIVE"  # not implemented yet (Stage E)

# Stage C replay outputs. Alert logs are gitignored; only small eval reports are committed.
ALERTS_DB = RESULTS_DIR / "ids_alerts.sqlite"
ALERTS_CSV_DIR = RESULTS_DIR
SCENARIO_DIR = REPO_ROOT / "scenarios"
