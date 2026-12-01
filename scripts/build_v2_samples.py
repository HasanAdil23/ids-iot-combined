"""Stage D0: build seeded random v2 samples from the raw CICIoMT2024 CSVs (read-only, in chunks).

  data/processed/ciciomt2024/<split>_multiclass_v2.csv        raw columns + binary_label (same layout as v1)
  data/processed/ciciomt2024/<split>_multiclass_v2_meta.csv   sidecar: raw_row_index, block_id (aligned by row)
  data/processed/ciciomt2024/v2_scan_<split>.npz              pass-1 scan (labels, row hashes) for the session checks
  data/processed/ciciomt2024/manifest_v2.json                 seed, method, hashes, counts (+ copy in results/)

Caps as in v1: 5,000 per class (train), 1,000 per class (test). Seed 42. Refuses to overwrite existing v2 files,
and never writes to the v1 sample names.

Run one split at a time so the runtime can be checked first:
  conda run -n ciciomt python scripts/build_v2_samples.py --split test
  conda run -n ciciomt python scripts/build_v2_samples.py --split train
"""

import argparse
import json
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ids import config  # noqa: E402
from ids.model_io import file_sha256  # noqa: E402
from ids.sampling import build_sample  # noqa: E402
from ids.schema import feature_columns_from_csv, feature_hash, validate_features  # noqa: E402

RAW = {"train": config.RAW_TRAIN, "test": config.RAW_TEST}
CAPS = {"train": 5000, "test": 1000}
V1 = {"train": config.TRAIN_MULTICLASS, "test": config.TEST_MULTICLASS}


def out_paths(split):
    d = config.PROCESSED_DIR
    return {
        "sample": d / f"{split}_multiclass_v2.csv",
        "sidecar": d / f"{split}_multiclass_v2_meta.csv",
        "scan": d / f"v2_scan_{split}.npz",
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description="Build seeded random v2 samples (Stage D0).")
    ap.add_argument("--split", choices=["train", "test"], required=True)
    ap.add_argument("--seed", type=int, default=config.RANDOM_STATE)
    ap.add_argument("--chunksize", type=int, default=200_000)
    args = ap.parse_args(argv)

    split, raw = args.split, RAW[args.split]
    paths = out_paths(split)
    existing = [str(p) for p in paths.values() if p.exists()]
    if existing:
        sys.exit(f"Refusing to overwrite existing v2 output(s): {existing}")
    if any(p.resolve() == V1[split].resolve() for p in paths.values()):
        sys.exit("Output path collides with a v1 sample")

    feature_columns = feature_columns_from_csv(V1[split])  # contract from the v1 header (same as raw, checked)
    t_all = time.time()

    t = time.time()
    raw_sha = file_sha256(raw)
    print(f"[{split}] raw sha256 {raw_sha[:16]}…  ({time.time() - t:.1f} s)")

    t = time.time()
    sample, sidecar, scan = build_sample(raw, feature_columns, CAPS[split], args.seed, chunksize=args.chunksize)
    t_build = time.time() - t
    print(f"[{split}] scan + select + extract: {scan.n_rows:,} raw rows -> {len(sample):,} sampled ({t_build:.1f} s)")

    # Contract checks: same header as v1, features valid, feature hash unchanged.
    v1_header = list(pd.read_csv(V1[split], nrows=0).columns)
    if list(sample.columns) != v1_header:
        sys.exit(f"v2 columns differ from v1: {list(sample.columns)}")
    validate_features(sample, feature_columns)

    sample.to_csv(paths["sample"], index=False)
    sidecar.to_csv(paths["sidecar"], index=False)
    np.savez_compressed(paths["scan"], label_names=np.array(scan.label_names), label_codes=scan.label_codes,
                        row_hashes=scan.row_hashes)

    blocks = scan.block_ids()
    raw_counts = scan.class_counts()
    sampled_counts = sample["label"].value_counts().to_dict()
    entry = {
        "built_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "raw_file": raw.name,
        "raw_bytes": raw.stat().st_size,
        "raw_sha256": raw_sha,
        "raw_rows": scan.n_rows,
        "raw_blocks": int(blocks[-1] + 1) if len(blocks) else 0,
        "cap_per_class": CAPS[split],
        "seed": args.seed,
        "method": "per class, numpy default_rng(seed).choice(min(cap, n_class)) without replacement over raw row "
                  "positions, classes in sorted label order; shuffle with default_rng(seed + 1)",
        "classes": {name: {"raw_rows": raw_counts[name], "sampled": int(sampled_counts.get(name, 0))}
                    for name in scan.label_names},
        "outputs": {
            p.name: {"rows": int(n), "sha256": file_sha256(p)}
            for p, n in ((paths["sample"], len(sample)), (paths["sidecar"], len(sidecar)))
        },
        "feature_hash_sha256": feature_hash(feature_columns),
        "script_sha256": file_sha256(Path(__file__)),
        "sampling_module_sha256": file_sha256(config.REPO_ROOT / "ids" / "sampling.py"),
        "seconds": round(time.time() - t_all, 1),
    }

    manifest_path = config.PROCESSED_DIR / "manifest_v2.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
    manifest[split] = entry
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    shutil.copy(manifest_path, config.RESULTS_DIR / "stageD0_manifest.json")

    print(f"[{split}] wrote {paths['sample'].name} ({len(sample):,} rows), {paths['sidecar'].name}, "
          f"{paths['scan'].name}; manifest updated")
    print(f"[{split}] per class raw -> sampled:")
    for name, c in entry["classes"].items():
        print(f"    {name:<20} {c['raw_rows']:>10,} -> {c['sampled']:>5,}")
    print(f"[{split}] total {entry['seconds']} s")


if __name__ == "__main__":
    main()
