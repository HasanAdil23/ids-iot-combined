"""Detector: classify batches of 45-feature records and decide which ones raise an alert.

Every batch goes through validate_features() first. Prediction is one predict_proba call per batch (no per-row loop).
All *_proba columns are uncalibrated model scores (see CLAUDE.md rule 7), not confidences.
"""

import numpy as np
import pandas as pd

from ids import config
from ids.model_io import load_bundle
from ids.schema import validate_features

OUTPUT_COLUMNS = ["predicted_class", "is_attack", "max_proba", "benign_proba", "attack_proba", "alert"]


def apply_alert_policy(predicted_class, attack_proba, policy, min_attack_proba=None):
    """Return a boolean array: True where an alert should be raised.

    predicted_attack:        alert when predicted_class != benign
    attack_proba_threshold:  alert when attack_proba >= min_attack_proba
    """
    if policy == "predicted_attack":
        return np.asarray(predicted_class) != config.BENIGN_LABEL
    if policy == "attack_proba_threshold":
        if min_attack_proba is None or not 0.0 <= min_attack_proba <= 1.0:
            raise ValueError("attack_proba_threshold policy needs min_attack_proba in [0, 1]")
        return np.asarray(attack_proba) >= min_attack_proba
    raise ValueError(f"Unknown alert policy {policy!r}; expected one of {config.ALERT_POLICIES}")


class Detector:
    def __init__(self, bundle, policy=None, min_attack_proba=None):
        self.bundle = bundle
        self.model = bundle.model
        # Runtime setting only; the saved bundle is unchanged (ADR-005).
        if hasattr(self.model, "n_jobs"):
            self.model.n_jobs = config.INFERENCE_N_JOBS
        self.feature_columns = bundle.feature_columns
        self.classes = np.asarray(self.model.classes_)
        if config.BENIGN_LABEL not in self.classes:
            raise ValueError(f"Model has no {config.BENIGN_LABEL!r} class")
        self.benign_index = int(np.where(self.classes == config.BENIGN_LABEL)[0][0])

        self.policy = policy or config.ALERT_POLICY
        self.min_attack_proba = min_attack_proba if min_attack_proba is not None else config.MIN_ATTACK_PROBA
        # Fail at construction time, not on the first batch.
        apply_alert_policy(np.array([]), np.array([]), self.policy, self.min_attack_proba)

    @classmethod
    def from_bundle(cls, name_or_path=None, model_dir=None, **kwargs):
        name_or_path = name_or_path or config.DEFAULT_BUNDLE
        bundle = load_bundle(name_or_path, model_dir=model_dir or config.MODEL_DIR)
        return cls(bundle, **kwargs)

    def predict(self, df):
        """Classify a batch. Returns a DataFrame with OUTPUT_COLUMNS, index aligned with df."""
        X = validate_features(df, self.feature_columns)
        proba = self.model.predict_proba(X)

        predicted_class = self.classes[proba.argmax(axis=1)]
        benign_proba = proba[:, self.benign_index]
        attack_proba = 1.0 - benign_proba

        out = pd.DataFrame(
            {
                "predicted_class": predicted_class,
                "is_attack": predicted_class != config.BENIGN_LABEL,
                "max_proba": proba.max(axis=1),
                "benign_proba": benign_proba,
                "attack_proba": attack_proba,
            },
            index=df.index,
        )
        out["alert"] = apply_alert_policy(predicted_class, attack_proba, self.policy, self.min_attack_proba)
        return out[OUTPUT_COLUMNS]
