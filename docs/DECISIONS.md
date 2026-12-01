# DECISIONS

Short ADR-style records. Newest at the bottom. Each entry: **Context → Decision → Consequences**, with a date and stage.

---

## ADR-000: Template

- **Date / stage:**
- **Context:** what problem or choice came up, and the facts that matter.
- **Decision:** what we chose.
- **Alternatives considered:** what else was possible and why it was not chosen.
- **Consequences:** what this makes easier or harder, and what must now be true.

---

## ADR-001: Grouped validation split by identical feature vector

- **Date / stage:** 2026-12-01, Stage A
- **Context:** `train_multiclass.csv` has 82,913 rows but only 64,887 distinct 45-feature vectors. Most of the
  duplicates are in DDoS ICMP (159 unique vectors out of 5,000), DoS ICMP (401), DDoS TCP (2,080) and DoS TCP
  (2,804). In a plain random 80/20 split, 3,856 validation rows (23.3%) have their exact vector in the training part,
  so the validation score is partly a memory test.
- **Decision:** don't drop the duplicates. Give every row a group id, where rows with the exact same 45 values share
  one id (`groupby(features).ngroup()`, an exact match with no hash collisions). Then split with
  `StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=42)` and use fold 0 as validation. The plain random
  stratified split is still reported for comparison, along with the duplicate counts per class.
- **Alternatives considered:** dropping the duplicates (rejected by the user, because it changes the class
  distribution the replay model sees), and a plain random split (leaks duplicates).
- **Consequences:** no vector appears on both sides. Large groups skew some classes' validation share
  (DDoS ICMP 26.9%, DoS ICMP 13.0%, others 18–21%). The per-class counts are in `PROGRESS.md`. The split indices are
  saved (`models/rf200_val_indices.npy`) and their SHA-256 is in the bundle metadata.
  **Limit:** grouping only removes *exact* copies. Near-identical rows from the same capture stretch still sit on both
  sides, so this validation score is still optimistic. See ADR-002 and the Stage A results.

## ADR-002: Two bundles; `rf200_full` is the deployable replay model; the no-IAT score is report-only

- **Date / stage:** 2026-12-01, Stage A
- **Context:** we need an honest selection-time score, and also the best-informed model for replay.
- **Decision:** export `rf200_trainval` (fit on the grouped-train split; this is where the validation score comes from)
  and `rf200_full` (same hyperparameters, fit on all 82,913 train rows). The `bundle_role` field in the meta is
  `selection` or `deployable`. `rf200_full`'s meta carries the sibling's validation metrics and says so explicitly.
  A 44-feature model without IAT is fitted on the same grouped split for reporting only. It is not saved, and it
  doesn't change what ships. This follows the user's instruction from 2026-12-01.
- **Consequences:** the replay model still depends on IAT, which Stage 0 suggests is a capture-clock artifact. The
  no-IAT result (macro F1 0.9723 → 0.8785 on validation) is evidence for the Stage D decision. It is not acted on yet.

## ADR-003: Bundle format = joblib model + JSON sidecar with integrity checks

- **Date / stage:** 2026-12-01, Stage A
- **Context:** the feature order is a contract (CLAUDE.md §5.2), and the model must load safely on another machine
  (the Raspberry Pi).
- **Decision:** `models/<name>.joblib` (`compress=3`, gitignored) plus `models/<name>.meta.json` (committed). The meta
  holds:
  - the ordered feature list and its SHA-256, the classes and the hyperparameters;
  - the training file's name, rows and SHA-256, plus the split details;
  - the validation metrics, the library versions, the creation time, and the model file's SHA-256 and size.

  `load_bundle` fails if the model file's hash, `feature_names_in_` or `classes_` disagree with the meta. A different
  sklearn/numpy/pandas/joblib version logs a warning. The feature list is never hard-coded: it is read from the CSV
  header at export time, and from the meta at load time.
- **Alternatives considered:** a separate `feature_columns.txt` (the handoff's proposal). Rejected because it has no
  link to the model file and can drift silently.
- **Consequences:** a re-export changes the hashes, so the meta JSON must be committed together with any intentional
  re-export. Joblib/pickle files run code when loaded, so only load bundles we built ourselves.
