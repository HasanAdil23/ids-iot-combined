"""Replay engine: stream rows of a processed CSV through the Detector at a controlled rate. Mode is always REPLAY.

This is NOT live detection. The records are pre-computed CICIoMT2024 feature rows, not packets seen on the network.

Three ways to choose the rows (build_plan):
  - file order (default), optionally filtered with `classes` and cut with `limit`
  - shuffled with a seed
  - a scenario file (JSON): named phases, each sampling n rows from given classes, seeded, never reusing a row.

replay() sends each phase in batches, sleeps so that the average speed is `rate` records/second (0 = as fast as
possible), writes alerts (and, in REPLAY mode, all predictions with ground truth) to every sink, and on Ctrl+C
stops, marks the run 'interrupted', and still flushes and closes the sinks.
"""

import json
import secrets
import time
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from ids import config


@dataclass
class Phase:
    name: str
    frame: pd.DataFrame  # index = source_record (row number in the CSV)


@dataclass
class BatchResult:
    batch_no: int
    phase: str
    n: int
    n_alerts: int
    top_alert_class: str
    clock_local: str


@dataclass
class RunSummary:
    run_id: str
    status: str = "running"
    n_records: int = 0
    n_alerts: int = 0
    elapsed_s: float = 0.0
    processing_s: float = 0.0
    per_phase: dict = field(default_factory=dict)


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def new_run_id():
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + secrets.token_hex(2)


def load_source(path):
    """Read a processed CSV. The index is the 0-based data row number, stored as source_record."""
    df = pd.read_csv(path)
    df.index.name = "source_record"
    return df


def load_scenario(path):
    with open(path, encoding="utf-8") as f:
        scenario = json.load(f)
    if not scenario.get("phases"):
        raise ValueError(f"Scenario {path} has no phases")
    for p in scenario["phases"]:
        if not {"name", "classes", "n"} <= set(p):
            raise ValueError(f"Scenario phase needs name, classes, n: {p}")
    return scenario


def _check_labels(df, classes):
    unknown = sorted(set(classes) - set(df["label"].unique()))
    if unknown:
        raise ValueError(f"Unknown class label(s) {unknown}. Labels in data: {sorted(df['label'].unique())}")


def build_plan(df, scenario=None, classes=None, shuffle=False, seed=config.RANDOM_STATE, limit=None):
    """Return a list of Phase objects to replay."""
    if scenario is not None:
        seed = scenario.get("seed", seed)
        used = set()
        phases = []
        for i, p in enumerate(scenario["phases"]):
            _check_labels(df, p["classes"])
            pool = df[df["label"].isin(p["classes"]) & ~df.index.isin(used)]
            if len(pool) < p["n"]:
                raise ValueError(f"Phase {p['name']!r} wants {p['n']} rows but only {len(pool)} unused rows exist")
            # A different seed per phase, derived from the scenario seed, so phases are reproducible.
            frame = pool.sample(n=p["n"], random_state=seed + i)
            used.update(frame.index)
            phases.append(Phase(p["name"], frame))
        return phases

    frame = df
    if classes:
        _check_labels(df, classes)
        frame = frame[frame["label"].isin(classes)]
    if shuffle:
        frame = frame.sample(frac=1.0, random_state=seed)
    if limit is not None:
        frame = frame.iloc[:limit]
    return [Phase("all", frame)]


def replay(phases, detector, sinks, run, rate=0.0, batch_size=256, on_batch=None, sleep=time.sleep,
           clock=time.perf_counter):
    """Replay the phases through the detector. Returns a RunSummary.

    run: dict for AlertSink.start_run (run_id, mode, model_hash, ...). mode must be REPLAY.
    on_batch: optional callback(BatchResult), used by the CLI to print console lines.
    """
    if run["mode"] != config.MODE_REPLAY:
        raise ValueError("replay() only runs in REPLAY mode")
    if batch_size < 1:
        raise ValueError("batch_size must be >= 1")
    if rate < 0:
        raise ValueError("rate must be >= 0 (0 = as fast as possible)")
    if any("label" not in p.frame.columns for p in phases):
        raise ValueError("Replay data needs a 'label' column (ground truth is stored for evaluation)")

    run = {**run, "started_utc": run.get("started_utc") or utc_now(),
           "alert_policy": detector.policy, "min_attack_proba": detector.min_attack_proba}
    summary = RunSummary(run_id=run["run_id"])
    for s in sinks:
        s.start_run(run)

    start = clock()
    batch_no = 0
    try:
        for phase in phases:
            stats = summary.per_phase.setdefault(phase.name, {"n": 0, "alerts": 0})
            for lo in range(0, len(phase.frame), batch_size):
                batch = phase.frame.iloc[lo:lo + batch_size]
                t0 = clock()
                out = detector.predict(batch)
                summary.processing_s += clock() - t0
                ts = utc_now()

                alerts, predictions = _records(batch, out, phase.name, run, ts)
                for s in sinks:
                    s.write(alerts, predictions)

                batch_no += 1
                n_alerts = len(alerts)
                summary.n_records += len(batch)
                summary.n_alerts += n_alerts
                stats["n"] += len(batch)
                stats["alerts"] += n_alerts

                if on_batch is not None:
                    top = Counter(a["predicted_class"] for a in alerts).most_common(1)
                    on_batch(BatchResult(batch_no, phase.name, len(batch), n_alerts,
                                         top[0][0] if top else "-", datetime.now().strftime("%H:%M:%S")))

                if rate > 0:
                    # Sleep until the average speed since start equals `rate`.
                    wait = start + summary.n_records / rate - clock()
                    if wait > 0:
                        sleep(wait)
        summary.status = "completed"
    except KeyboardInterrupt:
        summary.status = "interrupted"
    finally:
        summary.elapsed_s = clock() - start
        if summary.status == "running":  # an exception other than Ctrl+C
            summary.status = "failed"
        end = {"ended_utc": utc_now(), "status": summary.status, "n_records": summary.n_records,
               "n_alerts": summary.n_alerts, "elapsed_s": summary.elapsed_s, "processing_s": summary.processing_s}
        for s in sinks:
            s.end_run(run["run_id"], end)
            s.close()
    return summary


def _records(batch, out, phase_name, run, ts):
    """Turn one batch of detector output into alert dicts and prediction dicts."""
    truth = batch["label"]
    alerts, predictions = [], []
    for rec, row in out.iterrows():
        common = {"ts_utc": ts, "source_record": int(rec), "predicted_class": row["predicted_class"],
                  "max_proba": float(row["max_proba"]), "ground_truth": truth.loc[rec], "run_id": run["run_id"]}
        if row["alert"]:
            alerts.append({**common, "mode": run["mode"], "is_attack": bool(row["is_attack"])})
        predictions.append({**common, "phase": phase_name, "attack_proba": float(row["attack_proba"]),
                            "alert": bool(row["alert"])})
    return alerts, predictions


def scenario_path(name_or_path):
    p = Path(name_or_path)
    if p.exists():
        return p
    p = config.SCENARIO_DIR / (name_or_path if name_or_path.endswith(".json") else f"{name_or_path}.json")
    if not p.exists():
        raise FileNotFoundError(f"Scenario not found: {name_or_path}")
    return p
