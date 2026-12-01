import csv
import sqlite3

import pytest

from ids.alerts import ALERT_FIELDS, CsvSink, SqliteSink

RUN = {"run_id": "r1", "started_utc": "2026-12-01T00:00:00Z", "mode": "REPLAY", "model_hash": "abc",
       "data_file": "x.csv", "rate": 10.0, "notes": "", "alert_policy": "predicted_attack", "min_attack_proba": 0.7}
ALERT = {"ts_utc": "2026-12-01T00:00:01Z", "mode": "REPLAY", "source_record": 7, "predicted_class": "DDoS UDP",
         "is_attack": True, "max_proba": 0.9, "ground_truth": "DDoS UDP", "run_id": "r1"}
PRED = {"run_id": "r1", "ts_utc": "2026-12-01T00:00:01Z", "source_record": 7, "phase": "p", "ground_truth": "DDoS UDP",
        "predicted_class": "DDoS UDP", "max_proba": 0.9, "attack_proba": 0.95, "alert": True}
END = {"ended_utc": "2026-12-01T00:00:02Z", "status": "completed", "n_records": 1, "n_alerts": 1,
       "elapsed_s": 1.0, "processing_s": 0.1}


def test_csv_sink_round_trip(tmp_path):
    sink = CsvSink(tmp_path)
    sink.start_run(RUN)
    sink.write([ALERT])
    sink.end_run("r1", END)
    sink.close()
    with open(sink.path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert list(rows[0]) == ALERT_FIELDS
    assert rows[0]["predicted_class"] == "DDoS UDP" and rows[0]["source_record"] == "7"
    assert rows[0]["mode"] == "REPLAY"


def test_sqlite_sink_round_trip(tmp_path):
    db = tmp_path / "a.sqlite"
    with SqliteSink(db) as sink:
        sink.start_run(RUN)
        sink.write([ALERT], [PRED])
        sink.end_run("r1", END)
    conn = sqlite3.connect(db)
    a = conn.execute("SELECT mode, source_record, predicted_class, is_attack, ground_truth, run_id FROM alerts").fetchall()
    p = conn.execute("SELECT source_record, attack_proba, alert FROM replay_predictions").fetchall()
    r = conn.execute("SELECT status, n_records, n_alerts, model_hash FROM runs").fetchall()
    conn.close()
    assert a == [("REPLAY", 7, "DDoS UDP", 1, "DDoS UDP", "r1")]
    assert p == [(7, 0.95, 1)]
    assert r == [("completed", 1, 1, "abc")]


def test_sqlite_live_mode_drops_ground_truth_and_refuses_predictions(tmp_path):
    db = tmp_path / "a.sqlite"
    live = {**RUN, "mode": "LIVE"}
    with SqliteSink(db) as sink:
        sink.start_run(live)
        sink.write([{**ALERT, "mode": "LIVE"}])
        with pytest.raises(ValueError):
            sink.write([], [PRED])
    conn = sqlite3.connect(db)
    assert conn.execute("SELECT ground_truth FROM alerts").fetchone() == (None,)
    conn.close()


def test_bad_mode_rejected(tmp_path):
    with SqliteSink(tmp_path / "a.sqlite") as sink, pytest.raises(ValueError):
        sink.start_run({**RUN, "mode": "replay-ish"})
