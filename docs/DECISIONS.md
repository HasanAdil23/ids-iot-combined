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

## ADR-004: Alert policy, and a PROVISIONAL alert threshold t = 0.70

- **Date / stage:** 2026-12-01, Stage B. **Status: PROVISIONAL, to revisit after Stage D0.**
- **Context:**
  - The Detector needs a rule that turns predictions into alerts. `scripts/choose_threshold.py` swept
    `attack_proba = 1 − P(benign) ≥ t` on validation data only, using two views: the grouped split (1,015 benign /
    15,445 attack) and the random split (1,000 / 15,583).
  - Default rule (predicted class ≠ benign): grouped FPR 4.33% / recall 99.62% (44 false alerts / 59 missed);
    random FPR 5.40% / recall 99.69% (54 / 48).
  - t = 0.70: grouped FPR 3.15% / recall 99.46% (32 / 83); random FPR 3.80% / recall 99.54% (38 / 72).
  - "Recall" here is binary: an attack counts as caught if it raised any alert, whatever class was predicted.
  - The calibration check showed the scores are not calibrated in the middle range: the 0.4–0.5 bin had a mean score
    of 0.45 but only 28% were attacks.
- **Decision:**
  1. The **replay demo uses the default rule** (`ALERT_POLICY = "predicted_attack"`).
  2. The optional threshold rule uses **t = 0.70** (`MIN_ATTACK_PROBA = 0.70`), chosen by the user. Compared with the
     default, it cuts false alerts by about 27–30% on both splits, for about 24 more missed attacks out of more than
     15k. Both splits rank the thresholds the same way.
  3. **The alert threshold and the IPS block threshold are separate decisions.** Stage G will use its own, stricter
     blocking rule (for example `attack_proba ≥ 0.95` **plus** N alerts from the same source within T seconds),
     decided and recorded in its own ADR. A false block can delay cardiac telemetry, while a false alert only costs
     attention.
- **Alternatives considered:** t = 0.80 (FPR 1.9–2.6%, recall about 99.0%) and t = 0.50 (FPR 6.6–7.9%).
- **Consequences:**
  - The value comes from in-train validation, which Stage A showed is optimistic, because it shares capture stretches
    with the training data. Expect a higher benign FPR on new captures.
  - Re-run `scripts/choose_threshold.py` after Stage D0 and update this ADR.
  - The scores are uncalibrated, so they are never shown as "confidence".

## ADR-005: Single-threaded inference (n_jobs = 1) at run time

- **Date / stage:** 2026-12-01, Stage B
- **Context:** `scripts/bench_latency.py` measured `rf200_full` on the dev PC (Intel Core Ultra 7 155H, 16 cores /
  22 threads, 16.6 GB RAM, Windows 11). It timed end to end (`Detector.predict`, including validation) and model only
  (`predict_proba`), using the median of 20–200 repeats after 3 warm-ups. End-to-end median per batch:
  - batch 1: 49.6 ms with n_jobs = −1 (as saved), 14.1 ms with n_jobs = 1;
  - batch 32: 63.1 vs 17.2 ms;
  - batch 256: 67.3 vs 32.0 ms;
  - batch 1024: 79.0 vs 58.9 ms.

  Starting threads costs more than it saves at every batch size we tested.
- **Decision:** `Detector` sets `model.n_jobs = config.INFERENCE_N_JOBS = 1` when it is constructed. This is a
  run-time setting only; the saved bundle (and its hash) is unchanged. Training still uses n_jobs = −1.
- **Consequences:**
  - Lower latency on the dev PC, and the behaviour is closer to the Raspberry Pi. The numbers were measured on the dev
    PC and must be re-measured on the Pi (Stage E).
  - Loading the model adds about 236 MB to the process (RSS 125 → 360 MB) for a 23.5 MB file. This is on the Stage E
    list.

---

## ADR-006: Replay stores every prediction (`replay_predictions`), not only alerts

- **Date / stage:** 2026-12-01, Stage C
- **Context:** the roadmap's SQLite schema has `runs` and `alerts`. The `alerts` table holds only records that raised
  an alert, so records predicted benign never reach it. Without them, the benign false-positive rate, the missed
  attacks and the 18-class metrics cannot be computed from a run. Evaluating a second alert policy (t = 0.70) from the
  same run also needs the score of every record.
- **Decision:** add a third table, `replay_predictions(run_id, ts_utc, source_record, phase, ground_truth,
  predicted_class, max_proba, attack_proba, alert)`, with `attack_proba = 1 − P(benign)`. `SqliteSink` writes it **only
  in REPLAY mode** and refuses otherwise. `alerts` stays as the operator-facing table (ground truth is NULL unless the
  mode is REPLAY). `runs` gains `alert_policy, min_attack_proba, status, n_records, n_alerts, elapsed_s, processing_s`.
  `eval_replay.py` checks that the stored `alert` flags equal the run's policy re-applied to the stored scores, and that
  the `alerts` row count equals the number of flagged predictions.
- **Alternatives considered:** recompute predictions from the CSV at evaluation time (rejected: then the evaluation
  would not be of what the run actually logged); one table with an `alert` flag (rejected: blurs the operator view and
  the ground-truth evaluation data).
- **Consequences:** the SQLite file grows by one row per replayed record (about 17k rows for a full test run), so it is
  gitignored. In LIVE mode (Stage E) there is no ground truth, and this table stays empty.

## ADR-007: Demo scenarios are seeded, per-class samples of the test file with no row reused

- **Date / stage:** 2026-12-01, Stage C
- **Context:** `test_multiclass.csv` is already shuffled (16,197 label runs in 17,186 rows), so a "benign → attack burst
  → benign" demo cannot come from file order.
- **Decision:** scenario JSON files in `scenarios/` list named phases (`classes`, `n`). Phase `i` samples `n` rows from
  the not-yet-used rows of those classes, with `random_state = seed + i`. Label strings are checked against the data
  and an unknown label fails loudly. Two scenarios: `demo_burst` (DDoS UDP, DDoS SYN, DoS Publish Flood) and
  `demo_mqtt` (the four MQTT classes in the sample: DDoS Publish Flood, DoS Publish Flood, DoS Connect Flood,
  Malformed Data; `DDoS Connect Flood` is not in the processed samples). Each is 300 benign / 400 attack / 300 benign.
- **Consequences:** demos are reproducible, row for row. Both scenarios use seed 42 in the same phase positions, so
  their benign phases contain the same rows. These are test rows, so the demos are for showing the system only; no
  choice may be tuned on them.
