# Start here: setting up and running the IDS work in Claude Code

This file is for you (Hamza), not for the repo. Do the setup once, then paste the prompts one stage at a time.

## One-time setup

1. Put the files into the repo:
   ```
   D:\CicIomt\ids-iot-combined\
     CLAUDE.md                      <- from this pack (repo root)
     docs\IDS_ROADMAP.md            <- from this pack
     docs\handoff\CICIoMT_IDS_FYP_Handoff_and_Implementation_Plan.pdf   <- your handoff PDF
   ```
2. Open a terminal in `D:\CicIomt\ids-iot-combined` and run `claude`.
3. Optional but useful: if you have any ChatGPT chat exports or notes with script code that isn't in the repo yet, put
   them in `docs\handoff\` too. Claude Code will read the repo itself, so you don't need to paste code.

## How to drive each stage

- Start each stage in **plan mode** (press `Shift+Tab` until it shows plan mode), so Claude proposes a plan before it
  touches files. Approve, then let it build.
- After a stage is committed, run `/clear` before the next stage. `CLAUDE.md` and `docs/PROGRESS.md` carry the context
  forward, so a fresh session stays focused.
- If it starts guessing a feature formula, inventing numbers, or calling replay "live", say: *"Re-read CLAUDE.md §5."*

---

## Prompt 0: audit (paste first)

```
Read CLAUDE.md, docs/IDS_ROADMAP.md, and the handoff PDF in docs/handoff/.
Then do Stage 0 (repo audit) exactly as the roadmap describes. Don't create or change any code yet. Only the docs Stage 0
asks for. Report: what matches the handoff, what doesn't, the exact 45 feature names and 18 label strings, package
versions, the working python command, and the IAT summary stats. End with any questions you have for me before Stage A.
```

## Prompt A: model packaging

```
Start Stage A (model packaging) from docs/IDS_ROADMAP.md. Propose the plan first: files, functions, and what the tests
check. After I approve, implement it, run the export and the tests, and show me the real validation metrics, the model
file sizes, and the metadata JSON. Update PROGRESS.md and commit.
```

## Prompt B: detection engine

```
Start Stage B (detection engine). Plan first. Include the validation-only threshold sweep and the latency benchmark.
Show me the benign-FPR vs attack-recall table from validation and recommend a threshold, but let me choose. Record my
choice in DECISIONS.md.
```

## Prompt C: replay demo

```
Start Stage C (replay demonstration). Plan first. I want one command that runs a demo scenario (benign traffic, then an
attack burst, then benign), prints [REPLAY] console lines, and writes alerts to CSV + SQLite. Then run eval_replay.py on a
full-test-sample run and show me the report, including benign false-positive rate.
```

## Prompt D: feature parity (research)

```
Start Stage D (feature-parity research). Use web search and fetch the primary sources: the CICIoMT2024 paper, the
dataset page, and any CIC feature-extraction code (also check CICIoT2023's supplementary code). Build docs/FEATURES.md for
all 45 features with sources, and mark anything unsourced as UNKNOWN. Then do the IAT investigation and the no-IAT
ablation on the validation split. Present findings and the options for the live feature set. Don't start Stage E.
```

## Prompt E: live IDS

```
Start Stage E using the decisions in FEATURES.md and DECISIONS.md. Plan first, including which collector and why, where it
runs (test host, then the gateway Pi), and the parity test. Capture must be passive. Begin with a pcap-file mode before
live interface mode.
```

## Prompt F: dashboard

```
Start Stage F. Before building, ask me whether to do a standalone page (FastAPI+HTML or Streamlit) or an API for the
MedMusketeer Next.js dashboard.
```

## Prompt G: IPS (lab only)

```
Start Stage G in dry_run mode only. Plan the nftables policy, allowlist, TTL, kill switch and fail-open behaviour. Don't
run enforce mode until I confirm I'm on the isolated lab network.
```

## Prompt H: evaluation

```
Start Stage H. Build the final evaluation scripts and docs/EVALUATION.md. Every number must come from a logged run.
```

---

## Things worth knowing before you start

- **The class list in your handoff PDF is cut off** (it stops at "DoS Publish F…"). Stage 0 reads the real labels from
  the data, so nothing is retyped from memory.
- **IAT is your top feature, and it may be an artifact.** On the official CICIoT2023 page (which appears to use the same
  feature set), IAT averages about 83 million with a very narrow spread, which looks more like a clock value than a
  packet gap. If CICIoMT2024 is the same, a model leaning on IAT will look good offline and fail live. Stage 0 checks the
  numbers and Stage D runs a no-IAT ablation. Better to find out now than in the viva.
- **The 200-tree "best" was picked on the test set.** Stage A adds a validation split so you have an honest selection
  score to report alongside the 84.46%.
- **IDS placement:** traffic arriving at your broker Pi comes through the Cloudflare Tunnel, so per-device source info may
  be hidden there. The gateway Pi (or a mirror port) is the likely place to sniff. Stage E confirms this.
