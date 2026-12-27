# P-05A — measurement acceptance

Status: implemented, 2026-09-21. Scientific scope and remaining P-05B/C work:
[P-05 plan](../../P05_RENDERED_AUDIO_ASSR_PLAN.md).

This benchmark validates a response analyzer against known synthetic responses.
It does not validate a human ASSR transfer or preset efficacy. Rendered fixtures
pass through calibrated gammatone and the P-15 FIR; their response is a known
linear fixture, not simulated or recorded human EEG.

## Run

```sh
cargo run --locked --release --bin p05_assr_benchmark
cargo test --locked --lib auditory::assr_analysis
cargo test --locked --test p05_assr
```

The frozen `manifest.json` defines thresholds, seeds, rates, trial counts and
rendered carrier/depth/level axes. Numerical thresholds were set before the first
run; the final manifest also spells out the unchanged rendered-fixture axes.
`results/summary.json` records the manifest and compiled source hashes;
`results/raw.json` contains every measured record, valid range and input hash.
Random seeds are held out from the unit fixtures. No threshold was tuned to the
acceptance results. Output paths are separate from earlier benchmarks.

Acceptance contains 10 analytic conditions (five rates, with/without trial
jitter), 100 independently seeded phase-null experiments, and 24 rendered
modulated/control pairs. Controls match the actual audio RMS; removing AM alone
would change it. The fixture clock is 1 kHz after auditory processing.

Results: maximum amplitude error about 0.0000294, phase error 0.0000478 rad,
trial-lag dispersion error 0.0386 ms, RMS matching error below 0.000001 dB.
All 24 rendered pairs passed. Six of 100 phase-null experiments rejected the
null at the nominal 5% threshold, within the frozen engineering limit (8/100).
The Wilson interval is included: 100 experiments do not establish an 8% bound
on the population false-positive rate. The mean null PPC was about 0.00377.
The complete release benchmark takes seconds, with a frozen 180 s budget.

## Use in the existing pipeline

```sh
cargo run --locked --release --bin neural_preset_optimizer -- evaluate \
  presets/isolation_normal_clean.json --goal isolation --brain-type normal \
  --duration 10 --replicates 1 --model-version candidate-v2 \
  --level-profile virtual-reference-v1 --assr-analysis \
  --export /tmp/p05-preset.json
cargo run --locked --release --bin neural_preset_optimizer -- replay-export /tmp/p05-preset.json
```

`--assr-analysis` is opt-in, supports single goal/brain evaluation and selects
schema 7. Without it, the candidate remains schema 6. Scores and model input
are unchanged. `analysis.rendered_assr_v1` contains 32 references per ear,
compared to the same combined output of the current cortical model; it is
labelled `legacy_model`, not a new candidate dynamic response or an ear-specific
EEG source. Carrier-channel references never mix ears.

The canonical adapter discards the first second of cortical simulation and
last 6 ms of the P-15 reference. Its clock starts at the configured auditory
warm-up offset; it does not subtract the FIR delay a second time. Each target
requires two nonoverlapping windows of at least four cycles and at least 0.5 s.
Consequently low rates and closely spaced components can be `too_short` or
`unresolved_frequencies`; increasing the duration does not change the fixed
minimum window's frequency resolution. The public API can choose longer windows
for close rates. Weak or absent components are explicit missing phase results.

The pipeline exports one realization's analysis. `--replicates` continues to
control score uncertainty; it does not create an ASSR ITPC experiment. Cross-trial
ITPC/PPC, evoked power and significance are null here, as is the absent matched
control. This deliberate boundary prevents deterministic repeats from appearing
to provide independent evidence. P-04/P-05B will supply new dynamic responses;
P-12/P-05C will supply synchronized EEG trials and empirical validation.

## Public analyzer contract

`auditory::assr_analysis::analyze_assr` accepts measured reference samples,
separate response samples, common sample rate/time origin, a common valid range,
trial identities/independence, carrier/ear/profile metadata and targets labelled
`audio_peak` or `protocol`. It never accepts preset/LFO metadata as a reference.
The caller is responsible for aligning clocks and excluding prior filter edges.
Samples, identifiers, timing markers and configuration are validated.

The estimator is periodic-Hann complex demodulation, with DC removal and coherent
peak-amplitude normalization. Total power is the mean squared trial coefficient
magnitude / 2. Evoked power is computed after rotating each trial's response by
its measured reference phase, and requires independent trials. These are model
or fixture units, not automatically microvolts. SNR compares the full valid-range
coefficient with up to eight neighbouring coefficients at offsets 3–6/T,
excluding other targets and their harmonics within 2/T; at least three neighbours
are required. A finite numerical floor bounds the reported SNR at 180 dB.

`time_plv` averages each trial's consistency across nonoverlapping demodulation
windows. It is descriptive window-phase consistency, not samplewise Hilbert PLV.
ITPC/PPC use separate, explicitly independent trials, with an additional exact
response-duplication guard. PPC can be negative and has a delete-one-trial
jackknife standard error. Phase-null p-values use deterministic uniform phase
surrogates and Bonferroni correction over declared reference/target comparisons.
The caller must include all comparisons in `family_comparisons`. Finite surrogate
resolution limits detection in large families. SNR gating is applied to the
whole analysis without silently dropping inconvenient trials. PPC corrects
finite-trial bias, not SNR confounding.

Mean phase yields lag modulo one period only. `trial_lag_circular_sd_ms` is the
circular spread of measured trial phase lags; it is not independent evidence of
neuronal timing jitter. Absolute latency and cycle jitter are supplied only when
explicit paired stimulus/response event markers are available for one target.
Their pairing must come from a known experimental clock, not peak matching chosen
to maximize synchrony. No biological latency is inferred from a frequency prior.

`attach_matched_control` checks timing, units, source, analysis settings, carrier,
ear and profile compatibility, and an explicit audio-level difference <=0.1 dB.
The experiment builder supplies the pair identity and actual RMS measurement;
the analyzer cannot infer a valid unmodulated counterpart to an arbitrary preset.
The delta compares measured total powers and is not a significance test.

Central binaural beats are explicitly outside the monaural-envelope scope.
Tests distinguish two steady tones in separate ears from acoustic beating when
two tones are physically mixed in one ear.

## Regression and runtime receipt

Final checks: `cargo test --locked --all-targets` — 1387 passed, 0 failed,
11 ignored; Python discovery — 64 passed; `cargo check --locked --all-targets`
and `git diff --check` passed. Release replay matched the pre-change schema 6
fixture (2874 numeric fields) and a new schema 7 export (9562 numeric fields).

`results/pipeline_runtime.json` records three release CLI evaluations per mode,
including startup and export, for the same 5-second preset and one realization.
Medians were about 0.972 s without the analyzer and 1.002 s with it (about 3.1%).
The score was exactly equal. This is one fixture's measured overhead, not a
bound for long recordings, many frequencies or independent-trial analyses.
