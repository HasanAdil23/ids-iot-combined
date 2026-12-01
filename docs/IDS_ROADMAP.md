# IDS Implementation Roadmap

Staged spec for Claude Code. Do one stage at a time, in order. Every stage has **Goal → Build → Tests → Definition of done
(DoD) → Stop and ask**. The rules in `CLAUDE.md` apply throughout.

Stages 0–C give a working **REPLAY** IDS, which is the first demo milestone. Stage D is research and gates everything
LIVE. Stages E–H follow once D is settled.

---

## Stage 0 — Repo audit (no code changes)

**Goal:** check the handoff against reality before building anything.

**Do:**
1. `git status`, `git log --oneline -10`, and list the tree, skipping `data/` contents beyond file names and sizes.
2. Read every `.py` in the root. For each one, note what it does, its inputs and outputs, and whether it matches the
   handoff description.
3. Confirm the Python invocation that works (`conda run -n ciciomt python -c "import sklearn, pandas, joblib, xgboost; print(...)"`)
   and record package versions.
4. Load `train_multiclass.csv` / `test_multiclass.csv` headers and labels only (`nrows`, or `usecols=["label"]`), then report:
   - the exact 45 feature column names in file order (and whether train and test order are identical),
   - the exact label strings and per-class counts for train and test,
   - whether `binary_label` is present.
5. Check whether `experiment_feature_selection.py` has been run (does `results/feature_selection_results.csv` exist?).
   Do **not** run it now.
6. Quick IAT sanity check (read-only): print the min / 25% / 50% / 75% / max of `IAT` overall and per class.
   *Why:* on the official page of the sibling dataset CICIoT2023, `IAT` has a mean of about 83 million with a very
   tight interquartile range, which looks more like a capture-clock value than a per-packet gap. If CICIoMT2024 looks the
   same, IAT, the model's top feature, may encode **when** traffic was captured rather than **how** it behaves. That
   would hurt live detection badly. Just report the numbers. Investigation happens in Stage D.

**Output:** create `docs/PROGRESS.md` with a "Stage 0 audit" section, `docs/DECISIONS.md` (empty template), and fill
`CLAUDE.md` §9. Commit the docs only.

**Stop and ask:** report any mismatch with the handoff before starting Stage A.

---

## Stage A — Model packaging

**Goal:** a single, versioned, self-describing model bundle that loads in a clean process.

**Build:**
- `ids/config.py`: repo-relative paths (`pathlib`), `MODEL_DIR`, data paths, `RANDOM_STATE = 42`.
- `ids/schema.py`:
  - `FEATURE_COLUMNS` loaded from the bundle, never hard-coded in more than one place.
  - `validate_features(df) -> pd.DataFrame`: checks that all 45 columns are present, puts them in contract order,
    checks numeric dtype and no NaN/inf, and raises `SchemaError` with a clear message otherwise. Extra columns
    (`label`, `binary_label`, ids) are dropped only if they are in an explicit allow-to-drop list.
- `ids/model_io.py`: `save_bundle(...)` and `load_bundle(...)`.
- `scripts/export_ids_model.py`:
  1. Load `train_multiclass.csv`. Feature columns = all except `label`, `binary_label`.
  2. Make a **stratified validation split** from train (80/20, `random_state=42`). Save the row indices or a hash so it
     is reproducible.
  3. Fit `RandomForestClassifier(n_estimators=200, random_state=42, n_jobs=-1)` on the 80% split. Report validation
     accuracy, macro F1 and the per-class report. *This is the honest selection-time score.*
  4. Refit on 100% of train for the deployable model (record in metadata that both exist and which one is saved).
     Ask me which one to ship if unclear. Default: save **both** (`rf200_trainval.joblib`, `rf200_full.joblib`).
  5. Save with `joblib.dump(..., compress=3)`.
- `models/rf200_*.meta.json` (committable): feature list in order, SHA-256 of the joined feature list, class list
  (`model.classes_`), training file name + row count + SHA-256 of the file, hyperparameters, sklearn/pandas/numpy/python
  versions, creation time, validation metrics, model file size in MB.

**Tests (`tests/test_model_bundle.py`):**
- the bundle loads in a fresh interpreter (subprocess) and predicts on 20 known test rows, with the same output as in-process;
- a reordered column frame gives the same predictions after `validate_features` (it reorders), and a frame with a missing
  column raises `SchemaError`;
- NaN/inf in input raises `SchemaError`;
- the loaded metadata feature hash equals the hash of the current processed file's columns;
- a sklearn version mismatch at load time logs a clear warning.

**DoD:** model loads from a clean Python process, makes the expected predictions, metadata is complete, and the model
size is recorded. (If size is large, note it, because the gateway is a Raspberry Pi. Don't optimise yet.)

---

## Stage B — Detection engine

**Goal:** a reusable `Detector` that classifies batches and turns predictions into alert decisions.

**Build (`ids/detector.py`):**
- `Detector.from_bundle(path)`
- `predict(df) -> DataFrame` with columns `predicted_class`, `is_attack` (predicted != `benign`),
  `max_proba`, `benign_proba`. It always runs `validate_features` first. Batch prediction only: no `iterrows` in the
  hot path.
- Alert decision policy, configurable in `config.py`:
  - default: `is_attack` → alert;
  - optional `min_attack_proba` threshold, **chosen on the validation split only**. Build
    `scripts/choose_threshold.py` that sweeps thresholds on validation and reports benign FPR vs attack recall, then
    records the chosen value in `DECISIONS.md`.
- Timing: measure per-batch latency and derive per-record latency for batch sizes 1, 32, 256 and 1024. Save to
  `results/latency_stageB.csv` with the machine description (CPU, RAM, OS).

**Tests:** shape and columns of the output; `benign` mapping; threshold logic on a synthetic probability frame; determinism.

**DoD:** known test rows are classified, decisions logged, latency table produced.

---

## Stage C — Replay demonstration (first demo milestone)

**Goal:** a repeatable, clearly labelled **REPLAY** IDS run that looks and behaves like a live detector.

**Build:**
- `ids/alerts.py`: `AlertSink` interface with `CsvSink` and `SqliteSink` (`results/ids_alerts.sqlite`).
  Table `alerts(id, ts_utc, mode, source_record, predicted_class, is_attack, max_proba, ground_truth NULL, run_id)`.
  Also a `runs(run_id, started_utc, mode, model_hash, data_file, rate, notes)` table.
  `mode` is always `'REPLAY'` here. Ground truth is stored **only** in replay mode, for evaluation.
- `ids/replay.py`: streams rows from `test_multiclass.csv` in order or shuffled (seeded) at a configurable
  `--rate` (records/sec) and `--batch`. It can filter to selected classes, for example "benign then a DDoS burst" demo
  scenarios defined in a small YAML/JSON file. Handles Ctrl+C cleanly and flushes the sinks.
- `scripts/run_replay.py` CLI that prints a live console line per batch (`[REPLAY] 14:02:11 batch 37 | 256 flows | 12 alerts | top: DDoS UDP`).
- `scripts/eval_replay.py`: given a `run_id`, computes accuracy, macro P/R/F1, per-class report, confusion matrix
  (CSV + PNG), **benign false-positive rate**, attack detection rate, missed-attack rate, alert volume, and throughput.
  Writes `results/replay_<run_id>/`.

**Tests:** the sink writes and reads back; the replay respects `--limit` and `--rate` roughly; the eval metrics match
sklearn on a tiny fixture.

**DoD:** one command reproduces a demo run, and alerts land in CSV + SQLite with timestamps. The eval report numbers on
the full test sample agree with the earlier ~84% (small differences are fine if the model was refit; explain them).

**Stop and ask:** show me the eval report before Stage D.

---

## Stage D0 — Random re-sample (runs before the Stage D IAT investigation)

**Why:** Stage 0 found that `create_binary_sample.py` keeps the *first* N rows of each class in raw-file order.
Each class sample is therefore one contiguous stretch of a capture, which can exaggerate capture-time artifacts such
as IAT.

**Do:**
- Build new, seeded, randomly sampled train/test files from `data/raw/kaggle_ciciomt2024/{train,test}.csv`, reading
  the raw files **read-only and in chunks** (`chunksize`). Use the same caps (≤5,000 per class for train, ≤1,000 for
  test) and `random_state=42`.
- Save them under **new names** (`train_multiclass_v2.csv`, `test_multiclass_v2.csv`). **Never overwrite** the current
  samples.
- Record the per-class counts, file SHA-256s and the sampling method in `PROGRESS.md`.

**Stop and ask:** this touches raw data and may run for a long time. Get approval before running it.

---

## Stage D — Feature-parity research (gates all LIVE work)

**Goal:** know exactly how each of the 45 features is computed, so live traffic can be turned into the same vectors.

**Do:**
1. Find primary sources: the CICIoMT2024 paper (Dadkhah et al., 2024) and dataset page, plus any feature-extraction
   source code the CIC published for CICIoMT2024 or for CICIoT2023, whose feature names (including the `Magnitue` typo)
   appear to be shared. Use web search, then fetch the pages and read them. Cite every source in `docs/FEATURES.md`.
2. Write `docs/FEATURES.md`: a table of all 45 features with the columns: name | definition | unit | computed per
   packet / per window / per flow | window size | direction | source (link + section) | confidence (confirmed / inferred
   / UNKNOWN). Never fill a definition without a source. Mark gaps as UNKNOWN.
3. Work out the aggregation unit. Is each CSV row one packet, one flow, or an average over a fixed packet window? This
   decides the whole live design.
4. **IAT investigation:** using the Stage 0 numbers and the source code or paper, decide whether IAT is a true
   inter-arrival gap or a capture-time artifact. Run an ablation: retrain RF200 **without IAT**, and separately without
   the top-3 timing features, then compare validation macro F1 and per-class results. Record the result in
   `DECISIONS.md`. If IAT is an artifact, the live model must be trained without it, even at a metric cost. Tell me.
5. Check whether the CIC PCAPs are available for some classes. A parity test needs the **same traffic** through both the
   reference extractor and our extractor.
6. **Hypothesis to investigate (added after Stage C, 2026-12-01; NOT a decision):** on the sampled test subset, 163 of
   1,000 benign rows were predicted ARP Spoofing (21.5% benign FPR overall). ARP spoofing captures may contain mostly
   normal-looking traffic (the victim's ordinary flows, re-routed through the attacker), so a per-record flow-feature
   model would confuse them with benign. Check this from the dataset documentation, and on validation / D0 data (e.g.
   how ARP Spoofing rows differ from benign on the `ARP` feature and the other features). A candidate design is
   then a **rule-based ARP monitor** (alert on IP–MAC binding changes for known hosts) for ARP spoofing, with the ML
   model kept for floods, DoS and recon. Any model change (dropping or merging the ARP Spoofing class, retraining)
   must be justified on validation / D0 data, **never on the test numbers**. Record the outcome in `DECISIONS.md`.

**DoD:** FEATURES.md is complete with no unsourced definitions, the IAT decision is recorded, and the live feature set is
decided (45, or a documented reduced set plus a retrained model bundle).

**Stop and ask:** this stage is the one most likely to change the plan. Present the findings and options before Stage E.

---

## Stage E — Live collection and live IDS (test host first, then gateway Pi)

**Goal:** capture real traffic, compute the Stage D features, and run the Detector in **LIVE** mode.

**Design notes:**
- Candidate collectors are Scapy/`pyshark` (Python, simple, slower), Zeek, CICFlowMeter, or a port of the CIC extractor.
  Pick based on which one can reproduce the Stage D definitions. Record the choice in `DECISIONS.md`.
- **Placement:** run the IDS where LAN/device traffic is visible, at the gateway Pi or on a mirror/tap port. Traffic reaching
  the broker Pi arrives through the Cloudflare Tunnel (`cloudflared`), so source addresses there may all look local
  and per-device features may be lost. Confirm this before choosing placement.
- MQTT runs over mTLS, so payloads are encrypted. Only header/timing/size features are usable, which fits CICIoMT
  features, but don't plan on payload inspection.
- Capture is passive (sniff/mirror). It must never sit inline in the telemetry path during this stage.
- **Alert aggregation into incidents (added after Stage B).** Group alerts per source (IP/MAC) into incidents:
  N alerts from the same source within T seconds make one incident. Even a ~3% benign FPR (the Stage B validation
  figure at t = 0.70, which is likely optimistic) means frequent false alerts on live traffic, so per-record alerts
  must not be the unit an operator sees. Choose N and T on recorded benign MedMusketeer traffic. Record them in
  `DECISIONS.md`, and report both alert counts and incident counts.
- **Model RAM on the Pi (added after Stage B).** Loading `rf200_full` adds about 236 MB to the process on the dev PC,
  although the file is 23.5 MB. Measure the RSS on the gateway Pi. If it is too high, reduce it (for example fewer or
  shallower trees, or a smaller model retrained in Stage D) and record the metric cost on validation.

**Build:** `ids/features/extractor.py` (packets → windows/flows → 45-feature frame), `ids/capture.py`
(interface or pcap file input), `scripts/run_live.py --iface/--pcap`. Alerts go to the same sinks with `mode='LIVE'`.

**Tests:** **parity test**. The same pcap goes through the reference extractor (if available) and ours, and the columns
must agree within a tolerance per feature. Report the per-feature max abs/rel error. Unit tests use tiny crafted pcaps.

**DoD:** live traffic is processed on the test host and then on the Pi, with measured throughput (flows or windows per
second), end-to-end detection latency, CPU% and peak RAM. Benign MedMusketeer telemetry runs for N minutes and the
false-alert count is recorded.

---

## Stage F — Dashboard

**Goal:** show what the IDS is actually doing.

- Reads only from the SQLite sink. No hard-coded demo values.
- Shows: mode banner (REPLAY/LIVE), flows processed, alerts over time, class breakdown, latest alerts table, model
  hash/version, and IDS health (last heartbeat, queue lag, CPU/RAM).
- Default stack: a small FastAPI endpoint plus one simple HTML page, or Streamlit. **Ask me first**, because the
  MedMusketeer dashboard is Next.js and it may be better to expose an API it can consume.

**DoD:** the dashboard reflects a real replay or live run, and refreshing shows new alerts.

---

## Stage G — IPS in an isolated lab

**Goal:** narrowly scoped, reversible prevention.

- Modes: `off` (default) → `dry_run` (log the intended action) → `enforce`.
- Policy: block only (src IP/MAC, class ∈ an approved set, N alerts within T seconds). The allowlist covers the gateway,
  broker, wearables and admin host, and is never blocked. Every block has a TTL with auto-unblock. A kill switch command
  removes all IDS rules at once.
- Mechanism (on the Linux gateway): `nftables` set with timeouts, in a dedicated table so rollback is one command.
- Behaviour when the detector is down or uncertain: **fail open** (no blocking). Write this down and justify it in
  `DECISIONS.md`.
- **Only** run enforce mode on the isolated lab network. Ask before every first-time enforce run.

**DoD:** controlled benign + attack tests show prevention, with zero allowlisted or benign medical flows blocked.
Rollback time is measured.

---

## Stage H — Evaluation for the FYP report

Produce `results/final_eval/` and `docs/EVALUATION.md` covering:
- Classification: accuracy, macro P/R/F1, per-class P/R/F1 with support, confusion matrix, and the sampling method stated.
- Operational: benign FPR, detection rate, missed-attack rate, alerts/hour.
- Performance: feature extraction time, inference latency, end-to-end latency, throughput, CPU, peak RAM (Pi).
- Medical impact: benign ECG/MQTT delivery success, delay and jitter, with and without attack traffic.
- IPS safety: wrongly blocked legitimate flows, rollback time, fail-open behaviour.
- A reproducible protocol: exact commands, data versions, model hash, hardware.

Every number must come from a script in this repo, and each script run must be logged in `PROGRESS.md`.
