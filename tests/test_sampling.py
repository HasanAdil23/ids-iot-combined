"""Stage D0 sampling on a small synthetic raw CSV (never the real raw files)."""

import numpy as np
import pandas as pd
import pytest

from ids.sampling import build_sample, scan_raw, select_rows

FEATURES = ["f1", "f2", "IAT"]
# Label runs in file order: benign x30, A x12, benign x20, B x5, A x8  -> 5 blocks
RUNS = [("benign", 30), ("A", 12), ("benign", 20), ("B", 5), ("A", 8)]


@pytest.fixture
def raw_csv(tmp_path):
    labels = [lab for lab, n in RUNS for _ in range(n)]
    n = len(labels)
    rng = np.random.default_rng(0)
    df = pd.DataFrame({"f1": np.arange(n, dtype=float), "f2": rng.normal(size=n), "IAT": rng.normal(size=n),
                       "label": labels})
    path = tmp_path / "raw.csv"
    df.to_csv(path, index=False)
    return path, df


def test_scan_counts_and_blocks(raw_csv):
    path, df = raw_csv
    scan = scan_raw(path, FEATURES, chunksize=7)
    assert scan.n_rows == len(df)
    assert scan.class_counts() == {"A": 20, "B": 5, "benign": 50}
    blocks = scan.block_ids()
    assert blocks[0] == 0 and blocks[-1] == 4
    assert np.bincount(blocks).tolist() == [n for _, n in RUNS]


def test_caps_and_small_classes_taken_whole(raw_csv):
    path, _ = raw_csv
    sample, _, _ = build_sample(path, FEATURES, cap=10, seed=42, chunksize=7)
    assert sample["label"].value_counts().to_dict() == {"A": 10, "benign": 10, "B": 5}


def test_reproducible_and_chunk_size_independent(raw_csv):
    path, _ = raw_csv
    s1, m1, _ = build_sample(path, FEATURES, cap=10, seed=42, chunksize=7)
    s2, m2, _ = build_sample(path, FEATURES, cap=10, seed=42, chunksize=1000)
    pd.testing.assert_frame_equal(s1, s2)
    pd.testing.assert_frame_equal(m1, m2)
    s3, _, _ = build_sample(path, FEATURES, cap=10, seed=7, chunksize=7)
    assert not s1.equals(s3)


def test_sidecar_aligned_with_raw_rows(raw_csv):
    path, df = raw_csv
    sample, meta, scan = build_sample(path, FEATURES, cap=10, seed=42, chunksize=7)
    assert list(sample.columns) == FEATURES + ["label", "binary_label"]  # sidecar columns not in the sample
    assert list(meta.columns) == ["raw_row_index", "block_id"]
    raw_rows = df.iloc[meta["raw_row_index"]].reset_index(drop=True)
    pd.testing.assert_frame_equal(sample[FEATURES + ["label"]], raw_rows[FEATURES + ["label"]])
    assert (meta["block_id"].to_numpy() == scan.block_ids()[meta["raw_row_index"]]).all()
    assert ((sample["label"] != "benign").astype(int) == sample["binary_label"]).all()


def test_selection_without_replacement(raw_csv):
    path, _ = raw_csv
    idx = select_rows(scan_raw(path, FEATURES), cap=10, seed=1)
    assert len(idx) == len(set(idx)) == 25


def test_build_script_refuses_to_overwrite(monkeypatch, tmp_path):
    import scripts_path_helper  # noqa: F401  (adds scripts/ to sys.path)
    import build_v2_samples as b

    existing = tmp_path / "test_multiclass_v2.csv"
    existing.write_text("x")
    monkeypatch.setattr(b, "out_paths", lambda split: {"sample": existing, "sidecar": tmp_path / "s.csv",
                                                       "scan": tmp_path / "s.npz"})
    with pytest.raises(SystemExit, match="Refusing to overwrite"):
        b.main(["--split", "test"])
