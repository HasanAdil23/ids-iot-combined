import numpy as np
import pytest

from ids.training import evaluate, per_class_group_split, split_coverage


def test_per_class_group_split_every_class_on_both_sides():
    # benign: 10 groups, A: 5 groups, B: 1 group (unsplittable)
    y = np.array(["benign"] * 100 + ["A"] * 50 + ["B"] * 7)
    groups = np.r_[np.repeat(np.arange(10), 10), 100 + np.repeat(np.arange(5), 10), [200] * 7]
    tr, val, unsplit = per_class_group_split(y, groups, val_frac=0.2, random_state=42)
    assert unsplit == ["B"]
    assert set(groups[tr]).isdisjoint(groups[val])
    cov = split_coverage(y, groups, tr, val)
    assert cov.loc["benign", "val_rows"] == 20 and cov.loc["A", "val_rows"] == 10  # 2 of 10, 1 of 5 groups
    assert cov.loc["B", "val_rows"] == 0
    tr2, val2, _ = per_class_group_split(y, groups, val_frac=0.2, random_state=42)
    assert (val == val2).all()


def test_per_class_group_split_rejects_mixed_groups():
    with pytest.raises(ValueError, match="spans more than one class"):
        per_class_group_split(np.array(["a", "b"]), np.array([1, 1]))


def test_evaluate_benign_fpr_and_detection():
    m = evaluate(["benign", "benign", "A", "A"], ["A", "benign", "B", "benign"])
    assert m["benign_fpr"] == 0.5 and m["attack_detection_rate"] == 0.5
