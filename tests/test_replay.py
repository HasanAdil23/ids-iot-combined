import sqlite3

import pandas as pd
import pytest

from ids import config
from ids.alerts import CsvSink, SqliteSink
from ids.detector import Detector
from ids.replay import build_plan, load_scenario, replay, scenario_path


@pytest.fixture(scope="module")
def detector(tiny_bundle_dir):
    return Detector.from_bundle("tiny", model_dir=tiny_bundle_dir)


@pytest.fixture(scope="module")
def source():
    df = pd.read_csv(config.TEST_MULTICLASS, nrows=400)
    df.index.name = "source_record"
    return df


def run_dict(run_id="t1"):
    return {"run_id": run_id, "mode": config.MODE_REPLAY, "model_hash": "h", "data_file": "test", "rate": 0}


def test_limit_respected(detector, source, tmp_path):
    phases = build_plan(source, limit=50)
    s = replay(phases, detector, [SqliteSink(tmp_path / "a.sqlite")], run_dict(), batch_size=16)
    assert s.status == "completed" and s.n_records == 50
    conn = sqlite3.connect(tmp_path / "a.sqlite")
    assert conn.execute("SELECT COUNT(*) FROM replay_predictions").fetchone()[0] == 50
    n_alerts = conn.execute("SELECT COUNT(*) FROM alerts").fetchone()[0]
    conn.close()
    assert n_alerts == s.n_alerts


def test_rate_roughly_respected(detector, source, tmp_path):
    # 40 records at 200/s should take about 0.2 s.
    phases = build_plan(source, limit=40)
    s = replay(phases, detector, [], run_dict(), rate=200, batch_size=10)
    assert 0.18 <= s.elapsed_s <= 1.0


def test_classes_filter_and_shuffle(source):
    (phase,) = build_plan(source, classes=["benign"], shuffle=True, seed=1)
    assert set(phase.frame["label"]) == {"benign"}
    (again,) = build_plan(source, classes=["benign"], shuffle=True, seed=1)
    assert list(phase.frame.index) == list(again.frame.index)


def test_unknown_class_fails_loudly(source):
    with pytest.raises(ValueError, match="Unknown class"):
        build_plan(source, classes=["DDoS Everything"])


@pytest.mark.parametrize("name", ["demo_burst", "demo_mqtt"])
def test_scenarios_build_on_full_test_without_reuse(name):
    df = pd.read_csv(config.TEST_MULTICLASS, usecols=["label"])
    scenario = load_scenario(scenario_path(name))
    phases = build_plan(df, scenario=scenario)
    assert [p.name for p in phases] == [p["name"] for p in scenario["phases"]]
    for p, spec in zip(phases, scenario["phases"]):
        assert len(p.frame) == spec["n"]
        assert set(p.frame["label"]) <= set(spec["classes"])
    all_rows = [i for p in phases for i in p.frame.index]
    assert len(all_rows) == len(set(all_rows))
    # Seeded: same rows on a second build.
    assert [list(p.frame.index) for p in build_plan(df, scenario=scenario)] == [list(p.frame.index) for p in phases]


def test_interrupt_flushes_and_marks_run(detector, source, tmp_path):
    db = tmp_path / "a.sqlite"
    csv_sink = CsvSink(tmp_path)
    calls = []

    def stop_after_two(b):
        calls.append(b)
        if len(calls) == 2:
            raise KeyboardInterrupt

    s = replay(build_plan(source, limit=100), detector, [csv_sink, SqliteSink(db)], run_dict("t2"),
               batch_size=10, on_batch=stop_after_two)
    assert s.status == "interrupted" and s.n_records == 20
    assert csv_sink._file.closed
    conn = sqlite3.connect(db)
    assert conn.execute("SELECT status, n_records FROM runs").fetchone() == ("interrupted", 20)
    assert conn.execute("SELECT COUNT(*) FROM replay_predictions").fetchone()[0] == 20
    conn.close()


def test_live_mode_refused(detector, source):
    with pytest.raises(ValueError):
        replay(build_plan(source, limit=5), detector, [], {**run_dict(), "mode": config.MODE_LIVE})


def test_run_replay_dataset_flag_pairs_bundle_and_data():
    import scripts_path_helper  # noqa: F401
    import run_replay

    v2 = run_replay.parse_args([])
    assert v2.dataset == "v2" and v2.bundle == config.V2_BUNDLE and v2.data.endswith("test_multiclass_v2.csv")
    v1 = run_replay.parse_args(["--dataset", "v1"])
    assert v1.bundle == config.V1_BUNDLE and v1.data == str(config.TEST_MULTICLASS)
    mixed = run_replay.parse_args(["--dataset", "v1", "--bundle", "x"])
    assert mixed.bundle == "x" and mixed.data == str(config.TEST_MULTICLASS)


def test_default_bundle_is_v2_and_v1_kept():
    assert config.DEFAULT_BUNDLE == config.V2_BUNDLE == "rf200_v2_full"
    assert config.REPLAY_DATASETS["v1"]["bundle"] == "rf200_full"
