"""Save and load a model bundle: <name>.joblib (the model) plus <name>.meta.json (the contract and provenance).

load_bundle() fails loudly if the model file was changed, or if its feature list or classes disagree with the
metadata. A different library version only logs a warning, because sklearn models usually still load, but
the warning must be visible.
"""

import hashlib
import json
import logging
import platform
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn

from ids.config import MODEL_DIR
from ids.schema import feature_hash

logger = logging.getLogger(__name__)


class BundleError(RuntimeError):
    """Raised when a bundle is missing, tampered with, or inconsistent with its metadata."""


@dataclass
class Bundle:
    model: object
    meta: dict
    feature_columns: list
    path: Path


def file_sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def library_versions():
    return {
        "python": platform.python_version(),
        "sklearn": sklearn.__version__,
        "pandas": pd.__version__,
        "numpy": np.__version__,
        "joblib": joblib.__version__,
    }


def _paths(name_or_path, model_dir):
    p = Path(name_or_path)
    if p.suffix != ".joblib":
        p = Path(model_dir) / f"{name_or_path}.joblib"
    return p, p.with_name(p.stem + ".meta.json")


def save_bundle(model, name, extra_meta=None, model_dir=MODEL_DIR):
    """Write <model_dir>/<name>.joblib (compress=3) and <name>.meta.json. Returns (model_path, meta_path, meta).

    The model must have been fitted on a DataFrame, so that sklearn recorded feature_names_in_.
    That recorded list becomes the contract.
    """
    if not hasattr(model, "feature_names_in_"):
        raise BundleError("Model has no feature_names_in_; fit it on a pandas DataFrame.")

    model_dir = Path(model_dir)
    model_dir.mkdir(parents=True, exist_ok=True)
    model_path, meta_path = _paths(name, model_dir)

    joblib.dump(model, model_path, compress=3)

    columns = [str(c) for c in model.feature_names_in_]
    meta = {
        "name": name,
        "feature_columns": columns,
        "n_features": len(columns),
        "feature_hash_sha256": feature_hash(columns),
        "classes": [str(c) for c in model.classes_],
        "model_class": type(model).__name__,
        "hyperparameters": {k: v for k, v in model.get_params().items() if _is_jsonable(v)},
        "versions": library_versions(),
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "model_file": model_path.name,
        "model_sha256": file_sha256(model_path),
        "model_size_mb": round(model_path.stat().st_size / 1e6, 2),
    }
    meta.update(extra_meta or {})

    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)
    return model_path, meta_path, meta


def load_meta(name_or_path, model_dir=MODEL_DIR):
    _, meta_path = _paths(name_or_path, model_dir)
    if not meta_path.exists():
        raise BundleError(f"Metadata file not found: {meta_path}")
    with open(meta_path, encoding="utf-8") as f:
        return json.load(f)


def load_bundle(name_or_path, model_dir=MODEL_DIR):
    """Load and verify a bundle. Raises BundleError on any integrity or contract mismatch."""
    model_path, _ = _paths(name_or_path, model_dir)
    meta = load_meta(name_or_path, model_dir)
    if not model_path.exists():
        raise BundleError(f"Model file not found: {model_path}")

    actual_sha = file_sha256(model_path)
    if actual_sha != meta["model_sha256"]:
        raise BundleError(
            f"Model file hash mismatch for {model_path.name}: "
            f"file {actual_sha[:12]}..., metadata {meta['model_sha256'][:12]}..."
        )

    _warn_on_version_mismatch(meta.get("versions", {}))

    model = joblib.load(model_path)
    columns = list(meta["feature_columns"])

    if feature_hash(columns) != meta["feature_hash_sha256"]:
        raise BundleError("Metadata feature list does not match its own feature_hash_sha256.")
    if [str(c) for c in model.feature_names_in_] != columns:
        raise BundleError("Model feature_names_in_ differs from metadata feature_columns (order or names).")
    if [str(c) for c in model.classes_] != list(meta["classes"]):
        raise BundleError("Model classes_ differ from metadata classes.")

    return Bundle(model=model, meta=meta, feature_columns=columns, path=model_path)


def _warn_on_version_mismatch(saved):
    current = library_versions()
    for lib in ("sklearn", "numpy", "pandas", "joblib"):
        if lib in saved and saved[lib] != current[lib]:
            logger.warning(
                "Library version mismatch for %s: bundle saved with %s, running %s. "
                "Predictions may differ; re-export the bundle if in doubt.",
                lib, saved[lib], current[lib],
            )


def _is_jsonable(value):
    try:
        json.dumps(value)
        return True
    except TypeError:
        return False
