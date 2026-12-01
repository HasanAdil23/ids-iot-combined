"""The 45-feature input contract.

The feature list is never typed out by hand. At export time it is read from the training CSV header
(feature_columns_from_csv). After that, it lives in the model bundle's metadata, and validate_features()
checks every input frame against it.
"""

import hashlib

import numpy as np
import pandas as pd

from ids.config import LABEL_COLUMNS


class SchemaError(ValueError):
    """Raised when an input frame does not match the model's feature contract."""


def feature_columns_from_csv(path):
    """Return the feature columns of a processed CSV, in file order (header only, no data rows read)."""
    columns = list(pd.read_csv(path, nrows=0).columns)
    return [c for c in columns if c not in LABEL_COLUMNS]


def feature_hash(columns):
    """SHA-256 of the ordered feature names. Any rename, addition or reorder changes it."""
    return hashlib.sha256("\n".join(columns).encode("utf-8")).hexdigest()


def validate_features(df, feature_columns, droppable=LABEL_COLUMNS):
    """Check df against the contract and return exactly feature_columns, in contract order.

    Raises SchemaError if:
      - a contract column is missing,
      - there is an extra column that is not in `droppable`,
      - a contract column is not numeric (booleans are rejected too),
      - any value is NaN or +/-inf.
    Columns in `droppable` (label, binary_label) are dropped. Nothing else is dropped silently.
    """
    feature_columns = list(feature_columns)
    present = set(df.columns)

    missing = [c for c in feature_columns if c not in present]
    if missing:
        raise SchemaError(f"Missing {len(missing)} feature column(s): {missing}")

    allowed = set(feature_columns) | set(droppable)
    extra = [c for c in df.columns if c not in allowed]
    if extra:
        raise SchemaError(f"Unexpected column(s) not in the contract or drop list: {extra}")

    out = df.loc[:, feature_columns]  # explicit reorder into contract order

    non_numeric = [
        c for c in feature_columns
        if not pd.api.types.is_numeric_dtype(out[c]) or pd.api.types.is_bool_dtype(out[c])
    ]
    if non_numeric:
        raise SchemaError(f"Non-numeric feature column(s): {non_numeric}")

    values = out.to_numpy(dtype=float)
    bad = ~np.isfinite(values)
    if bad.any():
        bad_cols = [feature_columns[i] for i in np.where(bad.any(axis=0))[0]]
        raise SchemaError(f"{int(bad.sum())} NaN/inf value(s) in column(s): {bad_cols}")

    return out
