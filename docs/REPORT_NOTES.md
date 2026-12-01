# REPORT NOTES (for the FYP report and viva)

Report-ready material, updated at the end of every stage. Every number here was produced by a run in this repo and points to
a file in `results/`. Wording rules (CLAUDE.md): say "on a sampled 17,186-row multiclass test subset", never "on the
CICIoMT2024 dataset"; replay is not live; probabilities are not confidences.

Last updated: 2026-12-01, after the Stage C review.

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
- The replay result reproduces the earlier offline RF200 run exactly: 84.46% accuracy, 83.04% macro F1
  (`results/replay_20261201T092340Z-7e9f/metrics.json`; earlier run in `results/random_forest_tuning_results.csv`,
  row "More Trees").
- The provisional alert threshold t = 0.70 (chosen on validation, ADR-004) lowers the test benign FPR to 15.6% (156 / 1,000)
  and raises missed attacks from 63 to 78 out of 16,186 (`results/replay_20261201T092340Z-7e9f/metrics.json`).
- Scores are not calibrated: in the 0.4–0.5 bin of `attack_proba`, the mean score was 0.450 but only 27.8% of the 36
  rows were attacks (`results/stageB_calibration_bins.csv`).
- Latency on the dev PC (not the Pi), single-threaded: 14.1 ms for one record, 17,374 records/s at batch 1,024;
  loading the model adds about 236 MB RSS (`results/latency_stageB.csv`).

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

### Earlier work (before the IDS stages)
| path | what it shows |
|---|---|
| `results/random_forest_tuning_results.csv` | RF variants on the test subset: baseline 84.14% / 82.56%, 200 trees 84.46% / 83.04%, limited depth, balanced classes. **Exploratory: chosen on the test subset.** |
| `results/random_forest_feature_importance.csv` | RF impurity importances (IAT 0.2168 top) |
| `results/ciciomt2024_*`, `results/ciciot2023_*`, `results/chart_*.png` | earlier cross-dataset **binary** study (notebooks): confusion matrices, SHAP, model comparison, class distributions. Different task and setup; its near-perfect binary scores (e.g. RF F1 0.9995 in `results/ciciomt2024_model_comparison.csv`) must not be compared with the 18-class IDS numbers. Setup not re-audited in the IDS stages. |

---

## 3. Limitations and threats to validity

- **Sampling.** The v1 samples keep the first N rows per class in raw-file order (≤5,000 train, ≤1,000 test), so each
  class comes from one contiguous stretch of a capture. Ping Sweep (740 / 186) and Recon VulScan train (2,173) are
  below the cap. Within-file exact duplicates are 21.7% of train and 28.8% of test (`docs/PROGRESS.md`, Stage 0).
  Stage D0 builds a seeded random re-sample.
- **Same-session leakage.** Validation carved from train shares capture sessions with the training rows, so it
  overstates performance on other captures (F1, F3). Grouping exact duplicates does not fix this.
- **Test-set reuse.** The 200-tree setting was chosen by comparing scores on the test subset, so 84.46% is exploratory.
  The Stage C report is for reporting only.
- **Feature validity.** IAT appears to be a capture-clock artifact (F4). The definitions of the 45 features have not
  yet been checked against primary sources (Stage D). No live features exist yet.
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

**Q: Why is the IPS not blocking anything?**
A: A false block could delay cardiac telemetry, so blocking is a safety issue. The system is detection-only until
Stage G, and then starts in dry-run mode with an allowlist, a time limit on blocks and a kill switch, in an isolated lab
network only.
