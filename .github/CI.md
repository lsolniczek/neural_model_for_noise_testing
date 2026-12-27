# P-01 continuous integration

The NMM workflow has two independent checks:

- `python-and-baseline` is public and runs for every push and pull request. It
  discovers the complete Python test tree and verifies the integrity of the
  frozen Stage 1 artifact. Public EEG plumbing tests use a checked-in snapshot
  of the deterministic ASSR bridge, so they do not need access to the private
  DSP repository.
- `rust-canonical` runs on the canonical macOS ARM64 environment. It resolves
  the lockfile, tests all Rust targets, checks the snapshot against the live
  ASSR bridge, and explicitly exercises export replay.

The Rust job fetches `noise_generator_core` from the exact Git revision in
`Cargo.lock`. It never follows a branch or a mutable tag.

## Configure private DSP access

1. Generate a dedicated SSH key pair for CI. Do not reuse a developer key.
2. In `lsolniczek/noise_generator_dsp`, add the public key under
   **Settings → Deploy keys**. Leave **Allow write access** disabled.
3. In the NMM repository, add the private key as an Actions secret named
   `DSP_DEPLOY_KEY`.
4. Run the workflow manually once and confirm that `Resolve the locked
   dependency graph` fetches the pinned DSP commit.

The workflow fails before Cargo runs when the secret is missing. Pull requests
from forks do not receive repository secrets, so they run the public Python and
artifact checks while skipping `rust-canonical`. Pushes and same-repository
pull requests must run both jobs.

For branch protection, require `Python tests and historical baseline` and
`Rust canonical (macOS ARM64)` on branches where changes are merged from the
same repository. Never replace the pull-request workflow with
`pull_request_target`, because that would expose a privileged context to code
from the pull request.
## P-12 source-reader checks

The public Python job installs the pinned numpy/scipy/h5py/MNE/matplotlib versions in
`tools/public_eeg_benchmarks/requirements-assr2.txt` (which includes the P-12 requirements).
Tests use synthetic SET/FDT and 24-bit BDF files and do not download human EEG.
ASSR2 QC tests require these dependencies, rather than silently skipping when MNE
is absent. They check artifact timing, source failures, unchanged measurement
samples, block/person weights, threshold variants and frozen-input integrity.
The ASSR2 validation-design suite also checks affine identifiability, model-recovery
ties, blinded review sampling, inclusion weights, incomplete/uncertain human
ratings, and protection of frozen artifacts. These tests use synthetic data;
independent expert ratings remain a separate, required scientific step.
The exploratory-screen suite checks the shared PSD estimator against SciPy
and the existing EEG estimator, averaging power before logarithms, linear-filter
responses, person/rate separation, train-only fitting and variant selection,
recovery of known synthetic shapes, ties, trace hashes and output protection.
The auto-discovered `p12_exploratory_bridge` binary adds three Rust tests for
RMS matching, bounded stimulus domains and independent reproducible seeds.
Its offline report and exact replay are recorded in
`benchmarks/p12/exploratory_screen_v1/verification.json`; recovery percentages
refer to simulated experiments, not human predictive accuracy.
The KV2TM suite adds synthetic CSV/gzip/TAR readers and resumable hash-pinned
downloads, three synchronization markers before each 60-trial block, separate
EEG/log clock checks, coherent FFT and author-SNR oracles, whole-trial QC,
the six-trial inclusion threshold, person/depth separation, nonnegative readout,
recovery ties and protection of earlier experiments. No human EEG is downloaded
by CI. `p12_kv2tm_bridge` adds three Rust tests for seed separation, virtual
level calibration and bounded protocol validation. The real three-person pilot,
frozen predictions and reproducibility checks live in
`benchmarks/p12/kv2tm_pilot_v1/`; this is development evidence, not promotion.
The separate KV2TM marker-repair suite checks independent clock references,
unique synchronization assignments, missing stimulus rejection and unchanged
trial labels, QC and spectral coefficients across both extractor versions.
Its 13 tests include an extraction integration fixture; no original sealed
reader is modified. The offline repair additionally tests 24 synchronization
deletions and 480 stimulus/mixed deletions on the four complete S3 blocks,
with each tested block excluded from its clock reference. Results are kept in
`benchmarks/p12/kv2tm_marker_repair_v1/` alongside the preserved v1 report.
The Rust job includes `tests/p12_bridge.rs`,
which renders the reconstructed stimulus twice and checks deterministic P-04/
P-05 outputs. Actual ds005048 evidence is the versioned offline report in
`benchmarks/p12/results/`; passing CI alone does not validate a biological model.

The rich-stimulus screen adds 17 Python tests for tone/noise RMS and spectra,
carrier independence, coherent averaging, filter transfer functions,
person/rate exclusion, fixed development predictors during confirmation,
all-source gates, ties, damaged traces, complete extraction and output protection.
Two tests in `p12_rich_stimulus_bridge` check neural seed addresses and bounded
protocol rejection. Standard Python discovery and Rust all-targets already
include these tests. The offline protocol is `P12_RICH_STIMULUS_SCREEN_PLAN.md`;
its 650 simulations plus 650 full replay are separate from CI. Results in
`benchmarks/p12/rich_stimulus_screen_v1/` qualify an engineering panel only;
the corresponding human EEG source remains unqualified.

The Lenaig2026 source qualification adds 27 Python tests for bounded HTTP
ranges, source identity, damaged cache, archive paths, explicit qualification
gates, pinned author files, WAV diagnostics and research-reference integrity.
These run offline with synthetic inputs through standard test discovery;
they do not download EEG or audio. The 247-test Python suite passed locally.
Real archive-header inspection additionally needs the optional pinned
`tools/public_eeg_benchmarks/requirements-source-inspection.txt` (`rarfile==4.2`).
That parser is imported lazily by the inspection command, not needed by CI.
No Rust source changed in this step, so the canonical Rust job is unchanged.

`benchmarks/p12/lenaig_audio_qualification_v1/` contains the offline report
and verification, chained to the preserved archive inspection and earlier
experiments. The verifier reparses saved headers and recalculates all four
WAV audits without network access. Reproduction is documented in
`benchmarks/p12/LENAIG_QUALIFICATION_REPRODUCTION.md`.
File availability passed; the exact model comparison remains unqualified
pending playback mapping/calibration and a frozen shared measurement protocol.
Tests passing does not establish acoustic calibration or biological validity.

The subsequent Lenaig calibration sensitivity stage adds 17 Python tests
and three tests in the automatically discovered `p12_lenaig_sensitivity_bridge`
binary. They cover exact PCM/stereo preservation, bounded virtual profiles,
paired neural seeds, reference-predictor isolation, person/carrier exclusion,
coherent replica averaging followed by mean ear power, single-rate filter
equivalence, complete recovery gates and unchanged source/output protection.
At that stage the full Python suite had 264 passing tests. No production model or
dependency file changed in this stage; only the new bridge is added to Rust.

CI does not run the real-audio sensitivity experiment. Its separate offline
result is `benchmarks/p12/lenaig_calibration_sensitivity_v1/`: 648 neural
simulations plus 648 replay, 720 identical traces, and re-extraction of
features/recovery decisions. Reproduction commands are in
`benchmarks/p12/LENAIG_CALIBRATION_SENSITIVITY_REPRODUCTION.md`.
None of the nine profiles passed both recovery gates in either analysis mode.
The physical playback calibration remains unqualified; no human EEG is opened.

The Lenaig readout audit adds 22 Python tests (286 in the suite at that stage).
They cover the WC Jacobian against finite differences, RK4 discretization
against independent ZOH, state timing and superposition, static compression,
two-harmonic amplitude/phase, signed noise correction against pairwise
replica cross-products, both-frequency carrier/person exclusion, paired noise
draws and correlation, ties, complete gates and cache/result protection.
Production Rust and dependencies are unchanged; this stage runs no neural
simulator and opens no new human EEG.

The separate offline result is `benchmarks/p12/lenaig_readout_audit_v1/`.
It reuses the previous trace cache, verifies 720 archived replay pairs and
271 protected artifacts, and reproduces all features and model comparisons.
Neither 40 Hz nor 40+80 Hz passed the recovery gates in any of the nine
profiles. Reproduction commands are in
`benchmarks/p12/LENAIG_READOUT_AUDIT_REPRODUCTION.md`. Tests establish code
behavior and reproducibility; the physical source remains unqualified.

The subsequent Lenaig input-scale audit adds 20 Python tests (306 total).
These check pressure/RMS/peak conventions, +10 dB and log-frequency gains,
Welch levels and out-of-band energy, complex gammatone filtering against a
direct recurrence and centre-tone amplitude, polyphase FIR against full
convolution, time alignment, channel averaging/clipping, phase cancellation,
compression and window bounds, input corruption and complete source grids.

The offline result `benchmarks/p12/lenaig_input_scale_audit_v1/` reconstructs
the complete auditory frontend independently in SciPy. All 72 archived Rust
inputs agree within prespecified tolerances; 48 profile-scale checks pass.
It protects 279 earlier artifacts and verifies the previous 720 replay pairs.
No Rust or dependency changes, neural simulations or human EEG are involved.
`benchmarks/p12/LENAIG_INPUT_SCALE_REPRODUCTION.md` documents reproduction.
Numeric agreement does not validate the physiological pressure-to-drive
mapping; the input contract is diagnostic and the source remains unqualified.

The fixed input-drive contract adds 9 Python tests (315 total across public EEG,
calibration and compatibility). They verify the 46-condition/920-simulation
budget, reproducible carrier construction and level range, band limits,
diagnostics and guard windows, exact-frequency amplitude measurement, trace
integrity and refusal to overwrite experiments. No EEG cache is required.

Rust tests in `tests/input_drive_contract.rs` cover units, ordered complete
channels, pooling/compression, actual solver-input hashes, guard alignment,
all brain/parameter-seed/noise combinations, schema 8/9 numerical identity,
required export diagnostics, unknown/tampered metadata and replay. CI now
explicitly checks every Rust target and runs these integration tests in release
as well as the normal complete debug suite. The pre-change schema-8 fixtures
were captured in release and must be replayed in that profile. Small existing
DSP rendering differences across build profiles must not be hidden by looser
replay tolerances. See `benchmarks/p12/INPUT_DRIVE_CONTRACT_VALIDATION.md`.

The local full experiment is intentionally separate from routine CI:
`python -m tools.public_eeg_benchmarks.run_input_drive_contract verify` checks
the committed seals and local 535 MB trace cache. It verifies all 1472 replay
trace pairs and independently recomputes 460 ear diagnostics. The experiment
is an engineering control and cannot promote the model or release EEG holdout.

The offline level-growth preflight adds 13 Python tests. Twelve verify the
measurement, shape comparison, 1% stopping rule, stimulus construction,
budget reservations and artifact integrity. One invokes the actual bridge
on four invalid requests; all fail before neural simulation. The public
Python job skips that last test when the binary is unavailable. The canonical
macOS job explicitly builds the release bridge and runs all 13 tests.
Neither job runs the 866-trajectory experiment or downloads EEG.

`python -m tools.public_eeg_benchmarks.run_level_growth verify` independently
recomputes the saved experiment from its local raw cache, including the
comparison of offline gain=4 with the production input contract. See
`benchmarks/p12/LEVEL_GROWTH_PREFLIGHT_REPRODUCTION.md`. The bridge changes
only offline parameters; no production defaults or historical artifacts
are rewritten. A positive shape test is not physiological validation.

The KV2TM gain screen adds 13 Python tests for the 35/40 Hz FFT readout,
paired held-depth validation, train-only variant/scale selection, compression
before ear combination, linear dynamics, budget integrity and decision rules.
One test invokes the real release bridge on five invalid requests; these
execute zero neural trajectories. The public Python job can skip that test
without a binary; the canonical macOS job builds the bridge and runs all 13.
The 594-trajectory experiment stays outside CI and uses frozen synthetic
model inputs, without reading EEG. Its `run_kv2tm_gain_screen verify` command
checks 891 replay trace pairs, 33 historical gain=4 outputs and recomputes
the full analysis without simulation. See
`benchmarks/p12/KV2TM_GAIN_SCREEN_REPRODUCTION.md`.

The paired-burst screen adds 19 Python tests for active-burst level and
timing, isolated/conditional readout, linear superposition, warmup controls,
compression before subtraction, held-gap fitting, frozen confirmation,
decision rules and budget integrity. One test invokes the real release
bridge on 13 invalid requests; all are rejected before neural simulation.
The public Python job skips that test if the binary is unavailable; the
canonical macOS job builds it and runs all 19. Neither job runs the full
experiment or reads EEG.

The recorded experiment stopped after 80 trajectories because development
failed its predefined scientific gate. The separate
`python -m tools.public_eeg_benchmarks.run_paired_burst verify` command checks
201 identical replay trace pairs, 11 production-contract comparisons,
stimulus construction and the full saved analysis without new trajectories.
See `benchmarks/p12/PAIRED_BURST_REPRODUCTION.md`. A successful engineering
check does not change the negative scientific decision or promote the model.
