# REPORT NOTES (for the FYP report and viva)

Report-ready material, updated at the end of every stage. Every number here was produced by a run in this repo and points to
a file in `results/`. Wording rules (CLAUDE.md): say "on a sampled 17,186-row multiclass test subset", never "on the
CICIoMT2024 dataset"; replay is not live; probabilities are not confidences.

Last updated: 2026-12-01, after the Stage D0 decisions (ADR-009 accepted, ADR-010).

---

## 1. Key findings

### F1. In-train validation overstates performance on other captures: benign FPR 4–5% on validation, 21.5% on test
- **Numbers (RF, 200 trees, default alert rule "predicted class ≠ benign"):**

  | split | benign FPR | 18-class macro F1 | source |
  |---|---|---|---|
  | grouped validation (from train; `rf200_trainval`) | 4.33% (44 / 1,015) | 0.9723 | `results/stageA_validation_summary.csv` |
  | random validation (from train) | 5.40% (54 / 1,000) | 0.9673 | `results/stageA_validation_summary.csv` |
  | sampled 17,186-row test subset (`rf200_full`, REPLAY) | **21.50% (215 / 1,000)** | **0.8304** | `results/replay_20261201T092340Z-7e9f/metrics.json` |

- **Why it matters:** a validation score drawn from the same capture sessions as the training data predicted a false
  alarm rate about 4–5× too low. In a cardiac-monitoring setting, one false alert in five benign records would make a
  per-record alert stream unusable without aggregation. Our working explanation is same-session leakage (validation
  rows share capture stretches with training rows). Stage D0 tests this.
- The same gap shows in single classes: DDoS Publish Flood F1 was 1.000 on grouped validation
  (`results/stageA_per_class.csv`) but 0.400 on the test subset, where 738 of 1,000 rows were predicted DoS Publish
  Flood (`results/replay_20261201T092340Z-7e9f/per_class_report.csv`, `confusion_matrix.csv`).
- Test-set numbers are for reporting only. No model, threshold or feature choice was made from them.

### F2. Most benign false alerts are predicted ARP Spoofing
- **Numbers:** on the sampled test subset, benign rows were predicted benign 785, **ARP Spoofing 163**, OS Scan 33,
  Malformed Data 13, Ping Sweep 6 (`results/replay_20261201T092340Z-7e9f/confusion_matrix.csv`). On grouped
  validation the same pattern appeared at a smaller scale: 27 of the 44 benign false alerts were ARP Spoofing (a one-off
  check recorded in `docs/PROGRESS.md`, Stage A; no results file).
- **Why it matters:** ARP Spoofing is the largest single source of false alarms. A hypothesis for Stage D (not a
  decision) is that ARP spoofing captures contain mostly ordinary traffic, so a flow-feature model cannot separate them
  from benign. A rule-based ARP monitor (IP–MAC binding changes) is a candidate design (`docs/IDS_ROADMAP.md`, Stage D
  item 6).

### F3. Removing exact duplicates from validation did not lower the score
- **Numbers:** train has 82,913 rows but 64,887 distinct feature vectors; DDoS ICMP has only 159 distinct vectors in
  5,000 rows (`results/stageA_duplicates_per_class.csv`). In a random 80/20 split, 3,856 of 16,583 validation rows
  (23.3%) have their exact vector in the training part. A grouped split with no shared vectors gave macro F1 0.9723,
  versus 0.9673 for the random split (`results/stageA_validation_summary.csv`).
- **Why it matters:** exact-duplicate leakage is **not** what makes validation optimistic; the grouped and random scores
  are about the same, and both are far above test (0.8304). The leakage is at the level of capture session or time
  stretch, which an exact-match grouping cannot remove (ADR-001).

### F4. The model depends heavily on IAT, which looks like a capture-clock artifact
- **Numbers:** IAT is the top RF feature, importance 0.2168 (`results/random_forest_feature_importance.csv`). Removing
  it on the same grouped split drops macro F1 from 0.9723 to 0.8785 and raises benign FPR from 4.33% to 7.68%
  (`results/stageA_validation_summary.csv`). Flood classes drop most: DoS ICMP F1 0.999 → 0.741, DoS UDP 0.998 → 0.790,
  DDoS UDP 0.998 → 0.800, DDoS TCP and DoS TCP 1.000 → 0.809, DDoS ICMP 1.000 → 0.849 (`results/stageA_per_class.csv`).
- Stage 0 found that each class sits at its own near-constant IAT value (about 84.7 M or 169.4 M), and test values are
  slightly higher than train values for almost every class (`docs/PROGRESS.md`, Stage 0; no results file).
- **Why it matters:** if IAT encodes *when* a capture was taken rather than how traffic behaves, it will not carry over
  to live traffic. The decision is deferred to Stage D, with the D0 re-sample as evidence.

### F5. Supporting facts (engineering)
- Models: Stages A–C used `rf200_full` (fit on the v1 sample). Since Stage D0 the replay default is `rf200_v2_full`
  (same settings, fit on the v2 sample; ADR-010); v1 stays selectable. Every Stage C number below is a **v1** result.
- The replay result reproduces the earlier offline RF200 run exactly: 84.46% accuracy, 83.04% macro F1
  (`results/replay_20261201T092340Z-7e9f/metrics.json`; earlier run in `results/random_forest_tuning_results.csv`,
  row "More Trees").
- The provisional alert threshold t = 0.70 (chosen on validation, ADR-004) lowers the test benign FPR to 15.6% (156 / 1,000)
  and raises missed attacks from 63 to 78 out of 16,186 (`results/replay_20261201T092340Z-7e9f/metrics.json`).
- Scores are not calibrated: in the 0.4–0.5 bin of `attack_proba`, the mean score was 0.450 but only 27.8% of the 36
  rows were attacks (`results/stageB_calibration_bins.csv`).
- Latency on the dev PC (not the Pi), single-threaded: 14.1 ms for one record, 17,374 records/s at batch 1,024;
  loading the model adds about 236 MB RSS (`results/latency_stageB.csv`).

### F6. The raw train and test files are different capture sessions (Stage D0)
- **Numbers:** a classifier trained to tell v2-train rows from v2-test rows reaches 5-fold ROC AUC **0.971** with all
  45 features and 0.795 without IAT; for benign rows alone 0.903 / 0.677 (`results/stageD0_adversarial_auc.csv`).
  Only 13,533 of 1,614,182 raw test rows (0.84%) have their exact feature vector in raw train, and none of them are
  benign, ARP Spoofing or MQTT-class rows (`results/stageD0_overlap.csv`). IAT is the strongest separator
  (importance 0.44 in the train-vs-test model).
- **Why it matters:** this is direct evidence for the same-session-leakage explanation of F1. Any validation split
  made inside the training file keeps the same sessions on both sides, so it cannot fully predict performance on
  another capture.

### F7. The v1 samples covered only one early stretch of each capture (Stage D0)
- **Numbers:** in raw train, 9 of 18 classes (benign included) are a single contiguous block, and every v1 class sample
  lay inside one block. The v1 benign sample is the first 2.6% of a 192,732-row block; DDoS UDP the first 0.3% of its
  rows (`results/stageD0_blocks.csv`).
- **Why it matters:** it justifies the move to seeded random sampling (v2), on methodology alone (ADR-008).

### F8. Validation methods compared on v2: a held-out-stretch split is the most realistic, but still optimistic
- **Numbers (v2 train, RF200; `results/stageD0_validation_comparison.csv`):** benign FPR 4.96% (grouped by identical
  vector), 6.80% (random), **7.93% (segment-grouped: held-out stretches of each capture)**; macro F1 0.9666 / 0.9655 /
  0.9456. A block-grouped split (one group per capture block) is not computable, because benign and 8 other classes
  are a single block. Report-only reference: a v2-trained model on the v2 test subset has benign FPR **11.10%** and
  macro F1 0.8679 (`results/stageD0_test_v2_metrics.json`).
- **Why it matters:** holding out whole stretches of a capture is the most honest in-train validation available. It is
  now **the validation method for all future threshold and feature choices** (ADR-009, accepted). Its limits: it holds
  out capture segments, not sessions, and it stays optimistic versus test (7.93% vs 11.10% benign FPR). Comparing
  validation methods against the test FPR was a one-time use of the test set, at the user's instruction, and will not
  be repeated for any choice.

### F9. Without IAT the model loses more on realistic splits (Stage D0)
- **Numbers:** removing IAT lowers macro F1 from 0.9666 to 0.8227 on the v2 identical-vector split, and from 0.9456 to
  0.7826 on the segment-grouped split, where benign FPR rises from 7.93% to 13.01%
  (`results/stageD0_validation_comparison.csv`).
- **Why it matters:** the model relies on IAT even more than F4 suggested, yet IAT is also the feature that best
  separates train sessions from test sessions (F6). The Stage D decision on IAT is a real trade-off.

### F10. The ARP Spoofing confusion survives random re-sampling
- **Numbers:** v2-trained model on the v2 test subset: 95 of the 111 benign false alerts are ARP Spoofing
  (`results/stageD0_test_v2_metrics.json`). Report only.
- **Why it matters:** the benign→ARP problem is not an artifact of the first-N sampling. It supports investigating
  the Stage D hypothesis (rule-based ARP monitor).

### F11. IAT is the capture clock, not an inter-arrival time (Stage D)
- **Numbers:** in each of the 7 window-10 classes, about half the rows have IAT ≈ 1.694 × 10⁸. IAT × 10 decodes to a
  Unix time in Aug–Sep 2023, for example benign 2023-09-13 14:21 → 09-14 12:23 (train). For every one of those
  classes, the test rows start at the exact second the train rows end (`results/stageD_iat_decoded.csv`).
- The CICIoMT2024 preprint defines IAT as the gap to the previous packet and splits train/test by PCAP file
  (`docs/FEATURES.md`, S2). The data contradicts that definition.
- **Why it matters:** the model's top feature tells it *when* a row was captured. A live clock is different, so IAT
  cannot be used live (ADR-011, proposed). This also explains the D0 session separability (F6).

### F12. Several other features also depend on capture state or the lab setup (Stage D)
- **Numbers:**
  - `Header_Length` has a benign median of 167,544, but the paper calls it "length of the packet header".
  - `rst_count` reaches 9,568 although rows average 10-packet windows.
  - `Number` and `Weight` take near-fixed values per class group.
  - `Srate` equals `Rate` in every row, and `Drate` is always 0.

  (`docs/FEATURES.md`; v2 train.)
- **Why it matters:** only 24 of 45 features are plain per-packet header values that can be reproduced live. The
  formulas for 12 more are not published (the CIC extractor code was not found).

### F13. Reproducible-only feature sets cost a lot of accuracy (Stage D, validation only)
- **Numbers** (ADR-009 split, `results/stageD_ablation.csv`, macro F1 / benign FPR):

  | feature set | macro F1 / benign FPR |
  |---|---|
  | all 45 | 0.9456 / 7.93% |
  | no IAT | 0.7826 / 13.01% |
  | no class (b) | 0.7572 / 12.70% |
  | class (a) only | 0.6182 / 19.11% |

  The DoS↔DDoS pairs collapse without IAT, e.g. DoS ICMP F1 0.998 → 0.670 (`results/stageD_ablation_per_class.csv`).
- **Why it matters:** the published-style accuracy depends on features we cannot reproduce. An honest live model will
  score much lower, and per-window features cannot count attacker sources (DoS vs DDoS).

### F14. ARP Spoofing rows contain no more ARP packets than benign rows (Stage D, validation only)
- **Numbers:**
  - The ARP flag is non-zero in 5.0% of ARP Spoofing rows and 5.0% of benign rows.
  - The classes are still separable: binary ROC AUC 0.984 (45 features), 0.952 (no IAT), 0.852 (class a only).
  - Only 6.7% of ARP rows lie within benign's typical nearest-neighbour distance.

  (`results/stageD_arp_separability.csv`, `results/stageD_arp_overlap.csv`, `results/stageD_arp_features.csv`.)
- **Why it matters:** the classifier separates ARP rows by the traffic mix of that capture, not by the spoofing
  mechanism. A rule-based ARP monitor (IP–MAC bindings) is the candidate for live ARP detection (ADR-012, proposed).

---

## 2. Figures and tables available

### IDS stages (this work)
| path | what it shows | stage |
|---|---|---|
| `results/stageA_duplicates_per_class.csv` | rows, distinct vectors, duplicate rows, largest duplicate group, per class (train) | A |
| `results/stageA_validation_summary.csv` | grouped vs random vs no-IAT validation: accuracy, macro P/R/F1, benign FPR, detection rate | A |
| `results/stageA_per_class.csv` | per-class precision/recall/F1 for the three validation fits | A |
| `results/stageB_threshold_sweep.csv` | benign FPR, recall, false alerts, missed attacks for t = 0.50 … 0.95 and the default rule (validation only) | B |
| `results/stageB_calibration_bins.csv` | 10-bin calibration of `attack_proba` on grouped validation | B |
| `results/latency_stageB.csv` | latency and throughput by batch size and n_jobs, model RAM (dev PC) | B |
| `results/replay_20261201T092340Z-7e9f/report.md` | full test-subset REPLAY report (both alert policies) | C |
| `results/replay_20261201T092340Z-7e9f/confusion_matrix.png` / `.csv` | 18-class confusion matrix on the test subset (counts, row-normalised colour) | C |
| `results/replay_20261201T092340Z-7e9f/per_class_report.csv` | per-class precision/recall/F1 on the test subset | C |
| `results/replay_20261201T092340Z-7e9f/metrics.json` | all Stage C numbers in machine-readable form | C |
| `results/stageD0_manifest.json` | v2 sampling: seed, method, raw and output SHA-256, raw and sampled rows per class | D0 |
| `results/stageD0_blocks.csv` | contiguous label blocks per class in raw train/test; v1 coverage of each class | D0 |
| `results/stageD0_overlap.csv` | raw test rows whose exact vector occurs in raw train, per class | D0 |
| `results/stageD0_iat_shift.csv` | IAT quartiles train vs test per class, KS statistic | D0 |
| `results/stageD0_adversarial_auc.csv` | train-vs-test separability (AUC) per class, with and without IAT | D0 |
| `results/stageD0_iat_position.csv` | correlation of IAT with raw row position inside each class's largest train block | D0 |
| `results/stageD0_validation_comparison.csv` | v1 vs v2: grouped, random, no-IAT, block-grouped (not computable), segment-grouped | D0 |
| `results/stageD0_per_class.csv` | per-class precision/recall/F1 for every D0 validation fit | D0 |
| `results/stageD0_split_coverage.csv` | groups and train/val rows per class for the block and segment splits | D0 |
| `results/stageD0_test_v2_metrics.json`, `_per_class.csv`, `_confusion_matrix.csv` | v2-trained model on v2 test subset (report only) | D0 |
| `results/stageD_iat_decoded.csv` | IAT decoded as capture time per class, train and test spans | D |
| `results/stageD_time_dependence.csv` | per-feature within-capture drift (KS, Spearman vs row position), live class | D |
| `results/stageD_ablation.csv`, `_per_class.csv` | RF200 validation scores for 5 feature sets (ADR-009 split) | D |
| `results/stageD_arp_features.csv`, `_separability.csv`, `_overlap.csv` | benign vs ARP Spoofing distributions, binary AUC, overlap | D |
| `docs/FEATURES.md` | 45-feature table with sources, aggregation unit, live classes | D |

### Earlier work (before the IDS stages)
| path | what it shows |
|---|---|
| `results/random_forest_tuning_results.csv` | RF variants on the test subset: baseline 84.14% / 82.56%, 200 trees 84.46% / 83.04%, limited depth, balanced classes. **Exploratory: chosen on the test subset.** |
| `results/random_forest_feature_importance.csv` | RF impurity importances (IAT 0.2168 top) |
| `results/ciciomt2024_*`, `results/ciciot2023_*`, `results/chart_*.png` | earlier cross-dataset **binary** study (notebooks): confusion matrices, SHAP, model comparison, class distributions. Different task and setup; its near-perfect binary scores (e.g. RF F1 0.9995 in `results/ciciomt2024_model_comparison.csv`) must not be compared with the 18-class IDS numbers. Setup not re-audited in the IDS stages. |

---

## 3. Limitations and threats to validity

- **Sampling.** The v1 samples keep the first N rows per class in raw-file order (≤5,000 train, ≤1,000 test), so each
  class comes from one early stretch of a capture (F7). Ping Sweep (740 / 186) and Recon VulScan train (2,173) are
  below the cap. Within-file exact duplicates are 21.7% of train and 28.8% of test (`docs/PROGRESS.md`, Stage 0).
  The v2 samples (Stage D0) are seeded random samples over each whole capture; Stages A–C results are still v1.
- **Same-session leakage.** Validation carved from train shares capture sessions with the training rows, so it
  overstates performance on other captures (F1, F3, F6). Grouping exact duplicates does not fix this; holding out
  stretches of a capture narrows the gap but does not close it (F8).
- **Few sessions per class.** Most classes are one capture block in each raw file, so no split can hold out a whole
  session of benign traffic, and all "different session" evidence rests on one train capture and one test capture
  per class.
- **Single splits.** Validation numbers are from one fold (fold 0 / one seeded split), with about 1,000 benign
  validation rows, so a benign FPR has a standard error of roughly 0.7–1 percentage point. No cross-validation spread
  is reported yet.
- **Test-set reuse.** The 200-tree setting was chosen by comparing scores on the test subset, so 84.46% is exploratory.
  The Stage C report is for reporting only. The D0 test numbers were also used once to choose a validation method
  (ADR-009); that will not be repeated for any choice.
- **Threshold not re-checked.** The alert threshold t = 0.70 is PROVISIONAL. It was chosen for the v1 model and has not
  been re-checked for the v2 replay model; the re-sweep waits for the Stage D feature decision (ADR-004).
- **v2 replay model not fully evaluated in replay.** The full-test REPLAY report (Stage C) is for the v1 model. The v2
  model's test numbers come from the report-only Stage D0 evaluation of an identically configured fit
  (`results/stageD0_test_v2_metrics.json`). Its latency and RAM are not measured (30.4 MB on disk).
- **Feature validity.** IAT is a capture-clock artifact (F11). 9 features depend on capture state, batching or the lab
  hosts, and 12 have unpublished formulas (F12, `docs/FEATURES.md`). The definitions come from the CICIoMT2024
  *preprint* (the journal version was not read). The CIC extractor code was not found, so parity with any live
  extractor cannot be proven yet. No live features exist yet.
- **Replay ≠ live.** All results stream pre-computed dataset rows. They say nothing about live traffic, the Pi, MQTT
  over mTLS, or the Cloudflare Tunnel path.
- **Uncalibrated probabilities.** `max_proba` / `attack_proba` are model scores, not confidences (F5).
- **Hardware.** Latency was measured on a dev PC (Intel Core Ultra 7 155H), not on the Raspberry Pi.
- **Missing class.** `DDoS Connect Flood` is not in the processed samples, so the MQTT demo covers four MQTT classes.

---

## 4. Likely viva questions

**Q: Your validation macro F1 is 0.97 but test is 0.83. Which one is right?**
A: Neither is a live-traffic number. The validation split comes from the same capture sessions as the training data,
so it is optimistic; the test subset comes from other captures and is closer to what new traffic would look like. The
benign FPR shows the gap most clearly: 4.33% on grouped validation vs 21.50% on the test subset
(`results/stageA_validation_summary.csv`, `results/replay_20261201T092340Z-7e9f/metrics.json`).

**Q: Did you tune on the test set?**
A: The earlier 200-tree choice was made on the test subset, and we say so: 84.46% is exploratory. From Stage A on,
every choice (the alert threshold t = 0.70, the split, n_jobs) was made on validation data from train. The Stage C test
report is labelled reporting-only.

**Q: Why not just drop duplicate rows?**
A: We grouped them instead, so no identical vector is on both sides of the split (ADR-001). It barely changed the
score (0.9723 grouped vs 0.9673 random), which showed that exact duplicates are not the main leak; session-level
similarity is.

**Q: What is IAT, and why is it your top feature?**
A: It is the dataset's inter-arrival time feature, importance 0.2168. In the data, each class sits at its own almost
constant IAT value, and test values are shifted slightly upwards, which looks like a capture clock rather than traffic
behaviour. Without IAT, validation macro F1 falls from 0.9723 to 0.8785. Whether to keep it is decided in Stage D,
after checking the feature definitions against the dataset's sources.

**Q: Why does benign traffic get flagged as ARP Spoofing?**
A: 163 of 1,000 benign test rows were predicted ARP Spoofing. Our hypothesis, still to be tested, is that ARP spoofing
captures mostly contain ordinary traffic that the attacker relays, so the flow features look benign. ARP spoofing may be
better caught by a rule that watches IP–MAC bindings than by the flow model.

**Q: Is this live intrusion detection?**
A: No. Everything so far is REPLAY of pre-computed dataset rows, and every output is labelled REPLAY. Live detection
needs features computed from real packets that provably match the dataset's definitions (Stage D), which we have not
done yet.

**Q: What does the "confidence" number mean?**
A: We don't show a confidence. The model's probability scores are not calibrated: in one bin the average score was
0.45 while only 27.8% of rows were attacks (`results/stageB_calibration_bins.csv`).

**Q: Can it run on a Raspberry Pi?**
A: Not measured yet. On the dev PC it handles about 17,000 records/s in batches and 14 ms per single record, and the
model adds about 236 MB of RAM (`results/latency_stageB.csv`). Pi measurements are planned for Stage E.

**Q: How do you know train and test are different sessions?**
A: Three independent checks in Stage D0. A classifier separates train rows from test rows with AUC 0.971
(`results/stageD0_adversarial_auc.csv`); only 0.84% of raw test rows have an exact copy in raw train, and none of
those are benign (`results/stageD0_overlap.csv`); and IAT distributions differ strongly per class
(`results/stageD0_iat_shift.csv`).

**Q: Why did you re-sample the data, and did you choose v2 because it scored better?**
A: The original samples took the first N rows of each class, so each class came from one early stretch of its capture
(the benign sample was the first 2.6% of its capture, `results/stageD0_blocks.csv`). We switched to a seeded random
sample for that methodological reason. The decision was made when Stage D0 was approved, before any v2 test result
existed; the ADR text was written afterwards and says so (ADR-008). The v2 test
evaluation was run for reporting only.

**Q: Which validation method do you trust?**
A: The one that holds out whole stretches of each capture (segment-grouped). It gives a benign FPR of 7.93%, closer
to the 11.10% on a different capture than the 4.96% from the duplicate-grouped split, but still optimistic
(`results/stageD0_validation_comparison.csv`). We could not hold out whole sessions, because benign traffic is one
capture block in the training file. It is now the fixed validation method for all future choices (ADR-009), and we
state openly that it stays optimistic.

**Q: Which model does the demo use, and why did you change it?**
A: Since Stage D0, the demo uses `rf200_v2_full`: the same Random Forest settings, trained on the seeded random v2
sample instead of the first-N v1 sample (ADR-010). We changed the sample because of how the v1 sample was drawn
(F7), not because of a test score. The old model can still be selected with `--dataset v1`.

**Q: Why is the IPS not blocking anything?**
A: A false block could delay cardiac telemetry, so blocking is a safety issue. The system is detection-only until
Stage G, and then starts in dry-run mode with an allowlist, a time limit on blocks and a kill switch, in an isolated lab
network only.

**Q: What is IAT in this dataset, and why did you drop it?**
A: The paper defines it as the time since the previous packet, but about half the rows in the window-10 classes hold
a value that, multiplied by 10, is a Unix timestamp from the capture days. Each class sits in its own time interval,
and the test rows continue exactly where the train rows stop (`results/stageD_iat_decoded.csv`). So IAT tells the
model *when* a row was captured. Live traffic has a different clock, so the feature cannot carry over. Dropping it
costs about 16 points of macro F1 on validation (`results/stageD_ablation.csv`), and we report that cost.

**Q: Why not just use the 45 features live?**
A: Only 24 are plain per-packet values we can reproduce. The others depend on the capture clock, on flow state that
accumulates from the start of a capture file, or on formulas that are not published (`docs/FEATURES.md`). Feeding the
model features computed differently from its training data would give meaningless predictions.

**Q: Why does benign traffic get flagged as ARP Spoofing?**
A: In the dataset, ARP Spoofing rows contain ARP packets no more often than benign rows (5.0% vs 5.0%). They are
mostly ordinary traffic recorded during the attack, so the classifier learns that capture's traffic mix, not the
spoofing itself (`results/stageD_arp_*.csv`). The spoofing mechanism (changed IP–MAC bindings) is better caught by
a simple rule-based ARP monitor.
