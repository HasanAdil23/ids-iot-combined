"""Evaluate one REPLAY run from results/ids_alerts.sqlite and write results/replay_<run_id>/.

Reads the run's replay_predictions rows (every record, with ground truth). Reports:
  - 18-class: accuracy, macro P/R/F1, per-class report, confusion matrix (CSV + PNG)
  - alerting, for BOTH policies from the same predictions:
      default            predicted class != benign
      threshold t = 0.70 attack_proba >= 0.70   (PROVISIONAL, chosen on validation, ADR-004)
    benign false-positive rate, attack detection rate, missed-attack rate, alert volume
  - per-phase alert counts (scenario runs), throughput

When the replayed file is the test sample, this is a TEST-SET evaluation for reporting only.

Usage:  conda run -n ciciomt python scripts/eval_replay.py --run-id <run_id>
        conda run -n ciciomt python scripts/eval_replay.py --latest
"""

import argparse
import json
import sqlite3
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ids import config  # noqa: E402
from ids.evaluation import alert_metrics, multiclass_metrics, policy_alerts  # noqa: E402

POLICIES = [
    ("default (predicted class != benign)", "predicted_attack", None),
    (f"threshold attack_proba >= {config.MIN_ATTACK_PROBA:.2f} (PROVISIONAL, ADR-004)", "attack_proba_threshold",
     config.MIN_ATTACK_PROBA),
]


def load_run(db, run_id=None, latest=False):
    conn = sqlite3.connect(db)
    try:
        if latest:
            row = conn.execute("SELECT run_id FROM runs ORDER BY started_utc DESC LIMIT 1").fetchone()
            if row is None:
                sys.exit(f"No runs in {db}")
            run_id = row[0]
        runs = pd.read_sql_query("SELECT * FROM runs WHERE run_id = ?", conn, params=(run_id,))
        if runs.empty:
            sys.exit(f"run_id {run_id!r} not found in {db}")
        preds = pd.read_sql_query("SELECT * FROM replay_predictions WHERE run_id = ? ORDER BY rowid", conn,
                                  params=(run_id,))
        n_alert_rows = conn.execute("SELECT COUNT(*) FROM alerts WHERE run_id = ?", (run_id,)).fetchone()[0]
    finally:
        conn.close()
    return runs.iloc[0].to_dict(), preds, n_alert_rows


def plot_confusion(cm, path, title):
    norm = cm.div(cm.sum(axis=1).replace(0, 1), axis=0)
    fig, ax = plt.subplots(figsize=(12, 10))
    im = ax.imshow(norm.to_numpy(), cmap="Blues", vmin=0, vmax=1)
    ax.set_xticks(range(len(cm.columns)), cm.columns, rotation=60, ha="right", fontsize=8)
    ax.set_yticks(range(len(cm.index)), cm.index, fontsize=8)
    for i in range(cm.shape[0]):
        for j in range(cm.shape[1]):
            v = cm.iat[i, j]
            if v:
                ax.text(j, i, str(v), ha="center", va="center", fontsize=6,
                        color="white" if norm.iat[i, j] > 0.5 else "black")
    ax.set_xlabel("predicted")
    ax.set_ylabel("true")
    ax.set_title(title, fontsize=10)
    fig.colorbar(im, ax=ax, fraction=0.046, label="row-normalised share")
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def pct(x):
    return f"{100 * x:.2f}%"


def main(argv=None):
    ap = argparse.ArgumentParser(description="Evaluate a REPLAY run.")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--run-id")
    g.add_argument("--latest", action="store_true")
    ap.add_argument("--db", default=str(config.ALERTS_DB))
    ap.add_argument("--out-dir", default=str(config.RESULTS_DIR))
    args = ap.parse_args(argv)

    run, preds, n_alert_rows = load_run(args.db, args.run_id, args.latest)
    run_id = run["run_id"]
    if run["mode"] != config.MODE_REPLAY:
        sys.exit(f"Run {run_id} has mode {run['mode']!r}; only REPLAY runs carry ground truth")
    if preds.empty:
        sys.exit(f"Run {run_id} has no replay_predictions rows")

    out = Path(args.out_dir) / f"replay_{run_id}"
    out.mkdir(parents=True, exist_ok=True)

    # Consistency check: the stored alert flags must match the run's policy re-applied to the stored scores.
    stored_policy_alerts = policy_alerts(preds["predicted_class"], preds["attack_proba"], run["alert_policy"],
                                         run["min_attack_proba"])
    if not (stored_policy_alerts == preds["alert"].astype(bool).to_numpy()).all():
        sys.exit("Stored alert flags do not match the run's policy; the database is inconsistent")
    if n_alert_rows != int(preds["alert"].sum()):
        sys.exit(f"alerts table has {n_alert_rows} rows but replay_predictions has {int(preds['alert'].sum())} alerts")

    truth, pred = preds["ground_truth"], preds["predicted_class"]
    mc, per_class, cm = multiclass_metrics(truth, pred)

    policies = {}
    for title, policy, t in POLICIES:
        m = alert_metrics(truth, policy_alerts(pred, preds["attack_proba"], policy, t))
        m.update(policy=policy, min_attack_proba=t, title=title)
        policies[policy] = m

    phases = []
    for name, g_ in preds.groupby("phase", sort=False):
        row = {"phase": name, "records": len(g_), "true_attacks": int((g_["ground_truth"] != config.BENIGN_LABEL).sum())}
        for _, policy, t in POLICIES:
            row[f"alerts_{policy}"] = int(policy_alerts(g_["predicted_class"], g_["attack_proba"], policy, t).sum())
        phases.append(row)

    elapsed, processing = float(run["elapsed_s"] or 0), float(run["processing_s"] or 0)
    throughput = {
        "records": int(len(preds)),
        "elapsed_s": elapsed,
        "processing_s": processing,
        "wall_clock_records_per_s": len(preds) / elapsed if elapsed else None,
        "detector_records_per_s": len(preds) / processing if processing else None,
        "requested_rate": run["rate"],
    }

    is_test = run["data_file"] in {d["data"].name for d in config.REPLAY_DATASETS.values()}
    metrics = {
        "mode": config.MODE_REPLAY,
        "run": {k: run[k] for k in ("run_id", "started_utc", "ended_utc", "status", "model_hash", "data_file",
                                    "rate", "notes", "alert_policy", "min_attack_proba")},
        "test_set_evaluation_for_reporting_only": is_test,
        "multiclass": mc,
        "alerting": policies,
        "phases": phases,
        "throughput": throughput,
    }
    with open(out / "metrics.json", "w", encoding="utf-8") as f:
        json.dump(metrics, f, indent=2, default=float)
    per_class.to_csv(out / "per_class_report.csv", float_format="%.4f")
    cm.to_csv(out / "confusion_matrix.csv")
    plot_confusion(cm, out / "confusion_matrix.png",
                   f"REPLAY run {run_id}: {len(preds):,} records of {run['data_file']} (counts; colour = row share)")

    report = render_report(run, mc, per_class, policies, phases, throughput, is_test, len(preds))
    (out / "report.md").write_text(report, encoding="utf-8")
    print(report)
    print(f"[REPLAY] wrote {out}")
    return 0


def render_report(run, mc, per_class, policies, phases, tp, is_test, n):
    L = []
    L.append(f"# REPLAY evaluation: run `{run['run_id']}`\n")
    L.append("> **Mode: REPLAY.** Pre-computed CICIoMT2024 feature rows were streamed through the detector. "
             "This is not live traffic and says nothing about live performance.\n")
    if is_test:
        L.append(f"> **Test-set evaluation for reporting only.** Every number below comes from the sampled "
                 f"{n:,}-row multiclass test subset (`{run['data_file']}`). No threshold, feature or hyperparameter "
                 "choice may be based on it. Choices are made on validation data carved from train "
                 "(CLAUDE.md rule 3).\n")
    L.append("> Probabilities are uncalibrated model scores (CLAUDE.md rule 7). The t = 0.70 threshold was chosen on "
             "validation data in Stage B (ADR-004, PROVISIONAL). It is reported here, not re-tuned.\n")

    L.append("## Run\n")
    L.append("| field | value |\n|---|---|")
    for k in ("run_id", "status", "started_utc", "ended_utc", "data_file", "notes", "alert_policy"):
        L.append(f"| {k} | {run[k]} |")
    L.append(f"| model_sha256 | `{run['model_hash'][:16]}…` |")
    rate = "max (0)" if not run["rate"] else f"{run['rate']:g}/s"
    L.append(f"| requested rate | {rate} |")
    L.append("")

    L.append("## 18-class results\n")
    L.append(f"Accuracy **{pct(mc['accuracy'])}**, macro precision {pct(mc['macro_precision'])}, "
             f"macro recall {pct(mc['macro_recall'])}, macro F1 **{pct(mc['macro_f1'])}** on {mc['n']:,} records.\n")

    L.append("## Alerting (binary view, both policies from the same predictions)\n")
    L.append("An attack record counts as detected if it raised an alert, whatever attack class was predicted.\n")
    L.append("| policy | benign FPR | false alerts / benign | detection rate | missed attacks | missed-attack rate "
             "| alerts | alert precision |")
    L.append("|---|---|---|---|---|---|---|---|")
    for m in policies.values():
        L.append(f"| {m['title']} | **{pct(m['benign_fpr'])}** | {m['false_alerts']} / {m['n_benign']} | "
                 f"{pct(m['attack_detection_rate'])} | {m['missed_attacks']} / {m['n_attack']} | "
                 f"{pct(m['missed_attack_rate'])} | {m['alerts']:,} | {pct(m['alert_precision'])} |")
    L.append("")

    if len(phases) > 1:
        L.append("## Phases\n")
        L.append("| phase | records | true attacks | alerts (default) | alerts (t = 0.70) |\n|---|---|---|---|---|")
        for p in phases:
            L.append(f"| {p['phase']} | {p['records']} | {p['true_attacks']} | {p['alerts_predicted_attack']} | "
                     f"{p['alerts_attack_proba_threshold']} |")
        L.append("")

    L.append("## Per-class report\n")
    L.append("| class | precision | recall | F1 | support |\n|---|---|---|---|---|")
    for cls, r in per_class.iterrows():
        L.append(f"| {cls} | {r['precision']:.4f} | {r['recall']:.4f} | {r['f1']:.4f} | {int(r['support'])} |")
    L.append("")
    L.append("Confusion matrix: `confusion_matrix.csv` and `confusion_matrix.png` (rows = true class).\n")

    L.append("## Throughput (dev PC, not the Pi)\n")
    wc = tp["wall_clock_records_per_s"]
    dr = tp["detector_records_per_s"]
    L.append(f"- {tp['records']:,} records in {tp['elapsed_s']:.2f} s wall clock "
             f"({wc:,.0f} records/s, includes rate-limit sleeps and logging)" if wc else "- wall clock: n/a")
    L.append(f"- {tp['processing_s']:.2f} s inside `Detector.predict` ({dr:,.0f} records/s)" if dr else
             "- detector time: n/a")
    L.append("")
    return "\n".join(L)


if __name__ == "__main__":
    sys.exit(main())
