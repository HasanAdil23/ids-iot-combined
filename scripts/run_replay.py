"""Run the IDS in REPLAY mode over the processed test sample and log alerts to CSV + SQLite.

This is a REPLAY of pre-computed dataset rows, not live traffic.

Examples (from the repo root):
  # demo scenario at 200 records/s
  conda run -n ciciomt python scripts/run_replay.py --scenario demo_burst --rate 200 --batch 64
  # MQTT demo at presentation speed
  conda run -n ciciomt python scripts/run_replay.py --scenario demo_mqtt --rate 20 --batch 10
  # whole test sample as fast as possible (for scripts/eval_replay.py)
  conda run -n ciciomt python scripts/run_replay.py --rate 0 --batch 1024
  # the old v1 model on the v1 test sample
  conda run -n ciciomt python scripts/run_replay.py --dataset v1 --scenario demo_burst

--dataset picks a matching pair of model bundle and test sample (default v2: rf200_v2_full + test_multiclass_v2.csv,
ADR-010; v1: rf200_full + test_multiclass.csv). --bundle / --data override either half.
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ids import config  # noqa: E402
from ids.alerts import CsvSink, SqliteSink  # noqa: E402
from ids.detector import Detector  # noqa: E402
from ids.replay import build_plan, load_scenario, load_source, new_run_id, replay, scenario_path  # noqa: E402

TAG = f"[{config.MODE_REPLAY}]"


def parse_args(argv=None):
    p = argparse.ArgumentParser(description="REPLAY IDS run over a processed CICIoMT2024 CSV (not live traffic).")
    p.add_argument("--dataset", choices=sorted(config.REPLAY_DATASETS), default=config.DEFAULT_REPLAY_DATASET,
                   help="sampling version: picks the model bundle and the test sample together")
    p.add_argument("--data", help="processed CSV to replay (overrides --dataset)")
    p.add_argument("--scenario", help="scenario name in scenarios/ or path to a JSON file")
    p.add_argument("--classes", nargs="+", help="only replay these labels (exact strings)")
    p.add_argument("--shuffle", action="store_true", help="seeded shuffle instead of file order")
    p.add_argument("--seed", type=int, default=config.RANDOM_STATE)
    p.add_argument("--limit", type=int, help="replay at most this many rows")
    p.add_argument("--rate", type=float, default=200.0, help="records per second; 0 = as fast as possible")
    p.add_argument("--batch", type=int, default=64, help="records per detector call")
    p.add_argument("--bundle", help="model bundle name (overrides --dataset)")
    p.add_argument("--policy", choices=config.ALERT_POLICIES, default=config.ALERT_POLICY)
    p.add_argument("--min-attack-proba", type=float, default=config.MIN_ATTACK_PROBA,
                   help="threshold for --policy attack_proba_threshold (PROVISIONAL, ADR-004)")
    p.add_argument("--db", default=str(config.ALERTS_DB))
    p.add_argument("--csv-dir", default=str(config.ALERTS_CSV_DIR))
    p.add_argument("--notes", default="")
    args = p.parse_args(argv)
    chosen = config.REPLAY_DATASETS[args.dataset]
    args.bundle = args.bundle or chosen["bundle"]
    args.data = args.data or str(chosen["data"])
    return args


def main(argv=None):
    args = parse_args(argv)
    if args.scenario and (args.classes or args.shuffle or args.limit):
        sys.exit("--scenario cannot be combined with --classes / --shuffle / --limit")

    detector = Detector.from_bundle(args.bundle, policy=args.policy, min_attack_proba=args.min_attack_proba)
    df = load_source(args.data)
    scenario = load_scenario(scenario_path(args.scenario)) if args.scenario else None
    phases = build_plan(df, scenario=scenario, classes=args.classes, shuffle=args.shuffle, seed=args.seed,
                        limit=args.limit)

    run_id = new_run_id()
    notes = args.notes or (f"scenario={scenario['name']}" if scenario else "")
    run = {"run_id": run_id, "mode": config.MODE_REPLAY, "model_hash": detector.bundle.meta["model_sha256"],
           "data_file": Path(args.data).name, "rate": args.rate, "notes": notes}

    total = sum(len(p.frame) for p in phases)
    policy = args.policy + (f" (t = {args.min_attack_proba})" if args.policy == "attack_proba_threshold" else "")
    print("=" * 78)
    print(f"{TAG} MODE: REPLAY of pre-computed dataset rows. This is NOT live traffic.")
    print(f"{TAG} run_id {run_id} | model {args.bundle} | data {Path(args.data).name} | {total} records")
    print(f"{TAG} rate {'max' if args.rate == 0 else f'{args.rate:g}/s'} | batch {args.batch} | policy {policy}")
    if scenario:
        print(f"{TAG} scenario {scenario['name']}: " + " -> ".join(f"{p.name} ({len(p.frame)})" for p in phases))
    print(f"{TAG} Ctrl+C stops the run cleanly; alerts written so far are kept.")
    print("=" * 78)

    state = {"phase": None}

    def on_batch(b):
        if b.phase != state["phase"]:
            state["phase"] = b.phase
            print(f"{TAG} --- phase: {b.phase} ---")
        print(f"{TAG} {b.clock_local} batch {b.batch_no} | phase {b.phase} | {b.n} flows | "
              f"{b.n_alerts} alerts | top: {b.top_alert_class}")

    csv_sink = CsvSink(args.csv_dir)
    summary = replay(phases, detector, [csv_sink, SqliteSink(args.db)], run, rate=args.rate,
                     batch_size=args.batch, on_batch=on_batch)

    print("=" * 78)
    print(f"{TAG} run {summary.status}: {summary.n_records} records, {summary.n_alerts} alerts, "
          f"{summary.elapsed_s:.1f} s wall clock, {summary.processing_s:.2f} s in the detector")
    for name, s in summary.per_phase.items():
        print(f"{TAG}   {name}: {s['n']} records, {s['alerts']} alerts")
    print(f"{TAG} alerts CSV: {csv_sink.path}")
    print(f"{TAG} SQLite:     {args.db}")
    print(f"{TAG} evaluate:   conda run -n ciciomt python scripts/eval_replay.py --run-id {run_id}")
    return 0 if summary.status == "completed" else 130


if __name__ == "__main__":
    sys.exit(main())
