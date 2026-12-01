"""Stage B: inference latency of the Detector on THIS machine (not the Raspberry Pi).

Times rf200_full on train rows (no labels are used, and the test file is not needed for timing).
For each batch size (1, 32, 256, 1024) and each n_jobs setting (-1 as saved, 1 = single thread):
  end_to_end : Detector.predict (validate_features + predict_proba + alert policy)
  model_only : model.predict_proba on an already-validated frame
Reports per-batch median and p95 (ms), per-record median (us) and throughput (records/s).
Also records process RSS before and after loading the bundle.

Output: results/latency_stageB.csv
Run from the repo root:  conda run -n ciciomt python scripts/bench_latency.py
"""

import os
import platform
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import psutil
import sklearn

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ids.config import RESULTS_DIR, TRAIN_MULTICLASS, V1_BUNDLE  # noqa: E402
from ids.detector import Detector  # noqa: E402
from ids.schema import validate_features  # noqa: E402

# Pinned to the v1 bundle: results/latency_stageB.csv was measured on it (Stage B). Not the replay default any more.
DEFAULT_BUNDLE = V1_BUNDLE

BATCH_SIZES = [1, 32, 256, 1024]
REPEATS = {1: 200, 32: 100, 256: 50, 1024: 20}
WARMUP = 3


def machine_info():
    vm = psutil.virtual_memory()
    return {
        "cpu": platform.processor() or "unknown",
        "physical_cores": psutil.cpu_count(logical=False),
        "logical_cores": psutil.cpu_count(logical=True),
        "ram_gb": round(vm.total / 1e9, 1),
        "os": f"{platform.system()} {platform.release()} ({platform.version()})",
        "python": platform.python_version(),
        "sklearn": sklearn.__version__,
    }


def time_calls(fn, batch, repeats):
    for _ in range(WARMUP):
        fn(batch)
    times = []
    for _ in range(repeats):
        start = time.perf_counter()
        fn(batch)
        times.append(time.perf_counter() - start)
    return np.array(times)


def main():
    proc = psutil.Process(os.getpid())
    rss_before = proc.memory_info().rss
    detector = Detector.from_bundle(DEFAULT_BUNDLE)
    rss_after = proc.memory_info().rss
    model_rss_mb = round((rss_after - rss_before) / 1e6, 1)
    print(f"Loaded {DEFAULT_BUNDLE}: process RSS +{model_rss_mb} MB "
          f"({rss_before / 1e6:.0f} -> {rss_after / 1e6:.0f} MB)")

    df = pd.read_csv(TRAIN_MULTICLASS, nrows=max(BATCH_SIZES) * 2)
    rng = np.random.default_rng(42)
    info = machine_info()
    rows = []

    for n_jobs in (-1, 1):
        detector.model.n_jobs = n_jobs
        for size in BATCH_SIZES:
            batch = df.iloc[rng.choice(len(df), size=size, replace=False)]
            validated = validate_features(batch, detector.feature_columns)
            for mode, fn, data in (("end_to_end", detector.predict, batch),
                                   ("model_only", detector.model.predict_proba, validated)):
                t = time_calls(fn, data, REPEATS[size])
                median = float(np.median(t))
                rows.append({
                    "bundle": DEFAULT_BUNDLE, "n_jobs": n_jobs, "mode": mode, "batch_size": size,
                    "repeats": REPEATS[size],
                    "batch_median_ms": round(median * 1e3, 3),
                    "batch_p95_ms": round(float(np.percentile(t, 95)) * 1e3, 3),
                    "per_record_median_us": round(median / size * 1e6, 1),
                    "records_per_s": round(size / median, 1),
                    "model_load_rss_mb": model_rss_mb,
                    **info,
                })
                r = rows[-1]
                print(f"n_jobs={n_jobs:>2} {mode:<10} batch {size:>4}: median {r['batch_median_ms']:>8.2f} ms, "
                      f"p95 {r['batch_p95_ms']:>8.2f} ms, {r['per_record_median_us']:>9.1f} us/record, "
                      f"{r['records_per_s']:>9.0f} rec/s")

    pd.DataFrame(rows).to_csv(RESULTS_DIR / "latency_stageB.csv", index=False)
    print("\nMachine:", info)


if __name__ == "__main__":
    main()
