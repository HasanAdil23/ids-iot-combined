# REPLAY evaluation: run `20261201T092340Z-7e9f`

> **Mode: REPLAY.** Pre-computed CICIoMT2024 feature rows were streamed through the detector. This is not live traffic and says nothing about live performance.

> **Test-set evaluation for reporting only.** Every number below comes from the sampled 17,186-row multiclass test subset (`test_multiclass.csv`). No threshold, feature or hyperparameter choice may be based on it. Choices are made on validation data carved from train (CLAUDE.md rule 3).

> Probabilities are uncalibrated model scores (CLAUDE.md rule 7). The t = 0.70 threshold was chosen on validation data in Stage B (ADR-004, PROVISIONAL). It is reported here, not re-tuned.

## Run

| field | value |
|---|---|
| run_id | 20261201T092340Z-7e9f |
| status | completed |
| started_utc | 2026-12-01T09:23:40.871+00:00 |
| ended_utc | 2026-12-01T09:23:43.780+00:00 |
| data_file | test_multiclass.csv |
| notes | full test sample, reference eval |
| alert_policy | predicted_attack |
| model_sha256 | `cd87f2458b8b8df6…` |
| requested rate | max (0) |

## 18-class results

Accuracy **84.46%**, macro precision 87.15%, macro recall 84.24%, macro F1 **83.04%** on 17,186 records.

## Alerting (binary view, both policies from the same predictions)

An attack record counts as detected if it raised an alert, whatever attack class was predicted.

| policy | benign FPR | false alerts / benign | detection rate | missed attacks | missed-attack rate | alerts | alert precision |
|---|---|---|---|---|---|---|---|
| default (predicted class != benign) | **21.50%** | 215 / 1000 | 99.61% | 63 / 16186 | 0.39% | 16,338 | 98.68% |
| threshold attack_proba >= 0.70 (PROVISIONAL, ADR-004) | **15.60%** | 156 / 1000 | 99.52% | 78 / 16186 | 0.48% | 16,264 | 99.04% |

## Per-class report

| class | precision | recall | F1 | support |
|---|---|---|---|---|
| ARP Spoofing | 0.7182 | 0.9380 | 0.8135 | 1000 |
| DDoS ICMP | 1.0000 | 1.0000 | 1.0000 | 1000 |
| DDoS Publish Flood | 0.8452 | 0.2620 | 0.4000 | 1000 |
| DDoS SYN | 0.6301 | 0.9930 | 0.7710 | 1000 |
| DDoS TCP | 1.0000 | 1.0000 | 1.0000 | 1000 |
| DDoS UDP | 1.0000 | 0.9820 | 0.9909 | 1000 |
| DoS Connect Flood | 1.0000 | 0.9530 | 0.9759 | 1000 |
| DoS ICMP | 1.0000 | 1.0000 | 1.0000 | 1000 |
| DoS Publish Flood | 0.5754 | 1.0000 | 0.7305 | 1000 |
| DoS SYN | 0.9835 | 0.4170 | 0.5857 | 1000 |
| DoS TCP | 1.0000 | 1.0000 | 1.0000 | 1000 |
| DoS UDP | 0.9823 | 1.0000 | 0.9911 | 1000 |
| Malformed Data | 0.8900 | 0.9790 | 0.9324 | 1000 |
| OS Scan | 0.6776 | 0.6430 | 0.6598 | 1000 |
| Ping Sweep | 0.8268 | 0.7957 | 0.8110 | 186 |
| Port Scan | 0.7458 | 0.9710 | 0.8436 | 1000 |
| Recon VulScan | 0.8862 | 0.4440 | 0.5916 | 1000 |
| benign | 0.9257 | 0.7850 | 0.8496 | 1000 |

Confusion matrix: `confusion_matrix.csv` and `confusion_matrix.png` (rows = true class).

## Throughput (dev PC, not the Pi)

- 17,186 records in 2.90 s wall clock (5,932 records/s, includes rate-limit sleeps and logging)
- 1.07 s inside `Detector.predict` (16,071 records/s)
