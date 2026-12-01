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
  - ~~Re-run `scripts/choose_threshold.py` after Stage D0 and update this ADR.~~ **Update 2026-12-01 (user):** the
    re-sweep is **deferred until after Stage D**, because it depends on the final feature set (the IAT decision). It
    will use the ADR-009 split on v2. Until then t = 0.70 stays **PROVISIONAL**. It was chosen for `rf200_trainval`
    (v1) and has not been re-checked for the v2 replay model `rf200_v2_full`.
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

## ADR-008: v2 samples: seeded random per-class sampling from the raw files

- **Date / stage:** 2026-12-01, Stage D0
- **Context:** the v1 samples keep the first N rows of each class in raw-file order (`create_binary_sample.py`).
  Stage D0 measured what that means: in raw train, every class's v1 sample lies inside **one** contiguous label block,
  and covers only a small, fixed stretch of the capture (benign: the first 2.6% of a 192,732-row block; DDoS UDP: 0.3%)
  (`results/stageD0_blocks.csv`).
- **Decision:** build `train_multiclass_v2.csv` / `test_multiclass_v2.csv` with `ids/sampling.py`. Per class,
  `numpy.random.default_rng(42).choice(min(cap, n_class))` without replacement over all raw row positions (classes in
  sorted label order), caps 5,000 train / 1,000 test as in v1, then a seeded shuffle (`default_rng(43)`). The raw
  files are read only, in 200k-row chunks; the result does not depend on the chunk size (tested). Same 47-column
  layout as v1, so the 45-feature contract is unchanged; `raw_row_index` and `block_id` go in a sidecar
  (`*_multiclass_v2_meta.csv`), never in the sample. Seed, method, raw and output SHA-256s and per-class counts are in
  `data/processed/ciciomt2024/manifest_v2.json` (copy: `results/stageD0_manifest.json`). v1 files are untouched.
- **Justification:** moving to v2 is justified by **sampling methodology** (each class sample now spans its whole
  capture instead of one early stretch), **not** by any test result. The report-only v2 test evaluation
  (macro F1 0.8679, benign FPR 11.10%) was run after this decision and must not be quoted as the reason for it.
- **Consequences:** v2 numbers are not directly comparable with v1 test numbers, because the test sample changed too.
  Duplicates are kept, as in v1. Re-exporting the replay model on v2: see ADR-010.

## ADR-009: Validation method for future threshold and feature choices: segment-grouped split

- **Date / stage:** 2026-12-01, Stage D0. **Status: ACCEPTED by the user, 2026-12-01.**
- **Context:** the user asked for a block-grouped split (groups = contiguous label block in the raw file, a session
  proxy) and, if its benign FPR approached the test-like level, to record it as the candidate validation method.
  - **The block-grouped split is not computable**: in raw train, 9 of 18 classes are a single block, including benign
    (`results/stageD0_blocks.csv`). Each would land entirely in train or entirely in validation.
  - Substitute, labelled as such: cut each raw block into 10 contiguous segments by raw row position; for each class,
    a seeded 20% of its segments go to validation (`ids.training.per_class_group_split`). Every class gets 15–25%
    validation rows (`results/stageD0_split_coverage.csv`). This holds out stretches of a capture, not new sessions.
    (A first attempt with `StratifiedGroupKFold` on the same groups put all benign rows in train, so it was replaced.)
- **Numbers** (v2 train, RF200, default rule; `results/stageD0_validation_comparison.csv`):

  | validation method | benign FPR | macro F1 |
  |---|---|---|
  | grouped by identical vector (Stage A method) | 4.96% | 0.9666 |
  | random stratified | 6.80% | 0.9655 |
  | **segment-grouped (substitute for block-grouped)** | **7.93%** | **0.9456** |
  | report-only: v2-trained model on v2 test | 11.10% | 0.8679 |

- **Decision:** the segment-grouped split on v2 train (`ids.training.per_class_group_split` over 10 contiguous
  segments per raw block, `random_state=42`, 20% of segments per class) is **the validation method for all future
  threshold and feature choices**. It is the most test-like of the in-train methods (benign FPR 7.93% vs 4.96%).
- **Limitations (recorded at the user's request):**
  - It holds out **capture segments, not sessions**. 9 classes, including benign, are a single block in raw train, so
    no in-train split can hold out a different benign session.
  - It **stays optimistic versus test**: benign FPR 7.93% vs 11.10% on the v2 test subset, and macro F1 0.9456 vs
    0.8679. With about 1,000 benign rows on each side, the FPR gap is roughly 2–3 standard errors, so it is probably
    real. Expect validation-chosen thresholds to look better than they will on other captures.
- **Use of the test set:** comparing validation methods against the test benign FPR was a **one-time** use of the test
  set, made at the user's explicit instruction to choose a validation *method*. It will **not be repeated** for any
  threshold, feature or hyperparameter choice.
- **Consequences:** Stage D ablations (no IAT, ARP hypothesis) report this split first. The ADR-004 threshold re-sweep
  will use it, but is deferred until after Stage D (see ADR-004).

## ADR-010: `rf200_v2_full` is the default replay model; v1 kept and selectable

- **Date / stage:** 2026-12-01, after Stage D0 (user decision).
- **Context:** ADR-008 moved the samples to v2 on methodology grounds. The replay demo still used `rf200_full`
  (fit on the v1 first-N sample).
- **Decision:**
  - New bundle `rf200_v2_full` (`scripts/export_v2_model.py`): the same RF200 settings (`ids.training.make_rf`), fit on
    all 82,913 rows of `train_multiclass_v2.csv`. Its metadata records the v2 sampling (ADR-008) and the ADR-009
    validation numbers (macro F1 0.9456, benign FPR 7.93%), copied from `results/stageD0_validation_comparison.csv`.
  - `config.DEFAULT_BUNDLE = "rf200_v2_full"`. `scripts/run_replay.py --dataset {v2,v1}` picks the bundle and the test
    sample as a pair (default v2: `rf200_v2_full` + `test_multiclass_v2.csv`; v1: `rf200_full` + `test_multiclass.csv`).
    `--bundle` / `--data` still override.
  - `rf200_full` and `rf200_trainval` are kept unchanged. `scripts/bench_latency.py` is pinned to `rf200_full`, because
    `results/latency_stageB.csv` was measured on it.
- **Consequences:**
  - The Stage C reference report (`results/replay_20261201T092340Z-7e9f/`) is a **v1** result and stays labelled as such.
    The full test evaluation was not re-run on v2 (user instruction); the only v2 test numbers are the report-only
    D0 ones (`results/stageD0_test_v2_metrics.json`), from a model fit with the same code, data and seed (not
    checked to be byte-identical to this bundle).
  - `rf200_v2_full` is 30.4 MB on disk (v1: 23.5 MB). Its latency and RAM have not been measured.
  - The t = 0.70 threshold was not re-checked for this model (ADR-004 update). Both models still use IAT.

## ADR-011: IAT is a capture-clock artifact and is excluded from any LIVE model

- **Date / stage:** 2026-12-01, Stage D. **Status: PROPOSED.** It applies the rule set in the Stage D brief ("if it
  can't be reproduced meaningfully on live traffic, the live model must drop it"); awaiting user confirmation.
- **Context:**
  - S2 and S3 (`docs/FEATURES.md`) define IAT as the time since the previous packet.
  - The data contradicts that (`results/stageD_iat_decoded.csv`). In all 7 window-10 classes, about half the rows
    have IAT ≈ 1.694 × 10⁸, and IAT × 10 decodes to a Unix time in Aug–Sep 2023. For each class that time is a
    narrow interval: benign 2023-09-13 14:21 – 09-14 12:23, ARP Spoofing 2023-09-06 17:28 – 19:11.
  - The test rows start at the exact second the train rows end, for every one of those classes. The window-100 flood
    classes are on the same timestamp scale (4.5–10.2 × 10⁷).
  - S2 says train/test = 80/20 of PCAP files, so IAT tells the model *when* and *in which file* a row was captured.
- **Decision (proposed):** no LIVE model uses IAT. Live traffic has a different clock, so the value cannot be
  reproduced meaningfully.
- **Consequences:**
  - On the ADR-009 split, dropping IAT costs macro F1 0.9456 → 0.7826 and raises benign FPR 7.93% → 13.01%
    (`results/stageD_ablation.csv`, same numbers as D0).
  - The DoS↔DDoS pairs suffer most: DoS ICMP F1 0.998 → 0.670, DDoS ICMP 1.000 → 0.680, DoS TCP 1.000 → 0.703
    (`results/stageD_ablation_per_class.csv`).
  - The REPLAY models (`rf200_full`, `rf200_v2_full`) still use IAT. Replay results must be described as depending on
    a capture-time feature.

## ADR-012: live feature set and ARP handling: options (no decision yet)

- **Date / stage:** 2026-12-01, Stage D. **Status: PROPOSED, options only. The user decides.** No retraining done;
  no bundle changed.
- **Context:** `docs/FEATURES.md` sorts the 45 features into three classes:
  - (a) 24 per-packet header features, reproducible live;
  - (b) 9 clock-, state-, batching- or fingerprint-dependent features;
  - (c) 12 features with unsourced formula or flow scope.

  Validation results (ADR-009 split; `results/stageD_ablation.csv`):

  | feature set | n | macro F1 | benign FPR | benign → ARP |
  |---|---|---|---|---|
  | all 45 (replay only) | 45 | 0.9456 | 7.93% | 51 / 984 |
  | no IAT | 44 | 0.7826 | 13.01% | 81 |
  | no IAT, Rate, Srate | 42 | 0.7207 | 17.89% | 113 |
  | no class (b) = a + c | 36 | 0.7572 | 12.70% | 71 |
  | class (a) only | 24 | 0.6182 | 19.11% | 71 |

- **ARP findings** (validation segments, `results/stageD_arp_*.csv`):
  - The ARP flag is non-zero in 5.0% of ARP Spoofing rows and 5.0% of benign rows. So the ARP Spoofing rows hold no
    more ARP packets than benign rows; they are mostly the re-routed IP traffic.
  - Even so, they are separable from benign: binary RF ROC AUC 0.984 with all 45 features, 0.952 without IAT, 0.852
    with class (a) only. No exact duplicates, and only 6.7% of ARP rows lie within benign's median nearest-neighbour
    distance.
  - The separating features are traffic-mix and capture-state features (Rate/Srate, rst_count, Header_Length, packet
    size, UDP share), not anything about IP–MAC bindings.
  - Interpretation (inferred): the class learns *what traffic was running during the ARP capture*, not ARP spoofing
    itself. The original hypothesis ("ARP rows look like benign rows") is **not** supported in that literal form. The
    conclusion it led to still holds: the flow model cannot see the spoofing mechanism.
- **Options.** Effort figures are rough planning guesses in working days, not measurements.

  | option | what | validation evidence | effort | main risk |
  |---|---|---|---|---|
  | A. class (a) only | own live extractor for 24 per-packet features (window mean); retrain on the CIC CSVs | macro F1 0.618, benign FPR 19.1% | 4–6 d | weak, noisy model; window size (10 vs 100 per class) and the application-protocol port rule are UNKNOWN, so parity still unproven |
  | B. no class (b) (a + c) | as A plus 12 class-(c) statistics (rates, length stats, Magnitue/Radius/Covariance/Variance) | 0.757, 12.7% | 6–9 d | class-(c) formulas and flow scope are unsourced; our version may differ silently and nothing can prove parity without PCAPs |
  | C. own extractor on CIC PCAPs | download the WiFi_and_MQTT `attacks/{train,test}` PCAPs; run *our* extractor (relative timing only, no state across files); retrain on its output; run the same code live, so parity holds by construction | none yet (new data) | 10–15 d | PCAP access is via a request form and sizes are UNKNOWN (likely tens of GB; floods ≈ rows × 100 packets); processing time (hours to a day in Python, may need subsampling); per-file labels include background benign traffic (label noise); results no longer comparable with published CICIoMT2024 numbers |
  | D. no live ML | keep the 45-feature model for REPLAY only; LIVE = ARP monitor + simple rate rules | n/a | 2–4 d | the ML part of the FYP is not demonstrated on live traffic |

- **Add-ons for any option:**
  - **Rule-based ARP monitor** (alert on IP–MAC binding changes for known hosts, gratuitous-ARP bursts): 1–2 d. Risk:
    needs an allowlist of known bindings and only sees ARP on the monitored segment.
  - **Merge DoS/DDoS per protocol** (e.g. "ICMP flood"): a per-window vector cannot count attacker sources, and without
    IAT these pairs collapse. Must be checked on validation before adopting: 0.5 d.
- **Recommendation:** C if the PCAPs can be obtained at a manageable size (the user submits the CIC form). Otherwise A
  with the ARP monitor and merged DoS/DDoS classes. In both cases, keep the 45-feature model for clearly labelled
  REPLAY only.
