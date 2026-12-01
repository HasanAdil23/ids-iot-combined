# CLAUDE.md — CICIoMT2024 Gateway IDS/IPS (MedMusketeer FYP)

This file is loaded at the start of every Claude Code session in this repo. Read it fully before doing anything.
Detailed stage specs live in `docs/IDS_ROADMAP.md`. The original handoff PDF is in `docs/handoff/`.
Progress is tracked in `docs/PROGRESS.md` (create it in Stage 0 if missing).

---

## 1. What this project is

A gateway-level Intrusion Detection System (later IPS) for **MedMusketeer** (FYP26-125), a secure, edge-intelligent
wearable cardiac monitor. Data path of the wider system:

ESP32 ECG wearable → Raspberry Pi gateway → MQTT broker (mTLS, own CA) on a second Pi that stands in for the cloud
(reached through a Cloudflare Tunnel) → FastAPI backend / Next.js dashboard.

The IDS protects that path. So far, all work has been **offline ML experiments on CICIoMT2024**. No live IDS exists yet.
The goal now is a **demonstrable IDS prototype** around the existing Random Forest. Small metric gains come later.

Other security items in FYP scope (patient-scoped IAM, replay protection, lightweight encryption) are **not** part of this
repo's work and must never be described as done here.

## 2. Environment

- Repo root (Windows): `D:\CicIomt\ids-iot-combined`
- Conda env: `ciciomt` (Python 3.10)
- Claude Code's shell tool may be Git Bash or PowerShell, and `conda activate` does **not** persist between commands.
  Run Python as `conda run -n ciciomt python <script>` (or use the env's `python.exe` by full path once you have found it
  with `conda run -n ciciomt where python`). Check that this works in Stage 0 and write the command you settle on into
  section 9 below.
- Use forward slashes or `os.path` / `pathlib` in code. Never hard-code `D:\` in source files. Paths go in `ids/config.py`.
- The raw CSVs are about 1.7 GB and 378 MB. **Never load `data/raw/` in full** unless a stage explicitly needs it, and then use
  `usecols` / `chunksize`. Work from `data/processed/ciciomt2024/` by default.

## 3. Data facts (from the handoff, verify against the actual files)

- Source: CICIoMT2024 (Kaggle mirror `amineipad/cic-iomt-dataset-2024`). Official page: https://www.unb.ca/cic/datasets/iomt-dataset-2024.html
- 46 columns = 45 numeric features + label. Processed files add `binary_label`.
- 18 classes (benign + 17 attacks). The handoff's class list is cut off, so **read the real label strings from the
  data** (`df["label"].unique()`) and never retype them from memory. Known labels include `benign`, `ARP Spoofing`,
  `DDoS ICMP`, `DDoS Publish Flood`, `DDoS SYN`, `DDoS TCP`, `DDoS UDP`, `DoS Connect Flood`, `DoS ICMP`, `DoS SYN`,
  `OS Scan`, `Port Scan`, `Recon VulScan`, `Malformed Data`, among others.
- Processed samples in `data/processed/ciciomt2024/`:
  - `train_multiclass.csv` 82,913 rows / `test_multiclass.csv` 17,186 rows (classes capped ~5,000 train / ~1,000 test)
  - `train_binary_balanced.csv` 10,000 / `test_binary_balanced.csv` 2,000
  - `train_binary.csv`, `test_binary.csv` also exist
- 5 exact duplicate feature rows between train and test (~0.03%). Session, device and time leakage have **not** been ruled out.

## 4. Results so far (sampled data, offline, not live)

| Model | Task | Acc | Macro F1 |
|---|---|---|---|
| RF 100 trees | binary (balanced 2k test) | 98.00% | 97.99% |
| XGBoost | binary (balanced 2k test) | 98.50% | 98.50% |
| RF 100 trees | 18-class | 84.14% | 82.56% |
| **RF 200 trees, random_state=42** | **18-class — current candidate** | **84.46%** | **83.04%** |
| XGBoost | 18-class | 81.37% | 79.78% |

Main confusions: DDoS↔DoS Publish Flood, DoS↔DDoS SYN, OS Scan↔Port Scan, Recon VulScan→OS Scan, **benign→ARP Spoofing (162)**.
Top RF features: IAT (0.217), Rate, Srate, fin_count, Header_Length, rst_count, syn_count, Tot size, Magnitue (sic), AVG.

The 200-tree configuration was chosen by comparing scores **on the test sample**, so treat that test score as exploratory.
Wording rule for any report text: "84.46% accuracy on a sampled 17,186-row multiclass test subset". **Never** say
"on the CICIoMT2024 dataset" or imply live performance.

## 5. Non-negotiable rules

1. **Feature parity comes first.** The model takes exactly 45 CICIoMT features in a fixed order. Raw packets, Zeek or
   CICFlowMeter output, or Scapy fields must **not** be fed to it until they are proven to match the dataset's definitions,
   units, windowing and column order. Never invent a feature formula. If a definition is unknown, write
   `UNKNOWN — needs source` in `docs/FEATURES.md` and stop to ask.
2. **Feature order is a contract.** Save it with the model, check it at load time, and fail loudly on any mismatch:
   missing, extra or reordered columns, or non-numeric/NaN/inf values. Never reorder silently.
3. **No test-set tuning.** Fit on train. Make choices (thresholds, features, hyperparameters) on a validation split
   carved from train. Touch `test_multiclass.csv` only for final reporting and replay demos.
4. **Replay is not live.** Label every output, log line, dashboard banner and doc as `REPLAY` or `LIVE`. Never claim
   live detection from CSV replay.
5. **IPS stays off.** Detection-only until Stage G. When IPS work starts, the default mode is `dry_run` (log only).
   Blocking is reversible (TTL), uses an allowlist (gateway, broker, wearable(s) are never blocked), has a kill switch,
   and runs **only in an isolated lab network**. A false block can delay cardiac telemetry, so it is a safety issue.
6. **False positives on benign traffic are a first-class metric.** Report the benign false-positive rate everywhere.
7. **Probabilities are not calibrated** until shown otherwise. Do not show "confidence" as a trustworthy number without a
   calibration check on validation data.
8. **No patient data in logs.** Alerts hold flow/device identifiers and predicted classes only, never ECG payloads or
   patient identifiers.
9. **Don't break the existing experiment scripts** in the repo root. New code goes in `ids/`, `scripts/` and `tests/`.
   Do not move or rename existing files without asking.
10. **Don't touch `data/`** except to read it. Never commit data, models (`*.joblib`), or large result files.
11. **Git:** run `git status` before changing anything. Small, focused commits with clear messages.
    **Never run git push. The user pushes manually.** Never force-push or rewrite history. When a stage's commits are
    ready, run `git ls-files` and report whether any data, `*.joblib` or large files are tracked, so the user can push
    safely.
12. **Ask before** installing new packages, starting long jobs (>10 min), touching raw data, or making any network or
    firewall change.

## 6. Target code layout (build up over the stages)

```
ids/                      # importable package
  config.py               # paths, constants, mode flags (REPLAY/LIVE, IPS dry_run)
  schema.py               # load + validate the 45-feature contract
  model_io.py             # save/load model bundle + metadata, version checks
  detector.py             # Detector class: predict / predict_proba on batches, benign-vs-attack mapping
  alerts.py               # alert sinks: CSV + SQLite
  replay.py               # replay engine (rate-controlled)
  features/               # Stage D/E only: live feature extraction, built after parity is documented
scripts/
  export_ids_model.py
  run_replay.py
  eval_replay.py
tests/                    # pytest
models/                   # gitignored binaries; metadata JSON may be committed
docs/
  IDS_ROADMAP.md  PROGRESS.md  FEATURES.md  DECISIONS.md  REPORT_NOTES.md  handoff/
results/
```

## 7. How to work

- One roadmap stage at a time. At the start of a stage, read its section in `docs/IDS_ROADMAP.md`, propose a short plan,
  and wait for my OK before writing code.
- Each stage ends with: tests passing (`conda run -n ciciomt python -m pytest -q`), the stage's definition of done met,
  `docs/PROGRESS.md` updated (what was done, commands run, real output numbers, open issues), §8 of this file updated,
  `docs/REPORT_NOTES.md` updated (new key findings, figures/tables, limitations, likely viva questions; every number
  sourced from a file in `results/`, no invented numbers), a commit (never pushed), and a `git ls-files` safety check
  reported to the user.
- Report **real numbers from real runs**. If you didn't run it, say so. Never paste placeholder metrics.
- Record design choices and their reasons in `docs/DECISIONS.md` (short ADR style: context → decision → consequences).
- Prefer simple, readable code. I need to explain every part of it in my FYP viva.
- If the handoff and the repo disagree, trust the repo, note the gap in `PROGRESS.md`, and tell me.

## 8. Current status

| Area | Status |
|---|---|
| Dataset, preprocessing, binary + multiclass baselines, RF tuning, feature importance | Done (offline) |
| Stage 0 repo audit | Done (`docs/PROGRESS.md`). IAT looks like a capture-clock artifact; samples are first-N-per-class in file order |
| `experiment_feature_selection.py` | Not present in repo |
| Stage A: model packaging (`ids/schema.py`, `ids/model_io.py`, `scripts/export_ids_model.py`) | Done. `rf200_full` = replay model (23.5 MB). Grouped-val macro F1 0.9723 (optimistic: same capture stretches); no-IAT 0.8785 |
| Stage B: detection engine (`ids/detector.py`), threshold sweep, latency | Done. Replay uses default policy (pred ≠ benign); optional threshold t = 0.70 is PROVISIONAL (ADR-004); n_jobs = 1 (ADR-005); ~14 ms per single record, ~17k rec/s at batch 1024 on the dev PC; model RSS +236 MB |
| Stage C: replay IDS + alert logging (`ids/alerts.py`, `ids/replay.py`, `scripts/run_replay.py`, `scripts/eval_replay.py`) | Done. Full test-sample REPLAY: 84.46% acc / 83.04% macro F1 (matches earlier). **Benign FPR 21.5% default, 15.6% at t = 0.70** (validation said 4–5%), mostly benign→ARP Spoofing. Demos: `scenarios/demo_burst.json`, `demo_mqtt.json` |
| Stage C review | Done (user, 2026-12-01). Key finding: validation FPR optimistic (same-session leakage). Old `*.pkl`/`*.keras` untracked. `docs/REPORT_NOTES.md` started |
| Stage D0: random re-sample (`ids/sampling.py`, `scripts/build_v2_samples.py`, `check_sessions.py`, `compare_v2_validation.py`) | Done. `train/test_multiclass_v2.csv` + `_meta.csv` sidecars (ADR-008). Raw train vs test = different sessions (adversarial AUC 0.971). Block-grouped split not computable (benign is 1 block); segment-grouped substitute: benign FPR 7.93% vs v2 test 11.10% (report only). **ADR-009 ACCEPTED: segment-grouped split on v2 train is the validation method for all threshold/feature choices** (holds out segments, not sessions; optimistic vs test) |
| D0 follow-up: v2 replay model (`scripts/export_v2_model.py`) | Done (ADR-010). `rf200_v2_full` (30.4 MB) is the replay default with `test_multiclass_v2.csv`; `--dataset v1` keeps `rf200_full`. Demos re-run OK. Full test eval NOT re-run on v2. Threshold re-sweep deferred until after Stage D; t = 0.70 stays PROVISIONAL (not re-checked for v2) |
| Stage D: feature parity research, IAT decision, ARP hypothesis | **In progress: findings presented, decisions pending.** `docs/FEATURES.md` (sources: CICIoMT2024 preprint + CICIoT2023 paper; CIC extractor code not found). Rows = means over 10/100-packet windows; train/test split by PCAP file = split in time. **IAT × 10 = Unix capture time** (ADR-011 PROPOSED: no IAT in any LIVE model). Live classes: (a) 24 reproducible, (b) 9 clock/state/fingerprint, (c) 12 unsourced. Validation (ADR-009): class a only 0.618 / FPR 19.1%. ARP rows hold no more ARP packets than benign (5.0% vs 5.0%). Options A–D in ADR-012 (PROPOSED). PCAP sizes UNKNOWN (request form). `scripts/analyze_stage_d.py` |
| Stage E–H: live collection, live IDS, dashboard, IPS, evaluation | Not started |

Updating this table is part of every stage's definition of done.

## 9. Commands (fill in during Stage 0)

```
# run python:   conda run -n ciciomt python ...      (verified Stage 0; env python = C:\Users\E16\miniconda3\envs\ciciomt\python.exe)
#               never bare `python`: PATH also has an Espressif python and the WindowsApps stub
# run tests:    conda run -n ciciomt python -m pytest -q   (pytest 9.1.1)
# replay demo:  conda run -n ciciomt python scripts/run_replay.py --scenario demo_mqtt --rate 20 --batch 10
#               (default --dataset v2 = rf200_v2_full + test_multiclass_v2.csv; add --dataset v1 for the old pair)
# eval a run:   conda run -n ciciomt python scripts/eval_replay.py --run-id <run_id>   (or --latest)
# shell in use: Git Bash (PowerShell also available)
# versions:     Python 3.10.21, scikit-learn 1.7.2, pandas 2.3.3, numpy 2.2.6, joblib 1.6.0, xgboost 3.2.0, scipy 1.15.3
```
