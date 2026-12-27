# P-12: fixed input-drive contract and engineering controls

Accepted scope (2026-09-23): document and verify the existing audio → cochlear
channels → neural drive mapping. No gain fitting, biological qualification,
EEG access, promotion, or change to the default Legacy model.

## Contract and compatibility

- Add `fixed_pressure_mean_v1`: RMS pressure reference 20 µPa; envelope reference
  sine peak at 85 dB; 32 ERB channels (50–8000 Hz); calibrated envelopes at 1 kHz;
  clip negative FIR values then equal mean, then gain*x/(1+x).
- Envelopes are dimensionless pressure amplitude ratios. Stimulus increment and
  OU noise are dimensionless sigmoid-argument quantities, not firing rates.
- Gain and OU settings remain owned by CandidateDynamicsSnapshot. Evidence is
  `engineering_prior_unvalidated`. No additional user-adjustable gain.
- Schema 9 requires a canonical contract snapshot and per-ear diagnostics:
  guarded interval/time origin, input and increment mean/peak/AC RMS,
  compression, negative FIR counts, actual solver-input BLAKE3.
- Absent revision explicitly selects historical schema 8. Schemas 2–8 replay
  without newly serialized fields. Capture three schema-8 exports before edits:
  Normal, Aging with parameter seed, asymmetric calibration with zero noise.
- Keep all previously sealed P-12 numerical code, protocols, tests and results
  unchanged. Integrate through a new module and unsealed pipeline/export files.

## Bounded full-path benchmark

46 conditions: silence, and tone 1 kHz / bandlimited white / bandlimited pink
(200–6000 Hz), each at virtual 40/60/80 dB, with unmodulated or sinusoidal AM
(40/80 Hz, depth 0.25/1). Same carrier realization across conditions.

10 s at 48 kHz; report interval [1,9) s. Normal median parameters, arousal 0.5.
One flat virtual profile: 80 dB at -20 dBFS RMS, 1 kHz. Stimulus RMS is adjusted
only during construction; never normalize channel input or model output.
Root seed 2026092301, paired conditions, independent ear/replica noise streams.
Each condition: clean + four noisy bilateral runs, then complete replay:
46*2*5*2 = 920 ear simulations, hard cap 1000.

Validate every stimulus before any simulation: finite/unclipped, virtual level
within 0.1 dB, channel input within existing drive limit. Abort on failure.
Seal protocol and code hashes before execution. Store raw traces in a separate
local cache; reports/seals in `benchmarks/p12/input_drive_contract_v1/`.
Use the public production front-end and contract wrapper. Independently
recompute diagnostics from saved channel/pooled traces in Python; compare all
replay traces. Report input range, compression, 40/80 Hz amplitudes. Neither
monotonicity, a 40 Hz peak, nor NMM superiority is an acceptance criterion.

## Acceptance and validation

- Exact schema-8/9 response vectors, input/response hashes, seeds and score.
- Unit/peak-vs-RMS/pooling/compression, zero noise, all brain/seed snapshots.
- Invalid channels/rates/config, unknown/missing/tampered export rejection.
- Historical fixture replay, new roundtrip, independent diagnostic checks.
- Budget/seed/level/complete replay and artifact tamper checks.
- Full Rust and public EEG Python suites, cargo check --all-targets, prior
  Lenaig input-scale seal verification. Update API/register/CI and reproduction
  plus plain-language interpretation. Engineering acceptance does not mean
  agreement with human EEG or a validated acoustic calibration.
