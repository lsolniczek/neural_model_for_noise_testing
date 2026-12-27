# Input-drive contract validation (2026-09-23)

Environment: macOS ARM64, pinned Rust 1.94.1 and locked DSP revision
81b51fad005bb6522cbbf42ef08ca4a3c6c9ab06. Python uses the existing P-12
NumPy/SciPy environment. No dependency or frozen numerical-kernel changes.

## Completed experiment

`python -m tools.public_eeg_benchmarks.run_input_drive_contract run` includes
independent verification after writing results. Outcome:

- 46 prespecified conditions, 460 ear simulations plus 460 full replays;
  920 total, below the fixed hard cap of 1000.
- All 1472 pairs of channel, pooled-input, E/I-state and response traces are
  sample-identical. All 460 per-ear diagnostic records independently agree.
- Independent pooled-input reconstruction has maximum absolute error 0.
- Maximum virtual-level deviation 0.01095586898 dB (limit 0.1 dB).
- Input peak up to 0.1419377814; maximum fractional compression 0.1242955472
  in the reporting window [1,9) s, for pink noise at virtual 80 dB,
  40 Hz modulation, depth 1. This is descriptive, not a fitted target.
- Model and full replay take 19.80 and 27.05 seconds, respectively, on this
  host during other tests. Compilation and verification are additional.
- The pre-execution seal covers 22 current implementation/test/fixture files
  and protects 341 older source and artifact files. Raw cache is 535 MB.

See [summary](input_drive_contract_v1/summary.json),
[interpretation](input_drive_contract_v1/INTERPRETATION.md) and
[reproduction](INPUT_DRIVE_CONTRACT_REPRODUCTION.md).

## Targeted and historical checks

- `cargo test --offline --locked --all-targets`: **1420 passed**,
  11 existing tests ignored, zero failures (canonical debug profile).
- `cargo check --offline --locked --all-targets`: passed.
- `cargo test --offline --locked --release --test input_drive_contract --test p04_dynamic`:
  9 passed. Includes exact replay of all three pre-change schema-8 fixtures,
  schema-8/9 sample/score identity, all brain/parameter-seed/noise combinations,
  required/unknown/altered export fields and invalid channel input.
- Python unittest discovery: public EEG 268, calibration 27, compatibility 20;
  **315 passed**, including 9 new tests.
- Prior `run_lenaig_input_scale verify`: 279 older artifacts unchanged,
  720 archived replay trace pairs verified, 72 independently reconstructed
  Rust inputs and 48 profile-scale checks passed. No new EEG was analyzed.
- Comparing source hashes with the pre-integration capture shows only six
  existing Rust files changed: lib, main, pipeline, signature, export and
  disturbance configuration construction. Numerical kernels remain unchanged.

## Build-profile limitation found during validation

The optional complete **release** suite stops at three older frozen fixtures:
`disturb_canonical_golden_snapshot_reference_case`,
`disturb_legacy_ablated_golden_snapshot_reference_case`, and
`checked_in_schema_five_block_average_fixture_still_replays`.
The differences are roughly 1e-9 in centroids/acoustic levels, with smaller
score differences. All three pass in the canonical debug configuration.
The pre-change schema-8 fixtures show the inverse issue when replayed in debug,
because they were captured in release. Thus exact replay is tested within the
same build profile. No thresholds or historical numerical values were changed.
CI explicitly runs the new release compatibility tests as well as the complete
canonical suite. Cross-profile bit identity is not claimed by this change.

Engineering acceptance does not validate the physiological mapping, measured
SPL, human EEG prediction, or NMM superiority. Gains and priors remain unchanged.
