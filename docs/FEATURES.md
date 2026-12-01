# FEATURES.md: the 45 CICIoMT2024 features (Stage D, 2026-12-01)

What each model input means, where the definition comes from, and whether we can reproduce it on live traffic.
Rule (CLAUDE.md §5.1): no feature formula without a source. A gap is written as `UNKNOWN — needs source`.

## Sources

| id | source | what it gives |
|---|---|---|
| S1 | CICIoMT2024 dataset page, https://www.unb.ca/cic/datasets/iomt-dataset-2024.html | capture with a network tap; folder layout (PCAP `attacks/train`, `attacks/test`, `csv`); feature names + summary stats. No definitions, no code link, no PCAP sizes |
| S2 | Dadkhah et al., *CICIoMT2024: Attack Vectors in Healthcare devices…*, preprint, Preprints.org, doi:10.20944/preprints202402.0898.v1 (16 Feb 2024; **not peer reviewed**). §5 p.15 (method), Table 5 p.17 (features), Table 7 (counts) | DPKT extractor; tcpdump splits PCAPs into chunks; **packets averaged over windows of 10 or 100**; train/test = 80/20 **of PCAP files**; one-line definitions of 44 features (Table 5 cites S3) |
| S3 | Neto et al., *CICIoT2023: A Real-Time Dataset and Benchmark for Large-Scale Attacks in IoT Environment*, Sensors 23(13):5941, 2023, https://pmc.ncbi.nlm.nih.gov/articles/PMC10346235/ , §4 and Table 4 | same feature set (47 incl. `ts`, `flow_duration`, `urg_count`); `Duration` = TTL; `ts` dropped and used only for sorting; DPKT; windows of 10/100 |
| S4 | CICIoT2023 dataset page, https://www.unb.ca/cic/datasets/iotdataset-2023.html | mentions "supplementary material" with source code, but **no link** to it; download only through a request form |
| E | Our own measurements on `train_multiclass_v2.csv` (and, for IAT provenance only, the IAT column of `test_multiclass_v2.csv`): `results/stageD_iat_decoded.csv`, `stageD_time_dependence.csv`, `stageD_arp_*.csv`; `scripts/analyze_stage_d.py` | empirical checks of the definitions. Evidence, never a definition by itself |

**Not found:** the CIC feature-extraction code for CICIoMT2024 or CICIoT2023 (no public link in S1–S4); the published
journal version of S2 (*Internet of Things* v.28, Dec 2024; paywalled, not read; it may differ from the preprint).
A third-party GitHub extractor claims to reproduce a *later 39-column* CICIoT2023 release; it is a different column set
and not a CIC source, so it is **not** used here.

## Aggregation unit (what one CSV row is)

- **One row = the mean of per-packet values over a fixed window of consecutive packets** in a PCAP chunk (S2 §5: "we
  average packets with varying window sizes of 10 … and 100 … packets"; S3 §4 says the same).
  - window **10**: benign, ARP spoofing, ping sweep, vulnerability scan, OS scan, port scan, MQTT malformed data;
  - window **100**: all DoS/DDoS floods (TCP, ICMP, SYN, UDP) and the MQTT connect/publish floods (S2 §5).
  - So the window size itself differs by class: a live extractor using one window size cannot match both groups.
- Values are therefore **fractions or averages**: a flag column of 0.3 means 3 of 10 packets had the flag
  (E: all flag/protocol columns are in [0, 1]).
- Some features are described as "in a flow" (S2/S3), so the extractor also keeps per-flow state. **How a flow is keyed,
  when it starts/ends, and whether state resets per PCAP chunk is UNKNOWN — needs source** (the extractor code).
- PCAP chunking: tcpdump splits each capture into smaller files before extraction (S2 §5; S3 says 10 MB chunks for
  CICIoT2023). Any per-flow or "previous packet" state therefore depends on where a chunk starts (inferred).
- Train/test: whole PCAP files, 80/20 (S2 §5). E: the test rows of each window-10 class start at the exact time the
  train rows end (`results/stageD_iat_decoded.csv`), i.e. the split is a split **in time** within one capture session.

## Feature table

Columns: `#` = contract order. Unit/value: what the stored number is after window averaging. Scope: per packet → window
mean, unless said otherwise. Confidence: **confirmed** (sourced and consistent with E), **inferred** (sourced but E
contradicts or adds to it, or derived from E), **UNKNOWN**. Live class: see next section.

| # | name | definition (source) | unit / value | scope | direction | confidence | live class |
|---|---|---|---|---|---|---|---|
| 1 | Header_Length | "Length of the packet header" (S2 T5 #1) | bytes per S2, but E: benign median 167,544, max 9,704,085 | S2: per packet. E contradicts: looks accumulated over a flow or chunk | – | **inferred: S2 definition contradicted by data; real computation UNKNOWN — needs source** | b |
| 2 | Protocol Type | "Type of protocol used (IP, UDP, TCP, etc.) expressed in integer values" (S2 #44; S3 #4) | IP protocol number (E: medians 6 / 17 / 1 match TCP / UDP / ICMP), averaged → fractional | per packet → mean | – | confirmed (number mapping inferred from E) | a |
| 3 | Duration | "Lifetime of the packet in transit" (S2 #2) = "Time-to-Live (ttl)" (S3 #5) | IP TTL, 0–255 (E: mostly 64, also 248, 83.1) | per packet → mean | – | confirmed | b (device/OS fingerprint of the lab hosts) |
| 4 | Rate | "Speed of packet transmission within a flow" (S2 #3) | packets/s assumed; formula **UNKNOWN — needs source**. E: max 2,097,152 = 2²¹ (division by a tiny time) | flow (definition) | – | UNKNOWN formula | c |
| 5 | Srate | "Transmission speed of outgoing packets in a flow" (S2 #4) | as Rate. E: **Srate = Rate in 100% of v2 train rows** | flow | "outgoing" relative to what: **UNKNOWN** | UNKNOWN formula | c |
| 6 | Drate | not in S2 Table 5; "Rate of inbound packets transmission in a flow" (S3 #8) | E: **0 in every v2 train row** (no information) | flow | inbound | inferred | c (constant) |
| 7–13 | fin/syn/rst/psh/ack/ece/cwr_flag_number | "Value of the X flag in TCP/IP" (S2 #5–11; S3 #9–15) | fraction of window packets with the flag set (E: in [0, 1]) | per packet → mean | – | confirmed | a |
| 14 | ack_count | "Tally of Ack flag occurrences in a flow" (S2 #13) | E: max 3.3 | flow state → mean; flow scope **UNKNOWN** | – | inferred | b |
| 15 | syn_count | "Tally of Syn flag occurrences in a flow" (S2 #12) | E: max 6.7 | as above | – | inferred | b |
| 16 | fin_count | "Tally of Fin flag occurrences in a flow" (S2 #14) | E: up to ~9.6k in S2 Table 6 | as above; accumulates | – | inferred | b |
| 17 | rst_count | "Tally of Rst flag occurrences in a flow" (S2 #15) | E: benign median 1,592, max 9,568, far above a 10-packet window, so it accumulates beyond the window | as above | – | inferred | b |
| 18–24 | HTTP, HTTPS, DNS, Telnet, SMTP, SSH, IRC | "Denotes the use of X in application layer protocols" (S2 #16–23) | fraction of window packets. How X is detected (port numbers?) **UNKNOWN — needs source** | per packet → mean | – | confirmed meaning, detection rule UNKNOWN | a |
| 25–26 | TCP, UDP | "Usage of TCP/UDP in the transport layer" (S2 #24–25) | fraction of window packets | per packet → mean | – | confirmed | a |
| 27 | DHCP | "Presence of DHCP in the application layer protocol" (S2 #26) | fraction; detection rule UNKNOWN | per packet → mean | – | confirmed meaning | a |
| 28 | ARP | "Usage of ARP in the link layer protocol" (S2 #27) | fraction of window packets that are ARP. E: IPv + ARP = 1 in 98.7% of rows | per packet → mean | – | confirmed | a |
| 29 | ICMP | "Usage of ICMP in the network layer protocol" (S2 #28) | fraction | per packet → mean | – | confirmed | a |
| 30 | IGMP | "Denotes the use of IGMP…" (S2 #16) | fraction | per packet → mean | – | confirmed | a |
| 31 | IPv | "Usage of IP in the network layer protocol" (S2 #29) | fraction | per packet → mean | – | confirmed | a |
| 32 | LLC | "Usage of LLC in the link layer protocol" (S2 #30) | E: **LLC = IPv in 100% of rows**, so not an independent LLC detector; real rule UNKNOWN | per packet → mean | – | inferred | a (redundant) |
| 33 | Tot sum | "Total packet length within a flow" (S2 #31) | bytes; E max 23,472 | flow; scope **UNKNOWN** | – | UNKNOWN scope | c |
| 34 | Min | "Shortest packet length in a flow" (S2 #32) | bytes | flow; scope UNKNOWN | – | UNKNOWN scope | c |
| 35 | Max | "Longest packet length in a flow" (S2 #33) | bytes | flow; scope UNKNOWN | – | UNKNOWN scope | c |
| 36 | AVG | "Mean packet length in a flow" (S2 #34) | bytes | flow; scope UNKNOWN | – | UNKNOWN scope | c |
| 37 | Std | "Variability in packet length within a flow" (S2 #35) | bytes | flow; scope UNKNOWN | – | UNKNOWN scope | c |
| 38 | Tot size | "Length of the packet" (S2 #36; S3 "Packet's length") | bytes, frame length (E: min 42, max 1,514 = Ethernet frame without FCS, inferred) | per packet → mean | – | confirmed | a |
| 39 | **IAT** | "Interval between the current and previous packet" (S2 #37; S3 "time difference with the previous packet") | **E contradicts the definition**: about half the rows of window-10 classes have IAT ≈ 1.694 × 10⁸, and **IAT × 10 decodes to a Unix time in Aug–Sep 2023** that is constant within a class and continues from train into test. Inferred: some packets in each window take the absolute capture timestamp (previous-packet time = 0), and the window mean divides it by 10. For window-100 classes the values are also on the timestamp scale (4.5–10.2 × 10⁷); no single factor decodes them | per packet → mean | – | **inferred: capture-clock artifact** (exact code UNKNOWN) | **b** |
| 40 | Number | "Total number of packets in the flow" (S2 #38) | E: takes near-fixed values per class group (median 5.5 benign/ARP/OS Scan/VulScan, 9.5 floods, 13.5 Port Scan/Malformed), max 15 | flow; scope UNKNOWN | – | inferred: looks like an extractor batching artifact | b |
| 41 | Magnitue (sic) | "Root mean square of the averages of incoming and outgoing packet lengths in the flow" (S2 #40); "(avg in + avg out)^0.5" (S3 #43) | E: Magnitue²/2 vs AVG correlation 0.997, which fits the S3 form | flow; in/out direction rule UNKNOWN | in + out | inferred (S2 and S3 wording differ) | c |
| 42 | Radius | "Root mean square of the variances of incoming and outgoing packet lengths" (S2 #39); "(var in + var out)^0.5" (S3 #44) | bytes | flow | in + out | inferred | c |
| 43 | Covariance | "Covariance between the lengths of incoming and outgoing packets" (S2 #42) | bytes² | flow | in, out | inferred | c |
| 44 | Variance | "Ratio of the variances of incoming to outgoing packet lengths in the flow" (S2 #41) | E: values cluster at 0, 1, 0.9, 0.8 and stay in [0, 1], which does not look like a ratio of variances; real computation **UNKNOWN — needs source** | flow | in / out | UNKNOWN | c |
| 45 | Weight | "Product of the number of incoming and outgoing packets" (S2 #43) | E: near-fixed per class group (38.5 / 141.5 / 244.6), moving with Number | flow | in × out | inferred | b |

## Time / session dependence (live classes)

- **(a) behavioural, reproducible live**: per-packet header fields, averaged over a packet window. 24 features:
  7 TCP flags, Protocol Type, HTTP, HTTPS, DNS, Telnet, SMTP, SSH, IRC, TCP, UDP, DHCP, ARP, ICMP, IGMP, IPv, LLC,
  Tot size. They are still exposed to: the window size (10 vs 100 differs by class), the port rule for application
  protocols (UNKNOWN), and LLC = IPv redundancy.
- **(b) capture-clock, capture-state, extractor-batching or lab-fingerprint dependent**: 9 features.
  - `IAT`: capture timestamp (above).
  - `Header_Length`, `rst_count`, `fin_count`: values far beyond one window; they accumulate over the flow or chunk,
    so they depend on where capture or chunking started.
  - `ack_count`, `syn_count`: same "in a flow" state; flow scope unknown.
  - `Number`, `Weight`: near-fixed per class group; look like extractor batching.
  - `Duration` (TTL): reproducible, but encodes the OS and hop count of the lab attackers and devices, not the
    behaviour.
- **(c) behavioural in principle, formula or flow scope unsourced**: 12 features. `Rate`, `Srate` (equal to Rate in
  all rows), `Drate` (always 0), `Tot sum`, `Min`, `Max`, `AVG`, `Std`, `Magnitue`, `Radius`, `Covariance`,
  `Variance`. They can be reimplemented, but **parity cannot be proven** without the CIC code or a PCAP→CSV reference
  pair.

The same lists are the constants `CLASS_B` / `CLASS_C` in `scripts/analyze_stage_d.py`. Keep the two in sync.

### Evidence that is weak or negative
- The within-capture drift check (`results/stageD_time_dependence.csv`: KS train segments vs validation segments,
  Spearman with raw row position) does **not** single out class (b). IAT has the highest median KS (0.18), but most
  features drift a little. Validation segments come from the same capture hours as training, so this test cannot see
  session effects. The class assignment rests on the definitions and the value ranges above, not on this test.

## PCAP availability (for a parity test or an own-extractor retrain)
- S1/S2: PCAPs exist for every class, under `CICIoMT2024/WiFi_and_MQTT/attacks/{train,test}` (and `profiling/`), at
  http://cicresearch.ca/IOTDataset/CICIoMT2024/ . **Access is through a download request form.**
- **PCAP sizes per class or category: UNKNOWN.** Neither S1, S2, nor the IEEE DataPort entry (csv.zip 268.2 MB only)
  lists them. They will only be known after the form is submitted. Nothing was downloaded.
- S2 Table 7 gives the row counts per class. With 10- or 100-packet windows, a rough packet count is rows × window
  (e.g. benign 230,339 rows × 10 ≈ 2.3 M packets). That is an order of magnitude only, not a size.
