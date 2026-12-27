# Reproduce the fixed input-drive contract controls

Scope: synthetic engineering verification only. No EEG, parameter fitting,
physical SPL claim, default-model change or promotion. The accepted protocol is
[P12_INPUT_DRIVE_CONTRACT_IMPLEMENTATION_PLAN.md](../../P12_INPUT_DRIVE_CONTRACT_IMPLEMENTATION_PLAN.md).

Use the existing P-12 Python environment (NumPy/SciPy) and pinned Rust toolchain.
The pinned private DSP dependency must already be accessible. No new dependencies.

```sh
python -m unittest discover -s tests/public_eeg_benchmarks -p test_input_drive_contract.py -v
cargo test --offline --locked --release --test input_drive_contract --test p04_dynamic
python -m tools.public_eeg_benchmarks.run_input_drive_contract verify
```

The committed output is `benchmarks/p12/input_drive_contract_v1/`. Raw audio,
32-channel envelopes, pooled inputs, excitation/inhibition and responses live
in `~/Library/Caches/nmm/p12_input_drive_contract_v1/{audio,model,replay}`.
Verification checks sealed code/protocol/artifacts, all waveform hashes, exact
replay, levels, independent pooling and drive statistics, seeds and budget.
It requires those local raw files. Do not overwrite the recorded experiment.
For a fresh run, use new, empty locations:

```sh
python -m tools.public_eeg_benchmarks.run_input_drive_contract run \
  --output benchmarks/p12/input_drive_contract_reproduction \
  --cache /tmp/nmm-input-drive-contract-reproduction
python -m tools.public_eeg_benchmarks.run_input_drive_contract verify \
  --output benchmarks/p12/input_drive_contract_reproduction \
  --cache /tmp/nmm-input-drive-contract-reproduction
```

The runner seals source hashes before simulation, builds the bridge, performs
preflight of all 46 conditions, then executes 460 ear simulations and repeats
the complete frontend/model run (920 total, hard cap 1000). Files must be finite,
unclipped, within 0.1 dB of the intended virtual level, and within the channel
input limit. Failures abort; there is no adaptive rescaling or parameter search.
The raw cache is about 550 MB, excluding compiler output.

The virtual flat profile assigns 80 dB to a 1 kHz tone at -20 dBFS RMS. Other
stimuli are constructed at the same calibrated RMS scale; actual band levels
are independently checked by Welch analysis. Noise carriers are fixed across
conditions. Neural streams are paired across conditions and distinct across
replicas and ears. Clean runs use replica address 0; noisy runs use 1–4.
Full output is 10 s, reporting window [1,9) s. Production diagnostic windows
are checked separately against the solver's guards [1000,9994) samples.

`capture_receipt.json` in `baselines/compatibility/p12_schema8_input_drive/`
records hashes of the pre-change source and three pre-change exports. It is
historical provenance, not a claim that today's source equals old source.
`capture_source.rs.txt` is the archived one-off capture program; it is not run
by the current build. The actual captured files are replayed in release, matching
their capture profile; CI runs this check explicitly. In both debug and release,
schema 8 and schema 9 are also compared on fresh evaluations in the same build.
DSP rendering has small profile-dependent floating-point differences, so an
export from one compiler profile is not assumed bit-identical in the other.
No replay tolerance or historical fixture was changed to conceal that difference.

Prior audit verification remains available independently:

```sh
python -m tools.public_eeg_benchmarks.run_lenaig_input_scale verify \
  --output benchmarks/p12/lenaig_input_scale_audit_v1
```

All archived numerical kernels and old P-12 artifacts remain unchanged.
