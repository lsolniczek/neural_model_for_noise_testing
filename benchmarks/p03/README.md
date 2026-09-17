# P-03 cochlear modulation benchmark

This benchmark validates the score-inert `cochlear_modulation_v1` feature path on 216 deterministic DSP renders. It covers modulation-rate detection, modulation-depth ordering, level separation, carrier-color invariance, false peaks on unmodulated noise, and invariance to CET/ASSR switches downstream of the feature tap.

The model, feature revision, DSP source, seed panel, analysis window, and acceptance thresholds were frozen in `manifest.json` before generating results. Run:

```sh
cargo run --locked --release --bin p03_feature_benchmark
```

The command writes `results/raw.csv` and `results/summary.json` and exits unsuccessfully when an acceptance threshold fails.
