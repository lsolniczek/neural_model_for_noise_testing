# P-15 — controlled antialias decimation evidence

This directory contains the frozen acceptance evidence for CandidateV2 model
signature schema 6 and `linear_phase_fir_v1`. Historical P-02, P-03 and P-06
artifacts remain unchanged in their original directories.

## Decimator acceptance

Run:

```sh
cargo run --release --locked --bin p15_decimation_benchmark
```

The benchmark verifies the frozen tap hash, DC gain, symmetry, output length,
impulse alignment, the frequency response on a 0.25 Hz grid, passband tone
amplitude and phase, time-domain alias tones, and full evaluation runtime.
The result is in [`results/decimation_summary.json`](results/decimation_summary.json).

| Measurement | Result | Threshold |
|---|---:|---:|
| Passband ripple, 0–80 Hz | 0.001489 dB | ≤ 0.01 dB |
| Stopband attenuation, 500–24,000 Hz | 81.048 dB | ≥ 80 dB |
| Passband amplitude error | 0.001471 dB | ≤ 0.01 dB |
| Passband phase error | < 1e-12° | ≤ 0.01° |
| Worst measured time-domain alias | −86.884 dB | ≤ −80 dB |
| Full evaluation runtime overhead | 18.9% | ≤ 25% |

The streaming FIR state occupies 4,648 bytes per channel, or 297,472 bytes for
both 32-channel ears. The shared four-band decimated buffers add 192,000 bytes
for the three-second runtime fixture.

## P-03 feature regression

Run:

```sh
cargo run --release --locked --bin p03_feature_benchmark -- \
  --manifest benchmarks/p15/p03_manifest.json
```

All 216 renders and all eight predeclared criteria passed. Detection was 100%,
the p95 rate error was 0.1172 Hz, no unmodulated case produced a false reliable
peak, and CET/ASSR invariance was 100%. See
[`results/p03_summary.json`](results/p03_summary.json) and
[`results/p03_raw.csv`](results/p03_raw.csv).

## P-02 level regression

Run:

```sh
cargo run --release --locked --bin p02_level_calibration_benchmark -- \
  --decimation-revision linear_phase_fir_v1 \
  --output-dir benchmarks/p15/results/p02
```

The 200 observations selected schema 6 gain `0.8136854020009808`. The historical
schema 4–5 gain remains versioned separately so old exports replay unchanged.
See [`results/p02/fhn_gain_summary.json`](results/p02/fhn_gain_summary.json).

## P-06 replication regression

Run:

```sh
cargo run --release --locked --bin p06_replication_benchmark -- \
  --manifest benchmarks/p15/p06_manifest.json --threads 8
```

The run evaluated 1,600 stochastic realizations and wrote 14,400 goal scores.
Panels of 16 and 32 passed all thresholds; 16 remains the smallest passing
Candidate panel. See
[`results/p06_replication_summary.json`](results/p06_replication_summary.json)
and [`results/p06_replication_raw_scores.csv`](results/p06_replication_raw_scores.csv).

Schema 5 compatibility fixtures and their generation details live in
[`../../baselines/compatibility/p15_schema5_block_average`](../../baselines/compatibility/p15_schema5_block_average).

The final repository verification completed 1,363 Rust tests with no failures
(11 explicitly ignored tests) and all 64 Python tests.
