# PROGRESS

All numbers below come from commands run in this repo. Where a number is copied from the handoff and was not re-run,
it is marked "(handoff, not re-run)".

---

## Stage 0: repo audit (2026-12-01)

No code was created or changed. The data files were read only. Throwaway audit scripts were kept outside the repo.

### Environment

| Item | Value |
|---|---|
| Shell used by Claude Code | Git Bash (PowerShell is also available) |
| Python command | `conda run -n ciciomt python ...`. Works. Interpreter: `C:\Users\E16\miniconda3\envs\ciciomt\python.exe` |
| Python | 3.10.21 (Anaconda, MSC v.1942 64-bit) |
| scikit-learn | 1.7.2 |
| pandas | 2.3.3 |
| numpy | 2.2.6 |
| joblib | 1.6.0 |
| xgboost | 3.2.0 |
| scipy | 1.15.3 |
| pytest | **not installed** in `ciciomt` (needed from Stage A) |

Note: `where python` inside the env also lists `C:\Espressif\tools\python\python.exe` and the WindowsApps stub, so
always use `conda run -n ciciomt` or the full env path. Never use bare `python`.

### Git

- Branch `main`. `git rev-list --left-right --count main...origin/main` gave `0 0`, so the branch is **in sync with
  origin/main** according to the last fetch (no fetch was run). The handoff said "ahead by 2".
- Last commit: `bb52b7b Fixed dataset ignore rules`.
- Untracked: `CLAUDE.md`, `START_HERE_prompts.md`, `analyze_feature_importance.py`, `tune_random_forest_multiclass.py`,
  `docs/`, `results/random_forest_feature_importance.csv`, `results/random_forest_tuning_results.csv`.
- `.gitignore` matches the handoff (`/data/`, `__pycache__/`, `*.py[cod]`, `.venv/`, `*.joblib`, `*.pkl`, `*.model`, `*.npy`).
  Still, `models/*.pkl` are **tracked** (committed before the ignore rule). They come from earlier binary-classification
  work (README "cross-dataset generalization study", notebooks 01–19), not from the CICIoMT multiclass IDS work.

### Tree (data contents: names and sizes only)

- Root scripts: 15 `.py` files (listed below).
- `models/`: 12 earlier-project models (`ciciomt2024_*` and `ciciot2023_*`: `.keras`, `.pkl`, `.json`). There is no IDS model bundle.
- `notebooks/`: 19 notebooks from the earlier study. `02_preprocessing_ciciot2023.ipynb` is 0 bytes.
- `results/`: earlier-study charts and CSVs, plus `random_forest_tuning_results.csv` and `random_forest_feature_importance.csv`.
- `data/raw/kaggle_ciciomt2024/`: `train.csv` 1,702,436,224 B, `test.csv` 377,916,846 B (not opened).
- `data/processed/ciciomt2024/` (SHA-256 recorded for Stage A metadata):

| File | Bytes | SHA-256 |
|---|---|---|
| train_multiclass.csv | 21,388,373 | f88627760386decccf3dd00de173ae38873de9d473718a150fd15043ce4aa47e |
| test_multiclass.csv | 4,352,653 | 60dbc5a26e2bac33a26ce78c5b2d167a554575d2573e80897eb72e76ee7f851f |
| train_binary.csv | 21,388,373 | 2e92e3dbc522c58fbebadf7e4d56ae47925e6d9eca740e12099e514cda1321b8 |
| test_binary.csv | 4,352,653 | 1495cdd5831b6735b6093bc85b537ba6c79c2f165981e591fee63851cff63382 |
| train_binary_balanced.csv | 2,653,915 | e1ff2cdc27864693fb6d3d6eb52e1a88447be0b89de58315ac599a272f92d95c |
| test_binary_balanced.csv | 523,699 | 243018b6c9221aad11cabbe2ec3ab5497e1c4773ce2509df41f0144fcefe4b2b |

### Root scripts

All of them use relative paths, so they must be run from the repo root. All match the handoff's description unless noted.

| Script | What it does | In → Out | Matches handoff? |
|---|---|---|---|
| check_classes.py | Counts labels in raw train (chunks of 200k, `usecols=["label"]`) | raw train.csv → stdout | Yes |
| check_test_classes.py | Same for raw test | raw test.csv → stdout | Yes |
| create_binary_sample.py | Streams the raw file and keeps the **first** ≤5,000 (train) / ≤1,000 (test) rows of each label **in file order** (`head`), adds `binary_label`, then shuffles (seed 42) | raw → `train_binary.csv`, `test_binary.csv` | Partly. The name says "binary", but the output is the 18-class capped sample. Sampling is not random. |
| create_balanced_binary_sample.py | 5k benign + 5k attack split evenly over 17 attack classes (train), and 1k + 1k (test) | `*_binary.csv` → `*_binary_balanced.csv` | Yes |
| check_features.py | Shape/NaN/inf/dtype check on the balanced binary files | → stdout | Yes |
| train_random_forest.py | Binary RF100 on the balanced files | → stdout | Yes |
| train_xgboost.py | Binary XGB (100 trees, depth 6, lr 0.1) on the balanced files | → stdout | Yes |
| create_multiclass_sample.py | Caps each class at 5,000/1,000 from `*_binary.csv` and reshuffles | → `*_multiclass.csv` | Partly. The caps are already met, so the output has **the same rows** as `*_binary.csv` in a different order (checked: identical row multisets). |
| check_multiclass_features.py | NaN/inf/dtype check on the multiclass files | → stdout | Yes |
| train_random_forest_multiclass.py | RF100 18-class, train → **test** | → stdout | Yes |
| train_xgboost_multiclass.py | XGB 18-class with LabelEncoder | → stdout | Yes |
| check_train_test_overlap.py | Exact 45-feature row overlap train↔test | → stdout | Yes |
| analyze_confusion.py | RF100 trained, then the top-15 off-diagonal confusion pairs on test | → stdout | Yes |
| tune_random_forest_multiclass.py (untracked) | 4 RF configs scored **on test** | → `results/random_forest_tuning_results.csv` | Yes. The CSV values match the handoff (RF200: acc 0.84458, macro F1 0.83036). |
| analyze_feature_importance.py (untracked) | RF200 on the full train, then impurity importances | → `results/random_forest_feature_importance.csv` | Yes. Top 10 match the handoff (IAT 0.2168 …). |
| experiment_feature_selection.py | — | — | **Not present in repo** (decision 2026-12-01: noted and moved on; may be added later). `results/feature_selection_results.csv` does not exist either. |

### Feature contract (45 features, file order)

Train and test multiclass (and all 4 other processed files) have **identical** 47-column headers in the same order:
45 features + `label` + `binary_label`. All 45 are numeric, with 0 NaN and 0 inf in both multiclass files.

```
 1 Header_Length    13 cwr_flag_number  25 TCP        37 Std
 2 Protocol Type    14 ack_count        26 UDP        38 Tot size
 3 Duration         15 syn_count        27 DHCP       39 IAT
 4 Rate             16 fin_count        28 ARP        40 Number
 5 Srate            17 rst_count        29 ICMP       41 Magnitue
 6 Drate            18 HTTP             30 IGMP       42 Radius
 7 fin_flag_number  19 HTTPS            31 IPv        43 Covariance
 8 syn_flag_number  20 DNS              32 LLC        44 Variance
 9 rst_flag_number  21 Telnet           33 Tot sum    45 Weight
10 psh_flag_number  22 SMTP             34 Min
11 ack_flag_number  23 SSH              35 Max
12 ece_flag_number  24 IRC              36 AVG
```
Note the spaces in `Protocol Type`, `Tot sum` and `Tot size`, and the dataset's own spelling `Magnitue`.

### Labels (exact strings, from the data)

`binary_label` is present and consistent (`label == "benign"` ⇔ `binary_label == 0`) in both files.

| label | train_multiclass | test_multiclass |
|---|---|---|
| ARP Spoofing | 5000 | 1000 |
| DDoS ICMP | 5000 | 1000 |
| DDoS Publish Flood | 5000 | 1000 |
| DDoS SYN | 5000 | 1000 |
| DDoS TCP | 5000 | 1000 |
| DDoS UDP | 5000 | 1000 |
| DoS Connect Flood | 5000 | 1000 |
| DoS ICMP | 5000 | 1000 |
| DoS Publish Flood | 5000 | 1000 |
| DoS SYN | 5000 | 1000 |
| DoS TCP | 5000 | 1000 |
| DoS UDP | 5000 | 1000 |
| Malformed Data | 5000 | 1000 |
| OS Scan | 5000 | 1000 |
| Ping Sweep | 740 | 186 |
| Port Scan | 5000 | 1000 |
| Recon VulScan | 2173 | 1000 |
| benign | 5000 | 1000 |
| **total (18 classes)** | **82,913** | **17,186** |

### Duplicates and overlap

- Train↔test exact 45-feature overlap: **5 rows**. This confirms the handoff.
- **New:** many exact duplicate rows *within* each file. Train: 18,026 / 82,913 (21.7%). Test: 4,951 / 17,186 (28.8%).
  They are concentrated in DDoS ICMP (train 4,841 / test 964), DoS ICMP (4,599 / 866), DDoS TCP (2,920 / 990),
  DoS TCP (2,196 / 638), DoS SYN (1,850 / 38), DDoS SYN (45 / 931), OS Scan (782 / 242). No feature vector carries two different labels.
  Effective class sizes are therefore much smaller than 5,000/1,000 for several classes.

### IAT sanity check (read-only)

Overall (train, n=82,913): min 0, 25% 84,666,480, 50% 84,678,870, 75% 84,696,620, max 169,464,300, mean ≈ 84.70 M.
Overall (test, n=17,186): min 0, 25% 84,666,980, 50% 84,679,180, 75% 84,696,910, max 169,470,400, mean ≈ 84.76 M.

Per class (rounded; full table from the audit run):

| label | train 25% | train 50% | train 75% | test 25% | test 50% | test 75% |
|---|---|---|---|---|---|---|
| ARP Spoofing | 0.006 | 169,402,130 | 169,402,620 | 0.005 | 169,402,750 | 169,402,750 |
| DDoS ICMP | 84,697,080 | 84,697,096 | 84,697,100 | 84,700,984 | 84,700,984 | 84,700,984 |
| DDoS Publish Flood | 84,666,960 | 84,666,970 | 84,666,980 | 84,666,980 | 84,666,984 | 84,666,984 |
| DDoS SYN | 84,696,420 | 84,696,424 | 84,696,430 | 84,696,500 | 84,696,500 | 84,696,500 |
| DDoS TCP | 84,696,024 | 84,696,040 | 84,696,056 | 84,696,150 | 84,696,150 | 84,696,150 |
| DDoS UDP | 84,696,610 | 84,696,616 | 84,696,616 | 84,696,910 | 84,696,910 | 84,696,910 |
| DoS Connect Flood | 84,662,360 | 84,662,370 | 84,662,376 | 84,667,050 | 84,667,050 | 84,667,050 |
| DoS ICMP | 84,679,540 | 84,679,540 | 84,679,544 | 84,679,610 | 84,679,610 | 84,679,610 |
| DoS Publish Flood | 84,666,480 | 84,666,490 | 84,666,490 | 84,666,504 | 84,666,504 | 84,666,510 |
| DoS SYN | 84,674,640 | 84,674,650 | 84,674,660 | 84,674,744 | 84,674,744 | 84,674,744 |
| DoS TCP | 84,670,904 | 84,670,910 | 84,670,910 | 84,670,990 | 84,670,990 | 84,670,990 |
| DoS UDP | 84,678,860 | 84,678,870 | 84,678,870 | 84,679,176 | 84,679,176 | 84,679,176 |
| Malformed Data | 0.0003 | 169,323,360 | 169,323,380 | 0.0004 | 169,323,400 | 169,323,410 |
| OS Scan | 0.0004 | 169,410,370 | 169,410,400 | 0.0000 | 169,410,450 | 169,410,450 |
| Ping Sweep | 0.006 | 84,705,265 | 169,410,540 | 0.0065 | 84,705,270 | 169,410,540 |
| Port Scan | 0.0000 | 169,410,260 | 169,410,260 | 0.0000 | 169,410,260 | 169,410,260 |
| Recon VulScan | 0.0018 | 169,453,250 | 169,453,280 | 0.0047 | 169,453,300 | 169,453,310 |
| benign | 0.028 | 169,464,080 | 169,464,210 | 0.026 | 169,470,340 | 169,470,350 |

Observations only (the investigation belongs to Stage D):
- Same pattern as the CICIoT2023 note. Values cluster at ~84.66–84.70 M or ~169.3–169.5 M, and the interquartile range
  is a few tens of units at most.
- Each class sits at its **own near-constant value** (e.g. test DDoS SYN: 25/50/75% all 84,696,500). Test values are
  slightly *higher* than train values for almost every class, which looks like a clock that moved on between captures.
- Several classes (benign, ARP Spoofing, the recon classes, Malformed Data) are bimodal: either ≈0 or ≈169 M.
- So IAT very likely tells the model *when/which capture* a row came from, not how the traffic behaves. That would
  explain why it is the top RF feature (0.2168), and live detection would suffer badly from it.
- The first-N-rows-in-file-order sampling (see `create_binary_sample.py`) probably makes this worse, because each
  class sample comes from one contiguous stretch of a capture.

### Handoff vs repo: mismatches

1. `experiment_feature_selection.py` is **missing**, not just "run unconfirmed". No result file exists.
2. Git: in sync with origin/main (0/0), not "ahead by 2".
3. `train_binary.csv`/`test_binary.csv` are the 18-class capped samples. `*_multiclass.csv` contain the same rows reshuffled.
4. Sampling took the first N rows per class in file order, not a random sample. The handoff says only "capped".
5. Large within-file duplicate rate (21.7% train, 28.8% test). The handoff doesn't mention it.
6. The handoff's class list is cut off. The real 18 labels are above. They include `DoS TCP`, `DoS UDP`,
   `DoS Publish Flood` and `Ping Sweep`.
7. `models/*.pkl` are tracked in git despite `*.pkl` in `.gitignore`. They belong to the earlier study.
8. pytest is not installed in `ciciomt`.

Matches: env name/Python 3.10, row counts 82,913 / 17,186, 10,000 / 2,000 balanced, 45 features + label (+ binary_label),
no NaN/inf, 5-row overlap, the tuning numbers and the top-10 importances.

### Commands run

```
git status; git log --oneline -10; git ls-files models results; git rev-list --left-right --count main...origin/main
sha256sum data/processed/ciciomt2024/*.csv
conda run -n ciciomt where python
conda run -n ciciomt python -c "import sys, sklearn, pandas, numpy, joblib, xgboost, scipy; print(...)"
conda run -n ciciomt python <scratch>/audit.py    # headers, labels, IAT stats (nrows=0 / usecols)
conda run -n ciciomt python <scratch>/audit2.py   # binary vs multiclass row sets, NaN/inf, within-file dups
conda run -n ciciomt python <scratch>/audit3.py   # dups per class, train/test overlap
```
(The audit scripts were throwaway and were not added to the repo. Only processed files were read. `data/raw/` was not opened.)

### Open issues

- IAT artifact (Stage D, but it affects how much the Stage A–C metrics mean).
- Within-file duplicates inflate the scores and make a random validation split leak (the same vector lands in both halves).
- ~~pytest needs installing~~ Resolved: pytest 9.1.1 installed in `ciciomt` (2026-12-01). sklearn/numpy/pandas unchanged.
- ~~Untracked tuning/importance scripts~~ Resolved: committed by the user in `84b2a56`.
- First-N-in-file-order sampling: parked. Becomes Stage D0 (random resample into `*_v2.csv`). See the roadmap.

---

## Stage A: model packaging (2026-12-01)

### Done
- **Housekeeping:**
  - pytest 9.1.1 installed in `ciciomt`;
  - the user committed the tuning/importance scripts in `84b2a56`;
  - Stage D0 added to the roadmap;
  - `experiment_feature_selection.py` marked not present (commit `ab3b514`).
- **`ids/config.py`:** repo-relative paths, `RANDOM_STATE=42`, `LABEL_COLUMNS`.
- **`ids/schema.py`:** `feature_columns_from_csv`, `feature_hash`, `validate_features` and `SchemaError`. It rejects
  missing columns, unknown extra columns, non-numeric or bool columns, and NaN/inf. It reorders to the contract order.
- **`ids/model_io.py`:** `save_bundle` / `load_bundle`. Loading checks the model file's SHA-256, `feature_names_in_`
  and `classes_` against the meta, and warns on a library version mismatch.
- **`scripts/export_ids_model.py`:** duplicate report, grouped + random splits, three validation fits, two saved bundles.
- **`tests/`:** 15 tests (schema, bundle integrity, version warning, fresh-process prediction parity on the real bundle).
- **`DECISIONS.md`:** ADR-001 (grouped split), ADR-002 (two bundles; no-IAT is report-only), ADR-003 (bundle format).

### Commands run
```
conda install -n ciciomt -y pytest                         # -> pytest 9.1.1
conda run -n ciciomt python scripts/export_ids_model.py    # ~60 s wall time
conda run -n ciciomt python -m pytest -q                   # 15 passed in 5.34s
```

### Results (validation inside `train_multiclass.csv`; the test file was not read)

Duplicates (`results/stageA_duplicates_per_class.csv`): there are 82,913 rows and 64,887 unique vectors.

| label | rows | unique | dup rows | largest group |
|---|---|---|---|---|
| ARP Spoofing | 5000 | 4966 | 34 | 4 |
| DDoS ICMP | 5000 | 159 | 4841 | 637 |
| DDoS Publish Flood | 5000 | 5000 | 0 | 1 |
| DDoS SYN | 5000 | 4955 | 45 | 12 |
| DDoS TCP | 5000 | 2080 | 2920 | 155 |
| DDoS UDP | 5000 | 5000 | 0 | 1 |
| DoS Connect Flood | 5000 | 5000 | 0 | 1 |
| DoS ICMP | 5000 | 401 | 4599 | 178 |
| DoS Publish Flood | 5000 | 5000 | 0 | 1 |
| DoS SYN | 5000 | 3150 | 1850 | 69 |
| DoS TCP | 5000 | 2804 | 2196 | 169 |
| DoS UDP | 5000 | 5000 | 0 | 1 |
| Malformed Data | 5000 | 5000 | 0 | 1 |
| OS Scan | 5000 | 4218 | 782 | 47 |
| Ping Sweep | 740 | 689 | 51 | 4 |
| Port Scan | 5000 | 4433 | 567 | 12 |
| Recon VulScan | 2173 | 2032 | 141 | 47 |
| benign | 5000 | 5000 | 0 | 1 |

Grouped split (StratifiedGroupKFold fold 0):
- train 66,453 / val 16,460, with 0 groups on both sides;
- validation share per class: 18–21% for most classes, but DDoS ICMP 26.9% and DoS ICMP 13.0%.

Random split: in 3,856 of 16,583 validation rows (23.3%), the exact same vector is also in train.

`results/stageA_validation_summary.csv`:

| fit | features | accuracy | macro P | macro R | macro F1 | benign FPR | attack detection rate |
|---|---|---|---|---|---|---|---|
| a: grouped split | 45 | 0.9790 | 0.9751 | 0.9698 | **0.9723** | **0.0433** | 0.9962 |
| b: random split (comparison) | 45 | 0.9779 | 0.9708 | 0.9644 | 0.9673 | 0.0540 | 0.9969 |
| c: grouped split, no IAT | 44 | 0.8906 | 0.8790 | 0.8805 | 0.8785 | 0.0768 | 0.9938 |

Benign FPR = the share of benign validation rows predicted as any attack class (1,015 benign validation rows).
Per-class F1 is in `results/stageA_per_class.csv`. Without IAT, the flood classes drop the most:
- DoS ICMP 0.999 → 0.741;
- DoS UDP 0.998 → 0.790;
- DDoS UDP 0.998 → 0.800;
- DDoS TCP and DoS TCP 1.000 → 0.809;
- DDoS ICMP 1.000 → 0.849.

Bundles:

| bundle | role | rows fit | size | sha256 (prefix) |
|---|---|---|---|---|
| `rf200_trainval` | selection | 66,453 | 20.2 MB | 6553e0fcb578 |
| `rf200_full` | deployable (replay) | 82,913 | 23.53 MB | cd87f2458b8b |

Feature hash: `fb55f808ff0c9732ee7304f1464d33ff075fa6c58227a85d88b4faeba17470f3`. It equals the hash of the train and
test multiclass headers, and a test checks this. 23.5 MB on disk is fine for a Raspberry Pi, but the RAM it needs once
loaded has not been measured (Stage B/E).

### Interpretation / open issues
- **Validation is much higher than the earlier test score.** Grouped validation gives accuracy 0.979 / macro F1 0.972.
  The earlier exploratory run on the sampled 17,186-row test subset gave 84.46% / 83.04% (handoff, not re-run here).
  For example, DDoS vs DoS Publish Flood is F1 1.000 on validation, but it was the largest confusion on test (738).
  The most likely reason: validation rows come from the same capture stretches as the training rows (the
  first-N-rows sampling, plus per-class IAT clock values; see Stage 0). Test rows come from different captures, with
  shifted IAT values. **So the in-train validation score is optimistic.** It is fine for comparing configurations, but
  it is not an estimate of performance on new traffic. Stages D0/D should address this.
- Removing IAT costs about 9 points of macro F1 on validation, so the model leans on it heavily. This is consistent
  with the Stage 0 artifact hypothesis but doesn't prove it. The decision is deferred to Stage D.
- The benign FPR on validation is 4.3% (44 of 1,015) even in this favourable setting. The wrong predictions were
  ARP Spoofing 27, OS Scan 9, Malformed Data 5, Ping Sweep 2 and Recon VulScan 1, from `rf200_trainval` on the grouped
  validation rows (a one-off scratch check). This is the same pattern as the handoff (benign → ARP Spoofing).
- `rf200_full` is the replay model for Stages B/C, as instructed. It still uses IAT.

---

## Stage B: detection engine (2026-12-01)

### Done
- **`ids/detector.py`:**
  - `Detector.from_bundle()` and `predict(df)` return `predicted_class`, `is_attack`, `max_proba`, `benign_proba`,
    `attack_proba` and `alert`, with the index aligned to the input.
  - It runs `validate_features` first and makes one `predict_proba` call per batch.
  - `apply_alert_policy()` supports `predicted_attack` (the default) and `attack_proba_threshold`.
  - Inference uses n_jobs = 1.
- **`ids/config.py`:** `DEFAULT_BUNDLE`, `ALERT_POLICY`, `MIN_ATTACK_PROBA = 0.70` (PROVISIONAL), `INFERENCE_N_JOBS = 1`.
- **`scripts/choose_threshold.py`:** validation-only sweep on the grouped and random splits, plus a calibration table.
- **`scripts/bench_latency.py`:** latency and throughput for batch sizes 1/32/256/1024, with n_jobs −1 and 1.
- **`tests/test_detector.py`:** 13 tests, 28 in total.
- **ADR-004** (alert policy, PROVISIONAL t = 0.70, alert threshold separate from the IPS block rule) and
  **ADR-005** (n_jobs = 1).
- **Roadmap Stage E:** added alert aggregation into incidents (N alerts within T seconds, per source) and model RAM
  on the Pi.

### Commands run
```
conda run -n ciciomt python scripts/choose_threshold.py   # -> results/stageB_threshold_sweep.csv, stageB_calibration_bins.csv
conda run -n ciciomt python scripts/bench_latency.py      # -> results/latency_stageB.csv
conda run -n ciciomt python -m pytest -q                  # 28 passed in 5.40s
```

### Threshold sweep (validation only; rule: attack_proba ≥ t; recall is binary attack-vs-benign)

Grouped split: 1,015 benign / 15,445 attack. Random split: 1,000 / 15,583.

| rule | grouped FPR | grouped recall | grouped false alerts / missed | random FPR | random recall | random false alerts / missed |
|---|---|---|---|---|---|---|
| default (pred ≠ benign) | 4.33% | 99.62% | 44 / 59 | 5.40% | 99.69% | 54 / 48 |
| t = 0.50 | 6.60% | 99.86% | 67 / 21 | 7.90% | 99.83% | 79 / 27 |
| t = 0.60 | 5.12% | 99.66% | 52 / 53 | 5.90% | 99.74% | 59 / 41 |
| t = 0.65 | 3.84% | 99.59% | 39 / 64 | 4.90% | 99.63% | 49 / 57 |
| **t = 0.70 (chosen, PROVISIONAL)** | **3.15%** | **99.46%** | **32 / 83** | **3.80%** | **99.54%** | **38 / 72** |
| t = 0.75 | 2.66% | 99.24% | 27 / 117 | 3.20% | 99.33% | 32 / 104 |
| t = 0.80 | 1.87% | 98.98% | 19 / 157 | 2.60% | 99.08% | 26 / 144 |
| t = 0.85 | 1.08% | 98.66% | 11 / 207 | 1.60% | 98.74% | 16 / 197 |
| t = 0.90 | 0.69% | 98.12% | 7 / 291 | 0.90% | 98.17% | 9 / 285 |
| t = 0.95 | 0.10% | 96.95% | 1 / 471 | 0.20% | 96.87% | 2 / 488 |

Calibration of `attack_proba` on the grouped split (`results/stageB_calibration_bins.csv`):

| bin | n | mean score | observed attack share |
|---|---|---|---|
| [0.0, 0.1) | 802 | 0.014 | 0.001 |
| [0.1, 0.2) | 66 | 0.142 | 0.030 |
| [0.2, 0.3) | 31 | 0.243 | 0.129 |
| [0.3, 0.4) | 34 | 0.347 | 0.118 |
| [0.4, 0.5) | 36 | 0.450 | 0.278 |
| [0.5, 0.6) | 47 | 0.555 | 0.681 |
| [0.6, 0.7) | 50 | 0.647 | 0.600 |
| [0.7, 0.8) | 87 | 0.750 | 0.851 |
| [0.8, 0.9) | 146 | 0.856 | 0.918 |
| [0.9, 1.0] | 15161 | 0.998 | 0.9995 |

The middle bins are small and poorly calibrated. Do not show these scores as confidence.

### Latency (dev PC: Intel Core Ultra 7 155H, 16C/22T, 16.6 GB RAM, Windows 11 build 26300; not the Pi)

End to end = `Detector.predict` including validation. Median per batch, with throughput in brackets:

| batch | n_jobs = −1 (saved) | n_jobs = 1 (used, ADR-005) | n_jobs = 1 per record |
|---|---|---|---|
| 1 | 49.6 ms (20/s) | 14.1 ms (71/s) | 14.1 ms |
| 32 | 63.1 ms (507/s) | 17.2 ms (1,860/s) | 0.54 ms |
| 256 | 67.3 ms (3,804/s) | 32.0 ms (7,998/s) | 0.125 ms |
| 1024 | 79.0 ms (12,958/s) | 58.9 ms (17,374/s) | 0.058 ms |

Model-only times and p95 values are in `results/latency_stageB.csv`. Loading the model raises the process RSS from
125 to 360 MB (+236 MB).
Note: the CSV's `cpu` column holds Python's generic string ("Intel64 Family 6 Model 170"), and its `os` column says
"Windows 10" because that is what Python reports on Windows 11. The real CPU name came from `Get-CimInstance Win32_Processor`.

### Open issues
- The threshold and every Stage B rate come from optimistic in-train validation. Revisit after Stage D0 (ADR-004).
- The 236 MB in-process model RAM must be measured on the Pi (roadmap Stage E).
- Per-record alerts will be noisy on live traffic. Incident aggregation is planned for Stage E.

## Stage C: replay demonstration (2026-12-01)

### Done
- `ids/alerts.py`: `AlertSink` interface, `CsvSink` (alerts only, `results/ids_alerts_<run_id>.csv`), `SqliteSink`
  (`results/ids_alerts.sqlite`: `runs`, `alerts`, `replay_predictions`; the last is REPLAY-only, ADR-006). Both flush
  after every batch. Alert logs are gitignored.
- `ids/replay.py`: file order / seeded shuffle / class filter / limit, or a scenario file; `--rate` records/s
  (0 = max) and `--batch`; Ctrl+C marks the run `interrupted` and still closes the sinks. Refuses non-REPLAY mode.
- `ids/evaluation.py`: 18-class metrics and the binary alert view (benign FPR, detection, missed, alert volume).
- `scenarios/demo_burst.json`, `scenarios/demo_mqtt.json` (ADR-007).
- `scripts/run_replay.py` (console `[REPLAY]` lines per batch and per phase) and `scripts/eval_replay.py` (reports
  **both** alert policies from the same run: default and the PROVISIONAL t = 0.70).
- 15 new tests (sinks round trip, LIVE mode guards, limit, rate, scenarios, interrupt flush, metrics vs sklearn).

### Commands run
```
conda run -n ciciomt python -m pytest -q                                              # 43 passed in 7.02s
conda run -n ciciomt python scripts/run_replay.py --scenario demo_burst --rate 200 --batch 64   # run 20261201T092308Z-90df
conda run -n ciciomt python scripts/run_replay.py --scenario demo_mqtt  --rate 200 --batch 64   # run 20261201T092327Z-9cc6
conda run -n ciciomt python scripts/run_replay.py --rate 0 --batch 1024 --notes "full test sample, reference eval"  # run 20261201T092340Z-7e9f
conda run -n ciciomt python scripts/eval_replay.py --run-id 20261201T092340Z-7e9f    # -> results/replay_20261201T092340Z-7e9f/
```
Presentation speed (not run here): `conda run -n ciciomt python scripts/run_replay.py --scenario demo_mqtt --rate 20 --batch 10`
(1,000 records, about 50 s).

### Demo runs (REPLAY, 1,000 test rows each, 200 records/s, default policy, 5.0 s wall clock)

| scenario | benign_before (300) | attack burst (400) | benign_after (300) |
|---|---|---|---|
| demo_burst | 63 alerts | 400 alerts | 68 alerts |
| demo_mqtt | 63 alerts | 400 alerts | 68 alerts |

The benign phases are the same rows in both scenarios (ADR-007). Almost all benign alerts are predicted `ARP Spoofing`.

### Full test-sample REPLAY evaluation (test set: reporting only)
Run `20261201T092340Z-7e9f`, `rf200_full`, all 17,186 rows of `test_multiclass.csv`. Report:
`results/replay_20261201T092340Z-7e9f/report.md`.

- 18-class: **84.46% accuracy, macro F1 83.04%** on the sampled 17,186-row multiclass test subset. This exactly matches
  the earlier RF200 numbers (same training file, same `random_state=42`).
- Alerting:

| policy | benign FPR | false alerts | detection rate | missed attacks | alerts |
|---|---|---|---|---|---|
| default (pred ≠ benign) | **21.50%** | 215 / 1,000 | 99.61% | 63 / 16,186 | 16,338 |
| t = 0.70 (PROVISIONAL) | **15.60%** | 156 / 1,000 | 99.52% | 78 / 16,186 | 16,264 |

- Benign row of the confusion matrix: 785 benign, **163 ARP Spoofing**, 33 OS Scan, 13 Malformed Data, 6 Ping Sweep.
  Missed attacks (predicted benign): 57 Recon VulScan, 3 ARP Spoofing, 2 Ping Sweep, 1 OS Scan.
- Throughput (dev PC): 17,186 records in 2.90 s wall clock including logging (5,932/s); 1.07 s inside
  `Detector.predict` (16,071/s, in line with Stage B's ~17k/s at batch 1024).

### KEY FINDING: validation benign FPR was optimistic (recorded 2026-12-01 after user review)
- Benign false-positive rate of `rf200_full`, default policy (predicted class ≠ benign):
  - **4.33%** on grouped validation (44 / 1,015, `results/stageA_validation_summary.csv`, from `rf200_trainval`);
  - **5.40%** on random validation (54 / 1,000);
  - **21.50%** on the sampled 17,186-row test subset (215 / 1,000, `results/replay_20261201T092340Z-7e9f/metrics.json`).
- Interpretation (user decision): in-train validation was optimistic because of **same-session leakage**. Validation
  rows come from the same capture stretches as the training rows (first-N sampling, per-class IAT clock values), while
  test rows come from other captures. Stage D0 tests this directly by re-sampling randomly and checking whether raw
  train and raw test look like different sessions.
- 163 of the 215 test false alerts are ARP Spoofing. A hypothesis for Stage D is in the roadmap (ARP spoofing captures
  may be mostly normal-looking traffic; a rule-based ARP monitor is a candidate). **Not a decision.**
- Rule: no model, threshold or feature change may be justified by these test numbers. Use validation / D0 data only.

### Interpretation / open issues
- **Benign FPR on the test sample (21.5%) is about 4–5× the Stage B validation figure (4.3–5.4%).** In-train validation
  is optimistic (Stage A: same capture stretches), and the test benign rows come from different captures. On the test
  sample, 1 in 5 benign records raises an alert, mostly as ARP Spoofing. This is the most important finding for the
  FYP: a per-record alert stream would be very noisy on benign traffic. Stage D0 (random re-sample) and Stage E
  (incident aggregation) must address it. **Do not** tune the threshold on these test numbers (rule 3).
- The t = 0.70 threshold cuts false alerts by 27% (215 → 156), much the same relative cut as on validation, but the
  absolute FPR stays high.
- ~~Handoff said benign→ARP Spoofing = 162; this run gives 163.~~ **Closed (user, 2026-12-01):** the handoff's 162 came
  from the confusion analysis of the 100-tree baseline; this run uses RF200. Different models, so no discrepancy.
- `DDoS Connect Flood` is not in the processed samples, so the MQTT demo uses the four MQTT classes that are.
- Per-record `ts_utc` is the replay detection time, since the dataset rows have no capture timestamps.

---

## Stage D0: random re-sample (2026-12-01)

### Done
- Housekeeping: `models/*_xgboost.json` untracked too (`afbaeef`), after `*.pkl`/`*.keras` (`8a31a63`).
- `ids/sampling.py` + `scripts/build_v2_samples.py`: two-pass, chunked, read-only seeded sampling (ADR-008).
  Refuses to overwrite. Sidecar `*_multiclass_v2_meta.csv` (raw_row_index, block_id), scan cache `v2_scan_*.npz`,
  manifest `manifest_v2.json` (copy `results/stageD0_manifest.json`).
- `ids/training.py`: Stage A helpers moved here unchanged from `scripts/export_ids_model.py` (which now imports them),
  plus `duplicate_groups`, `grouped_split`, `per_class_group_split`, `split_coverage`.
  The v1 re-run reproduces `results/stageA_validation_summary.csv` exactly (checked in the script, tolerance 1e-12).
- `scripts/check_sessions.py`: checks (a)–(e) on whether raw train and raw test are different capture sessions.
- `scripts/compare_v2_validation.py`: v1 vs v2 validation, block-grouped (not computable), segment-grouped substitute,
  report-only v2 test.
- 9 new tests (52 total).

### Commands run
```
conda run -n ciciomt python scripts/build_v2_samples.py --split test    # 13.6 s (raw test 1,614,182 rows)
conda run -n ciciomt python scripts/build_v2_samples.py --split train   # 80.2 s (raw train 7,160,831 rows)
conda run -n ciciomt python scripts/check_sessions.py                   # 2 min 29 s
conda run -n ciciomt python scripts/compare_v2_validation.py            # 2 min 8 s
conda run -n ciciomt python -m pytest -q                                # 52 passed in 7.90s
```
Runtime check: the test split ran first. The projected train time (~1.5 min) was far under 10 min, so train was run.

### v2 samples (manifest)
- Raw train: 7,160,831 rows, sha256 `d78095e8ffcd…`; raw test: 1,614,182 rows, sha256 `6776674ff67c…`.
- `train_multiclass_v2.csv`: 82,913 rows, sha256 `0c9211504f1b…`; `test_multiclass_v2.csv`: 17,186 rows,
  sha256 `471d5274e94e…`. Same totals as v1, because the raw class sizes are the same and only Ping Sweep (740 / 186)
  and Recon VulScan train (2,173) are below the caps; they are taken whole, as in v1.
- Raw rows per class are in the manifest (e.g. benign 192,732 train / 37,607 test; ARP Spoofing 16,047 / 1,744).

### Are raw train and raw test different capture sessions? Yes, by every check
- **(a) File order** (`results/stageD0_blocks.csv`): raw train has 45 contiguous label blocks, raw test 20. In train,
  9 classes are one block (benign, ARP Spoofing, DDoS/DoS Publish Flood, Malformed Data, OS Scan, Ping Sweep, Port
  Scan, Recon VulScan); the floods have 2–7 blocks. In test, 16 classes are one block. Every v1 class sample sat inside
  one block and covered a small early stretch of it (train benign: first 2.6% of its block).
- **(b) Exact overlap** (`results/stageD0_overlap.csv`): only 13,533 of 1,614,182 raw test rows (0.84%) have their exact
  feature vector anywhere in raw train, all within the same class and only in DDoS ICMP, DDoS SYN, DDoS TCP, DoS ICMP,
  DoS SYN, DoS TCP and Port Scan. No benign, ARP or MQTT-class test row occurs in train.
- **(c) IAT shift** (`results/stageD0_iat_shift.csv`): KS statistic train vs test is 0.78–0.98 for the 11 flood/DoS
  classes, 0.49 for benign and ARP Spoofing, 0.11 for Ping Sweep.
- **(d) Adversarial validation** (`results/stageD0_adversarial_auc.csv`): an RF separates v2-train from v2-test rows
  with 5-fold AUC **0.971** (all classes, 45 features), **0.795 without IAT**. Benign: 0.903 / 0.677 without IAT.
  ARP Spoofing: 0.983 / 0.961. IAT has importance 0.44 in the separating model, then Srate 0.10 and Rate 0.10.
- **(e) IAT vs position** (`results/stageD0_iat_position.csv`): within single train blocks, Spearman(IAT, raw row
  position) is −0.77 (DDoS ICMP), +0.75 (DDoS UDP), −0.76 (DoS SYN), −0.46 (DoS UDP); near 0 for most others,
  benign 0.03. So IAT drifts with position in some captures but not all.

### Validation comparison (`results/stageD0_validation_comparison.csv`, `stageD0_per_class.csv`)

| data | fit | macro F1 | benign FPR | attack detection |
|---|---|---|---|---|
| v1 | a grouped (identical vectors) | 0.9723 | 4.33% | 99.62% |
| v1 | b random | 0.9673 | 5.40% | 99.69% |
| v1 | c grouped, no IAT | 0.8785 | 7.68% | 99.38% |
| v2 | a grouped (identical vectors) | 0.9666 | 4.96% | 99.67% |
| v2 | b random | 0.9655 | 6.80% | 99.73% |
| v2 | c grouped, no IAT | 0.8227 | 10.01% | 99.37% |
| v2 | d block-grouped | **not computable** (9 single-block classes incl. benign) | – | – |
| v2 | e segment-grouped (substitute for d) | 0.9456 | **7.93%** | 99.59% |
| v2 | f segment-grouped, no IAT | 0.7826 | 13.01% | 98.96% |

Segment-grouped: each raw block cut into 10 contiguous segments; per class, a seeded 20% of segments go to validation.
A first run with `StratifiedGroupKFold` on the same groups put **all benign rows in train** (benign FPR undefined), so it
was replaced by `per_class_group_split` before any comparison was made. Coverage: `results/stageD0_split_coverage.csv`.

### REPORT ONLY: v2-trained RF200 on `test_multiclass_v2.csv` (`results/stageD0_test_v2_*`)
Accuracy 88.39%, macro F1 86.79%, **benign FPR 11.10%** (111 / 1,000: ARP Spoofing 95, Malformed Data 6, OS Scan 6,
Recon VulScan 4), attack detection 98.63%, on the sampled 17,186-row v2 multiclass test subset. For comparison only,
v1 model on v1 test: 84.46% / 83.04% / 21.50%. Both the train and the test sample changed, so the difference is not
attributable to the model alone. Per class, DoS SYN F1 rose from 0.586 to 0.999 and DDoS SYN from 0.771 to 0.996, while
DDoS Publish Flood fell from 0.400 to 0.245. Not used for any choice (ADR-008).

### Interpretation / open issues
- Raw train and raw test are clearly different captures. That supports the same-session-leakage explanation for the
  validation/test gap: any split inside train keeps the same sessions on both sides.
- The block-grouped split the user asked for cannot be computed, because most classes, benign included, are one
  block in raw train. The segment-grouped substitute is the most test-like in-train method (benign FPR 7.93%) but does
  not reach the v2 test level (11.10%). ADR-009 makes it the validation method (accepted, see the follow-up below).
- Without IAT, every split loses a lot (v2 segment-grouped macro F1 0.9456 → 0.7826), and the adversarial AUC drops
  from 0.971 to 0.795. IAT is the strongest train-vs-test separator. This feeds the Stage D IAT decision.
- The ARP Spoofing confusion survives the re-sample (95 of 111 v2 test false alerts). Stage D hypothesis 6 stands.
- ~~Open: re-export on v2? Re-sweep the threshold?~~ Decided; see the follow-up below.

### Stage D0 follow-up: user decisions (2026-12-01)
1. **ADR-009 ACCEPTED.** The segment-grouped split is the validation method for all future threshold and feature
   choices. Recorded limitations: it holds out capture segments, not sessions (9 single-block classes incl. benign), and
   stays optimistic versus test (benign FPR 7.93% vs 11.10%). The test comparison was a one-time use and won't be repeated.
2. **v2 re-export (ADR-010).** `scripts/export_v2_model.py` → `models/rf200_v2_full.joblib` (30.4 MB, sha256
   `b3c2f1fcf36f…`, fit in 7.7 s) + `rf200_v2_full.meta.json`. Default for `run_replay.py` is now
   `--dataset v2` (`rf200_v2_full` + `test_multiclass_v2.csv`); `--dataset v1` selects `rf200_full` + `test_multiclass.csv`.
   `rf200_full` / `rf200_trainval` are unchanged. `bench_latency.py` is pinned to `rf200_full` (its results are v1).
   `eval_replay.py` recognises both test files as test-set (reporting-only) data.
3. **Threshold re-sweep deferred** until after Stage D (depends on the IAT decision). t = 0.70 stays PROVISIONAL and
   has not been re-checked for `rf200_v2_full` (ADR-004 update).

Commands run:
```
conda run -n ciciomt python scripts/export_v2_model.py
conda run -n ciciomt python -m pytest -q                                                   # 54 passed in 6.92s
conda run -n ciciomt python scripts/run_replay.py --scenario demo_burst --rate 200 --batch 64   # run 20261201T125431Z-006b
conda run -n ciciomt python scripts/run_replay.py --scenario demo_mqtt  --rate 200 --batch 64   # run 20261201T125445Z-9adc
conda run -n ciciomt python scripts/run_replay.py --dataset v1 --limit 64 --rate 0               # smoke test, run 20261201T125502Z-c795
```
The full test evaluation was **not** re-run (user instruction).

Demo runs (REPLAY, v2 model on v2 test rows, 200 records/s, default policy, 5.0 s wall clock each):

| scenario | benign_before (300) | attack burst (400) | benign_after (300) |
|---|---|---|---|
| demo_burst | 32 alerts | 400 alerts | 39 alerts |
| demo_mqtt | 32 alerts | 398 alerts | 39 alerts |

Compared with the v1 demo runs (63 / 400 / 68), the benign phases raise about half as many alerts. Both the model and
the benign rows changed (the scenarios now sample from `test_multiclass_v2.csv`), so this is not a model comparison.
These are test rows: nothing was tuned on them. In `demo_mqtt`, 2 of the 400 MQTT attack rows raised no alert.

## Stage D: feature-parity research (2026-12-01, IN PROGRESS: findings presented, live set not yet decided)

Plan approved with four user additions: PCAP sizes, a class-(a)-only ARP fit, an "own extractor" option, and effort +
risk for every option. No retraining, no bundle change, no test-set model use.

### Sources (details and links in `docs/FEATURES.md`)
- **S1, CICIoMT2024 page:** no definitions, no code; PCAPs behind a request form; no sizes.
- **S2, CICIoMT2024 preprint (Preprints.org, doi:10.20944/preprints202402.0898.v1):**
  - DPKT on tcpdump-split chunks; per-packet values **averaged over windows of 10 packets** (benign, ARP, recon,
    Malformed) **or 100** (all floods);
  - train/test = 80/20 **of PCAP files**;
  - Table 5 one-line definitions of 44 features.
- **S3, CICIoT2023 paper (Sensors 2023):** the same feature table; `Duration` = TTL.
- **Not found:** CIC extractor code (S4 mentions "supplementary material" but gives no link). The published journal
  version of S2 is paywalled and was not read.

### IAT (`results/stageD_iat_decoded.csv`)
- In all 7 window-10 classes, 47–51% of rows have IAT ≈ 1.694 × 10⁸, and **IAT × 10 decodes to a Unix time**. The
  rest are real sub-second gaps (median 0.0004 s overall).
- Decoded spans (train): benign 2023-09-13 14:21 → 09-14 12:23; ARP 09-06 17:28 → 19:11; Malformed 08-28 14:40 → 14:46.
  **Every test span starts at the second the train span ends.**
- So IAT is a capture-clock artifact, and train/test is a split in time within one session per class. That explains
  the D0 adversarial AUC (0.971 → 0.795 without IAT).
- The floods (window 100) are on the same scale (4.5–10.2 × 10⁷) but don't decode with one factor. Not used.
- Provenance check only: just the IAT column of `test_multiclass_v2.csv` was read. No model or choice used it.

### Other features (`results/stageD_time_dependence.csv` plus value ranges)
- Class (b), 9 features: clock / state / batching / fingerprint.
  - `Header_Length`: benign median 167,544. S2 says "length of the packet header", so the definition is contradicted.
  - `rst_count`: max 9,568, so it accumulates beyond the window. `fin_count`, `ack_count`, `syn_count`: flow state.
  - `Number`, `Weight`: near-fixed per class group.
  - `Duration`: TTL, a lab-host fingerprint.
- Class (c), 12 features with unsourced formula or scope.
  - `Srate = Rate` in 100% of rows; `Drate = 0` in 100%.
  - `Variance` takes values in [0, 1] (not a ratio).
- Class (a), 24 per-packet features. `LLC = IPv` in 100% of rows.
- The within-capture drift test does not single out class (b): IAT median KS is only 0.18. It cannot see session
  effects, so the classes rest on definitions and value ranges.

### Ablation (ADR-009 segment-grouped split, analysis-only fits, `results/stageD_ablation*.csv`)
all 45: 0.9456 / 7.93% · no IAT: 0.7826 / 13.01% · no IAT+Rate+Srate: 0.7207 / 17.89% · no class b: 0.7572 / 12.70% ·
class a only: 0.6182 / 19.11% (macro F1 / benign FPR). The all-45 and no-IAT rows reproduce the D0 numbers exactly, which
confirms the split is the same after moving `segment_groups` into `ids/training.py`.

### ARP vs benign (validation segments, `results/stageD_arp_*.csv`)
- ARP flag non-zero: 5.0% of ARP Spoofing rows vs 5.0% of benign rows.
- Binary RF ROC AUC: 0.984 (45 features), 0.952 (no IAT), 0.852 (class a only).
- No exact duplicates. 6.7% of ARP rows lie within benign's median nearest-neighbour distance.
- Interpretation in ADR-012: the class captures the traffic mix of that capture hour, not the spoofing mechanism.

### PCAPs
- PCAPs exist per class (`WiFi_and_MQTT/attacks/{train,test}`), but only through the CIC request form.
- **Sizes per class or category: UNKNOWN** (not listed anywhere public). Nothing was downloaded.

### Code
- `ids/training.py`: `segment_groups` (and its pure core `segment_groups_from_codes`), moved from
  `scripts/compare_v2_validation.py` (now imports it). Checked to give identical groups.
- `scripts/analyze_stage_d.py` (parts `iat`, `drift`, `ablation`, `arp`).
- `tests/test_training.py`: +1 test.

Commands run:
```
conda run -n ciciomt python scripts/analyze_stage_d.py --parts iat drift
conda run -n ciciomt python scripts/analyze_stage_d.py --parts drift ablation arp   # 5 + 3 RF fits, < 1 min
conda run -n ciciomt python -m pytest -q                                            # 55 passed in 6.42s
```

### Decisions pending (user)
- ADR-011 (drop IAT from any LIVE model): PROPOSED.
- ADR-012 (live feature set: options A–D, ARP monitor, DoS/DDoS merge): PROPOSED.
- Whether to request the CIC PCAPs (option C, or a parity test for A/B).
