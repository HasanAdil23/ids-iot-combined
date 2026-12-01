import json
import logging
import shutil
import subprocess
import sys

import pytest

from ids.config import MODEL_DIR, REPO_ROOT, TEST_MULTICLASS, TRAIN_MULTICLASS
from ids.model_io import BundleError, load_bundle, load_meta
from ids.schema import feature_columns_from_csv, feature_hash, validate_features

REAL_BUNDLE = "rf200_full"


# ---------- tiny fixture bundle (always runs) ----------

def test_tiny_bundle_roundtrip(tiny_bundle_dir, test_rows):
    bundle = load_bundle("tiny", model_dir=tiny_bundle_dir)
    assert bundle.feature_columns == feature_columns_from_csv(TRAIN_MULTICLASS)
    preds = bundle.model.predict(validate_features(test_rows, bundle.feature_columns))
    assert len(preds) == 20


def test_tampered_model_file_raises(tiny_bundle_dir, tmp_path):
    for f in tiny_bundle_dir.iterdir():
        shutil.copy(f, tmp_path / f.name)
    with open(tmp_path / "tiny.joblib", "ab") as f:
        f.write(b"tampered")
    with pytest.raises(BundleError, match="hash mismatch"):
        load_bundle("tiny", model_dir=tmp_path)


def test_sklearn_version_mismatch_warns(tiny_bundle_dir, tmp_path, caplog):
    for f in tiny_bundle_dir.iterdir():
        shutil.copy(f, tmp_path / f.name)
    meta_path = tmp_path / "tiny.meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta["versions"]["sklearn"] = "0.0.1-fake"
    meta_path.write_text(json.dumps(meta), encoding="utf-8")

    with caplog.at_level(logging.WARNING, logger="ids.model_io"):
        load_bundle("tiny", model_dir=tmp_path)
    assert any("sklearn" in r.message and "0.0.1-fake" in r.message for r in caplog.records)


def test_meta_feature_list_tampered_raises(tiny_bundle_dir, tmp_path):
    for f in tiny_bundle_dir.iterdir():
        shutil.copy(f, tmp_path / f.name)
    meta_path = tmp_path / "tiny.meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    cols = meta["feature_columns"]
    cols[0], cols[1] = cols[1], cols[0]  # swap two columns but keep the old hash
    meta_path.write_text(json.dumps(meta), encoding="utf-8")
    with pytest.raises(BundleError):
        load_bundle("tiny", model_dir=tmp_path)


# ---------- real exported bundle ----------

def _require_meta():
    if not (MODEL_DIR / f"{REAL_BUNDLE}.meta.json").exists():
        pytest.skip(f"{REAL_BUNDLE}.meta.json not found; run scripts/export_ids_model.py first")


def _require_model():
    _require_meta()
    if not (MODEL_DIR / f"{REAL_BUNDLE}.joblib").exists():
        pytest.skip(f"{REAL_BUNDLE}.joblib not found (gitignored); run scripts/export_ids_model.py first")


def test_real_meta_hash_matches_processed_files():
    _require_meta()
    meta = load_meta(REAL_BUNDLE)
    for path in (TRAIN_MULTICLASS, TEST_MULTICLASS):
        assert feature_hash(feature_columns_from_csv(path)) == meta["feature_hash_sha256"], path.name
    assert meta["n_features"] == 45
    assert len(meta["classes"]) == 18


def test_real_bundle_fresh_process_matches_in_process(test_rows):
    _require_model()
    bundle = load_bundle(REAL_BUNDLE)
    in_process = list(bundle.model.predict(validate_features(test_rows, bundle.feature_columns)))

    code = (
        "import json, pandas as pd\n"
        "from ids.config import TEST_MULTICLASS\n"
        "from ids.model_io import load_bundle\n"
        "from ids.schema import validate_features\n"
        f"b = load_bundle({REAL_BUNDLE!r})\n"
        "df = pd.read_csv(TEST_MULTICLASS, nrows=20)\n"
        "print(json.dumps(list(b.model.predict(validate_features(df, b.feature_columns)))))\n"
    )
    result = subprocess.run([sys.executable, "-c", code], cwd=REPO_ROOT,
                            capture_output=True, text=True, timeout=300)
    assert result.returncode == 0, result.stderr
    fresh = json.loads(result.stdout.strip().splitlines()[-1])
    assert fresh == in_process
