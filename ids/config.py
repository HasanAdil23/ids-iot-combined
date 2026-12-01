"""Paths and constants for the IDS. All paths are relative to the repo root, never hard-coded drive letters."""

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

PROCESSED_DIR = REPO_ROOT / "data" / "processed" / "ciciomt2024"
TRAIN_MULTICLASS = PROCESSED_DIR / "train_multiclass.csv"
TEST_MULTICLASS = PROCESSED_DIR / "test_multiclass.csv"

MODEL_DIR = REPO_ROOT / "models"
RESULTS_DIR = REPO_ROOT / "results"

RANDOM_STATE = 42

# Columns in the processed CSVs that are targets, not model inputs.
# These are the only extra columns validate_features() is allowed to drop.
LABEL_COLUMNS = ("label", "binary_label")

BENIGN_LABEL = "benign"
