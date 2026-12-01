"""Alert sinks: where detections are written.

Two sinks share one small interface (AlertSink):
  CsvSink     one CSV of alerts per run: results/ids_alerts_<run_id>.csv
  SqliteSink  results/ids_alerts.sqlite with three tables:
                runs                one row per run (mode, model hash, data file, rate, status, timings)
                alerts              only the records that raised an alert (what an operator would see)
                replay_predictions  EVERY record with its ground truth, REPLAY mode only (ADR-006).
                                    Needed for evaluation: benign false positives and missed attacks
                                    cannot be computed from the alerts table alone.

Alerts hold record identifiers and predicted classes only, never payloads or patient data (CLAUDE.md rule 8).
Both sinks flush after every batch, so an interrupted run keeps everything written so far.
"""

import csv
import sqlite3
from pathlib import Path

from ids import config

ALERT_FIELDS = [
    "ts_utc", "mode", "source_record", "predicted_class", "is_attack", "max_proba", "ground_truth", "run_id",
]
PREDICTION_FIELDS = [
    "run_id", "ts_utc", "source_record", "phase", "ground_truth", "predicted_class", "max_proba", "attack_proba",
    "alert",
]

_SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    run_id        TEXT PRIMARY KEY,
    started_utc   TEXT NOT NULL,
    ended_utc     TEXT,
    mode          TEXT NOT NULL,
    model_hash    TEXT NOT NULL,
    data_file     TEXT,
    rate          REAL,
    notes         TEXT,
    alert_policy  TEXT,
    min_attack_proba REAL,
    status        TEXT,          -- running / completed / interrupted
    n_records     INTEGER,
    n_alerts      INTEGER,
    elapsed_s     REAL,          -- wall clock, includes rate-limit sleeps
    processing_s  REAL           -- time spent inside Detector.predict only
);
CREATE TABLE IF NOT EXISTS alerts (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    ts_utc          TEXT NOT NULL,
    mode            TEXT NOT NULL,
    source_record   INTEGER NOT NULL,
    predicted_class TEXT NOT NULL,
    is_attack       INTEGER NOT NULL,
    max_proba       REAL NOT NULL,   -- uncalibrated model score, not a confidence
    ground_truth    TEXT,            -- NULL unless mode = 'REPLAY'
    run_id          TEXT NOT NULL REFERENCES runs(run_id)
);
CREATE TABLE IF NOT EXISTS replay_predictions (
    run_id          TEXT NOT NULL REFERENCES runs(run_id),
    ts_utc          TEXT NOT NULL,
    source_record   INTEGER NOT NULL,
    phase           TEXT,
    ground_truth    TEXT NOT NULL,
    predicted_class TEXT NOT NULL,
    max_proba       REAL NOT NULL,
    attack_proba    REAL NOT NULL,   -- 1 - P(benign), uncalibrated
    alert           INTEGER NOT NULL -- alert decision under the run's policy
);
CREATE INDEX IF NOT EXISTS idx_alerts_run ON alerts(run_id);
CREATE INDEX IF NOT EXISTS idx_pred_run ON replay_predictions(run_id);
"""


def _check_mode(mode):
    if mode not in (config.MODE_REPLAY, config.MODE_LIVE):
        raise ValueError(f"mode must be {config.MODE_REPLAY!r} or {config.MODE_LIVE!r}, got {mode!r}")


class AlertSink:
    """Interface. start_run -> write(...) per batch -> end_run -> close."""

    def start_run(self, run):
        """run: dict with run_id, started_utc, mode, model_hash, data_file, rate, notes, alert_policy, ..."""

    def write(self, alerts, predictions=None):
        """alerts: list of dicts with ALERT_FIELDS. predictions: list of dicts with PREDICTION_FIELDS (REPLAY only)."""
        raise NotImplementedError

    def end_run(self, run_id, summary):
        """summary: dict with ended_utc, status, n_records, n_alerts, elapsed_s, processing_s."""

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False


class CsvSink(AlertSink):
    """Alerts only, one file per run. Opened in start_run, flushed after every batch."""

    def __init__(self, directory=config.ALERTS_CSV_DIR):
        self.directory = Path(directory)
        self.path = None
        self._file = None
        self._writer = None

    def start_run(self, run):
        _check_mode(run["mode"])
        self.directory.mkdir(parents=True, exist_ok=True)
        self.path = self.directory / f"ids_alerts_{run['run_id']}.csv"
        self._file = open(self.path, "w", newline="", encoding="utf-8")
        self._writer = csv.DictWriter(self._file, fieldnames=ALERT_FIELDS)
        self._writer.writeheader()
        self._file.flush()

    def write(self, alerts, predictions=None):
        for a in alerts:
            self._writer.writerow({k: a.get(k) for k in ALERT_FIELDS})
        self._file.flush()

    def close(self):
        if self._file is not None and not self._file.closed:
            self._file.close()


class SqliteSink(AlertSink):
    def __init__(self, path=config.ALERTS_DB):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path)
        self.conn.executescript(_SCHEMA)
        self.conn.commit()
        self.mode = None

    def start_run(self, run):
        _check_mode(run["mode"])
        self.mode = run["mode"]
        self.conn.execute(
            "INSERT INTO runs (run_id, started_utc, mode, model_hash, data_file, rate, notes, alert_policy,"
            " min_attack_proba, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'running')",
            (run["run_id"], run["started_utc"], run["mode"], run["model_hash"], run.get("data_file"),
             run.get("rate"), run.get("notes"), run.get("alert_policy"), run.get("min_attack_proba")),
        )
        self.conn.commit()

    def write(self, alerts, predictions=None):
        rows = []
        for a in alerts:
            # Ground truth is stored only in REPLAY mode (roadmap Stage C).
            truth = a.get("ground_truth") if a["mode"] == config.MODE_REPLAY else None
            rows.append((a["ts_utc"], a["mode"], int(a["source_record"]), a["predicted_class"],
                         int(bool(a["is_attack"])), float(a["max_proba"]), truth, a["run_id"]))
        self.conn.executemany(
            "INSERT INTO alerts (ts_utc, mode, source_record, predicted_class, is_attack, max_proba,"
            " ground_truth, run_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            rows,
        )
        if predictions:
            if self.mode != config.MODE_REPLAY:
                raise ValueError("replay_predictions (with ground truth) may only be written in REPLAY mode")
            self.conn.executemany(
                f"INSERT INTO replay_predictions ({', '.join(PREDICTION_FIELDS)})"
                f" VALUES ({', '.join('?' * len(PREDICTION_FIELDS))})",
                [(p["run_id"], p["ts_utc"], int(p["source_record"]), p.get("phase"), p["ground_truth"],
                  p["predicted_class"], float(p["max_proba"]), float(p["attack_proba"]), int(bool(p["alert"])))
                 for p in predictions],
            )
        self.conn.commit()

    def end_run(self, run_id, summary):
        self.conn.execute(
            "UPDATE runs SET ended_utc = ?, status = ?, n_records = ?, n_alerts = ?, elapsed_s = ?, processing_s = ?"
            " WHERE run_id = ?",
            (summary["ended_utc"], summary["status"], summary["n_records"], summary["n_alerts"],
             summary["elapsed_s"], summary["processing_s"], run_id),
        )
        self.conn.commit()

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None
