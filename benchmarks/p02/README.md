# P-02 — level calibration acceptance benchmark

This directory records the acceptance evidence for the fixed-level CandidateV2
path. It contains two separate measurements.

## Fixed FHN gain

`p02_level_calibration_benchmark` measures the unnormalised cortical output for
five frozen P-06 presets, five brain profiles and eight domain-separated seeds.
The gain is selected before FHN with the frozen rule:

```text
min(1 / median(p95(abs(EEG))), 2.5 / max(abs(EEG)))
```

Run it from the repository root:

```bash
cargo run --release --locked --bin p02_level_calibration_benchmark
```

The 200 observations selected `FHN_EEG_GAIN_V1 =
0.8137176814120619`. Raw observations are in
[`results/fhn_gain_raw.csv`](results/fhn_gain_raw.csv) and the derived values in
[`results/fhn_gain_summary.json`](results/fhn_gain_summary.json).

## Repeated P-06 replication benchmark

The P-06 precision benchmark was rerun with model signature schema 4,
CandidateV2 and `virtual-reference-v1`:

```bash
cargo run --release --locked --bin p06_replication_benchmark -- \
  --manifest benchmarks/p02/replication_manifest.json --threads 8
```

It evaluated 1600 stochastic realizations and wrote 14,400 goal scores. Panels
with 4 and 8 replicates missed the predeclared p95 absolute-error threshold of
0.01. Panels with 16 and 32 replicates passed every threshold. The smallest
passing candidate panel was 16:

| Replicates | p95 absolute error | Median Spearman | Top-1 or reference inconclusive | Result |
|---:|---:|---:|---:|---|
| 4 | 0.01469758 | 1.0 | 0.998611 | fail |
| 8 | 0.01061064 | 1.0 | 0.998611 | fail |
| 16 | 0.00746264 | 1.0 | 1.0 | pass |
| 32 | 0.00394757 | 1.0 | 1.0 | pass |

The full protocol is frozen in
[`replication_manifest.json`](replication_manifest.json). Raw results are in
[`results/replication_raw_scores.csv`](results/replication_raw_scores.csv), and
the summary is in
[`results/replication_summary.json`](results/replication_summary.json).

The value 16 is evidence for this CandidateV2 benchmark configuration. It does
not change the repository-wide default of 64 replicates; that is a separate
promotion decision.

[`manifest.json`](manifest.json) links both measurements and records the final
P-02 acceptance status.
