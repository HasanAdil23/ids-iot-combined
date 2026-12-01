"""Stage D0: seeded random per-class sampling from the raw CICIoMT2024 CSVs, read in chunks and read-only.

Two passes over each raw file:
  pass 1  scan_raw()      reads only what it needs per chunk and records, for every raw row:
                            - the label (as a small integer code)
                            - a 64-bit hash of its 45 feature values (for the train/test exact-overlap check)
                          From the label sequence it derives contiguous BLOCKS: a block is a run of consecutive rows
                          with the same label in raw file order. Block id = a session proxy (it assumes the raw file
                          was built by concatenating captures; check (a) in the session report tests that).
  select  select_rows()   per class, rng.choice() picks min(cap, n_class) raw row positions without replacement.
                          Classes are processed in sorted label order, with one numpy Generator(seed).
  pass 2  extract_rows()  reads the file again and keeps exactly the selected rows.

Outputs (written by scripts/build_v2_samples.py):
  <split>_multiclass_v2.csv       same 46 columns as the raw file + binary_label (same layout as v1), seeded shuffle
  <split>_multiclass_v2_meta.csv  sidecar aligned row by row: raw_row_index, block_id. NOT model input, so the
                                  45-feature contract of the v2 CSV is unchanged.
The selection depends only on the raw file contents and the seed, never on the chunk size.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass
class ScanResult:
    label_names: list          # sorted label strings; codes index into this list
    label_codes: np.ndarray    # int8/int16, one per raw row
    row_hashes: np.ndarray     # uint64, one per raw row (hash of the feature values, label excluded)
    n_rows: int

    def block_ids(self):
        """Block id per raw row: increases by one every time the label changes in file order."""
        codes = self.label_codes
        change = np.empty(len(codes), dtype=bool)
        change[:1] = True
        change[1:] = codes[1:] != codes[:-1]
        return np.cumsum(change) - 1

    def class_counts(self):
        counts = np.bincount(self.label_codes, minlength=len(self.label_names))
        return dict(zip(self.label_names, (int(c) for c in counts)))


def scan_raw(path, feature_columns, label_col="label", chunksize=200_000):
    """Pass 1. Returns a ScanResult. Reads `path` in chunks; never holds the full file in memory."""
    label_parts, hash_parts = [], []
    for chunk in pd.read_csv(path, chunksize=chunksize):
        label_parts.append(chunk[label_col].to_numpy(dtype=object))
        hash_parts.append(pd.util.hash_pandas_object(chunk[list(feature_columns)], index=False).to_numpy())
    labels = np.concatenate(label_parts) if label_parts else np.array([], dtype=object)
    names = sorted(set(labels))
    lookup = {name: i for i, name in enumerate(names)}
    codes = np.fromiter((lookup[x] for x in labels), dtype=np.int16, count=len(labels))
    hashes = np.concatenate(hash_parts) if hash_parts else np.array([], dtype=np.uint64)
    return ScanResult(label_names=names, label_codes=codes, row_hashes=hashes, n_rows=len(labels))


def select_rows(scan, cap, seed):
    """Pick min(cap, n) raw row positions per class with one seeded Generator. Returns sorted raw indices."""
    rng = np.random.default_rng(seed)
    chosen = []
    for code, _name in enumerate(scan.label_names):  # sorted label order -> reproducible
        positions = np.flatnonzero(scan.label_codes == code)
        k = min(cap, len(positions))
        chosen.append(rng.choice(positions, size=k, replace=False))
    return np.sort(np.concatenate(chosen)) if chosen else np.array([], dtype=np.int64)


def extract_rows(path, raw_indices, chunksize=200_000):
    """Pass 2. Return the rows at the given (sorted) raw indices, with a 'raw_row_index' column, in file order."""
    raw_indices = np.asarray(raw_indices)
    parts = []
    offset = 0
    for chunk in pd.read_csv(path, chunksize=chunksize):
        lo, hi = offset, offset + len(chunk)
        offset = hi
        a, b = np.searchsorted(raw_indices, [lo, hi])
        if a == b:
            continue
        local = raw_indices[a:b] - lo
        part = chunk.iloc[local].copy()
        part.insert(0, "raw_row_index", raw_indices[a:b])
        parts.append(part)
    if offset and raw_indices.size and raw_indices[-1] >= offset:
        raise ValueError(f"Selected raw index {raw_indices[-1]} is past the end of {path} ({offset} rows)")
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()


def build_sample(path, feature_columns, cap, seed, label_col="label", benign_label="benign", chunksize=200_000,
                 scan=None):
    """Scan (unless given), select, extract, add binary_label, shuffle with the seed.

    Returns (sample_df, sidecar_df, scan). sample_df has the raw columns + binary_label; sidecar_df is aligned with
    it row by row and holds raw_row_index and block_id.
    """
    if scan is None:
        scan = scan_raw(path, feature_columns, label_col, chunksize)
    idx = select_rows(scan, cap, seed)
    rows = extract_rows(path, idx, chunksize)

    block = scan.block_ids()
    rows["block_id"] = block[rows["raw_row_index"].to_numpy()]
    rows["binary_label"] = (rows[label_col] != benign_label).astype(int)

    # Seeded shuffle, separate Generator stream so it doesn't depend on the selection draws.
    order = np.random.default_rng(seed + 1).permutation(len(rows))
    rows = rows.iloc[order].reset_index(drop=True)

    sidecar = rows[["raw_row_index", "block_id"]].copy()
    sample = rows.drop(columns=["raw_row_index", "block_id"])
    return sample, sidecar, scan
