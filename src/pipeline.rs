use crate::input_drive::{self, InputDriveRevision, InputDriveDiagnostics};
use crate::model_signature::INPUT_DRIVE_MODEL_SIGNATURE_SCHEMA_VERSION;
use crate::neural::candidate_dynamics::{self, CandidateDynamicsConfig, CandidateDynamicResponse};
use crate::model_signature::DYNAMIC_CANDIDATE_MODEL_SIGNATURE_SCHEMA_VERSION;
use crate::auditory::assr_analysis::{
    self, AssrAnalysis, AssrAnalysisConfig, AssrInput, AssrTarget, AssrTrial,
    ResponseSource, TargetOrigin,
};
use crate::model_signature::ASSR_ANALYSIS_MODEL_SIGNATURE_SCHEMA_VERSION;
use crate::acoustic_score::{
    extract_features_v1, extract_score_result_v1, AcousticScoreResult, RenderedStereoAudio,
};
/// Simulation pipeline: Engine → Auditory → Neural → Score.
///
/// Wires together the noise engine, cochlear filterbank, and neural models
/// into a single evaluation function that the optimizer calls.
use crate::auditory::{
    apply_rir, diagnostics_for_modulation, estimate_arousal, extract_candidate_auditory_features,
    extract_candidate_stimulus_features_v1, generate_rir, generate_rir_seeded,
    legacy_block_average, route_candidate_modulation_v1, ArousalModel, ArousalSource,
    AssrDiagnostics, AssrModulationSummary, AssrTransfer, AuditoryDecimationRevision,
    ButterworthCrossover, CandidateAuditoryFeatureRevision, CandidateAuditoryFeatures,
    CandidateModulationRoutingV1, CandidateStimulusFeaturesV1, CochlearChannelInput,
    EnvironmentParams, GammatoneFilterbank, LevelFeatureView, PhysiologicalThalamicGate,
    ThalamicGate,
};
use crate::brain_type::BrainType;
use crate::level_calibration::{
    amplitude_to_dbfs, calibrated_band_rms, rms, CalibrationKind, LevelCalibrationProfile,
    LevelDiagnostics, LevelStatus, StereoBandValues, StereoLevelValue, CANDIDATE_DRIVE_ABS_LIMIT,
    FHN_EEG_GAIN_FIR_V1, FHN_EEG_GAIN_V1, FHN_INPUT_ABS_LIMIT, MODEL_REFERENCE_LEVEL_DB_SPL,
};
use crate::model_signature::{
    AuditoryDecimationSnapshot, AuditoryFeatureFlags, CandidateFeatureAnalysisSnapshot,
    EnvironmentRenderRevision, ModelSignature, ModelVersion, NeuralFeatureFlags, NormalizationMode,
    NumericParamsSnapshot, PipelineVariant, RendererRevision, ReproducibilitySeeds, ScoringProfile,
    ANTIALIAS_DECIMATION_MODEL_SIGNATURE_SCHEMA_VERSION, CALIBRATED_MODEL_SIGNATURE_SCHEMA_VERSION,
    COCHLEAR_MODULATION_MODEL_SIGNATURE_SCHEMA_VERSION, DSP_SOURCE_REVISION,
    LEGACY_MODEL_SIGNATURE_SCHEMA_VERSION, MODEL_SIGNATURE_SCHEMA_VERSION,
};
use crate::movement::MovementController;
use crate::neural::{
    aperiodic, simulate_bilateral_with_seed_plan, simulate_candidate_v2, BilateralResult,
    CandidateCorticalResponse, CorticalAmplitudeMode, FastInhibParams, FhnModel, FhnResult,
    PerformanceVector, SpectralParameterization,
};
use crate::preset::Preset;
use crate::reproducibility::{
    EvaluationSeedPlan, SeedPolicy, NORMAL_TRANSFORM_REVISION, RNG_ALGORITHM_REVISION,
    SEED_DERIVATION_REVISION,
};
use crate::scoring::{Goal, GoalKind};
use noise_generator_core::NoiseEngine;
use serde::{Deserialize, Serialize};

use rustfft::{num_complex::Complex, FftPlanner};

pub(crate) const SAMPLE_RATE: u32 = 48_000;
/// Decimation factor: 48 kHz → 1 kHz for neural models.
pub(crate) const DECIMATION_FACTOR: usize = 48;
/// Neural model sample rate after decimation.
pub(crate) const NEURAL_SR: f64 = SAMPLE_RATE as f64 / DECIMATION_FACTOR as f64;
/// Default neural-analysis warm-up discard window (seconds).
pub(crate) const DEFAULT_WARMUP_DISCARD_SECS: f32 = 2.0;
const DIAGNOSTIC_PSD_MIN_HZ: f64 = 2.0;
const DIAGNOSTIC_PSD_MAX_HZ: f64 = 40.0;
const AROUSAL_SWEEP_GRID: [f64; 5] = [0.0, 0.25, 0.5, 0.75, 1.0];

/// Validate that the rendered duration leaves a non-empty analysis window
/// after the neural warm-up discard.
pub(crate) fn validate_analysis_window(
    duration_secs: f32,
    warmup_discard_secs: f32,
) -> Result<f32, String> {
    if !duration_secs.is_finite() || duration_secs <= 0.0 {
        return Err(format!(
            "duration must be a positive finite value; got {duration_secs:.3}s"
        ));
    }
    if !warmup_discard_secs.is_finite() || warmup_discard_secs < 0.0 {
        return Err(format!(
            "warm-up discard must be a non-negative finite value; got {warmup_discard_secs:.3}s"
        ));
    }

    let analysis_secs = duration_secs - warmup_discard_secs;
    if analysis_secs <= 0.0 {
        return Err(format!(
            "duration {duration_secs:.3}s must exceed warm-up discard {warmup_discard_secs:.3}s"
        ));
    }

    Ok(analysis_secs)
}

/// Historical block-average decimator retained for LegacyV1 and schema 2–5.
/// CandidateV2 schema 6 uses the versioned FIR in `auditory::decimation`.
pub(crate) fn decimate(signal: &[f64], factor: usize) -> Vec<f64> {
    legacy_block_average(signal, factor)
}

/// Deinterleave stereo buffer into separate L/R channels.
pub(crate) fn deinterleave(interleaved: &[f32]) -> (Vec<f32>, Vec<f32>) {
    let num_frames = interleaved.len() / 2;
    let mut left = Vec::with_capacity(num_frames);
    let mut right = Vec::with_capacity(num_frames);
    for i in 0..num_frames {
        left.push(interleaved[i * 2]);
        right.push(interleaved[i * 2 + 1]);
    }
    (left, right)
}

#[derive(Debug, Clone)]
pub struct SimulationConfig {
    /// Duration of audio to render per evaluation (seconds).
    pub duration_secs: f32,
    /// Selects whether NMM adds its historical synthetic RIR after DSP.
    pub environment_render_revision: EnvironmentRenderRevision,
    /// Initial seconds of neural output to discard before analysis.
    /// Allows differential-equation models to settle past startup transients.
    pub warmup_discard_secs: f32,
    /// Brain type profile for neural models.
    pub brain_type: BrainType,
    /// Enable ASSR transfer function between cochlea and cortex.
    pub assr_enabled: bool,
    /// Enable thalamic gate (arousal-dependent filtering).
    pub thalamic_gate_enabled: bool,
    /// Enable neural habituation (synaptic depression over time).
    /// Per Moran et al. (2011): sustained activity depresses connectivity.
    pub habituation_enabled: bool,
    /// Enable stochastic JR (noise breaks alpha attractor).
    /// Per Ableidinger et al. (2017): enables theta/delta production.
    pub stochastic_jr_enabled: bool,
    /// Enable Cortical Envelope Tracking (Priority 13).
    ///
    /// When true: (1) splits each band into a slow ≤10 Hz path and a fast
    /// >10 Hz path via the complementary crossover; (2) bypasses ASSR on
    /// the slow path so 1–8 Hz envelope modulations reach JR undamped;
    /// (3) enables the slow GABA_B inhibitory population in JR so the
    /// circuit can phase-lock to envelope rhythms; (4) computes envelope-
    /// phase PLV against the slow drive in addition to carrier PLV.
    /// Default false → bitwise regression-safe with all existing presets.
    pub cet_enabled: bool,
    /// Enable the physiological thalamic gate (Priority 9).
    ///
    /// When true, replaces the linear arousal → band_offset heuristic
    /// (`thalamic_gate_enabled`) with a single-compartment Hodgkin-Huxley
    /// TC cell whose K⁺ leak conductance (g_KL) is the master arousal knob.
    /// Burst↔tonic mode switching is driven by ion-channel dynamics
    /// (T-type Ca²⁺, Bazhenov 2002 / Paul 2016 / Destexhe 1996), producing
    /// a sigmoidal shift-vs-arousal shape rather than a linear ramp.
    ///
    /// Takes precedence over `thalamic_gate_enabled` when both are set:
    /// only one gate is applied per evaluation. Default false → bitwise
    /// regression-safe; the heuristic gate path is unchanged when this
    /// flag is off.
    pub physiological_thalamic_gate_enabled: bool,
    /// Enable Phase 0 acoustic-scoring scaffolding.
    ///
    /// This flag is intentionally inert in Phase 0 so the evaluation path
    /// stays bit-identical while later phases wire in acoustic analysis.
    pub acoustic_scoring_enabled: bool,
    /// Enable Phase 5 acoustic/NMM score fusion.
    ///
    /// Requires `acoustic_scoring_enabled=true`. In the first rollout pass
    /// this only affects Shield and Isolation scoring. All other goals keep
    /// the exact legacy NMM score path even when this flag is set.
    pub acoustic_score_fusion_enabled: bool,
    /// Enable Priority 28 Phase 2 ε-constrained optimization.
    ///
    /// This is a **scoring-path semantics flag**, not a pipeline-side
    /// computation flag. The pipeline still produces the standard
    /// `SimulationResult` and the legacy `score` field; the optimizer's
    /// constrained comparator is the consumer.
    ///
    /// Invariants enforced by `evaluate_preset_detailed`:
    ///   1. `acoustic_constraints_enabled = true` requires
    ///      `acoustic_scoring_enabled = true` (the comfort-violation
    ///      function in `Goal::comfort_violation` reads
    ///      `AcousticFeatureVector` fields, which are populated only when
    ///      acoustic scoring is enabled).
    ///   2. `acoustic_constraints_enabled = true` is incompatible with
    ///      `acoustic_score_fusion_enabled = true` because the latter
    ///      adds comfort terms to the score, while the former treats
    ///      comfort as a separate constraint dimension. Combining the
    ///      two double-counts comfort.
    ///
    /// Default `false` → legacy weighted-sum behaviour is preserved.
    pub acoustic_constraints_enabled: bool,
    /// Explicit model version for reproducible scientific baselines.
    pub model_version: ModelVersion,
    /// Active scalar scoring profile for this run.
    pub scoring_profile: ScoringProfile,
    /// Versioned policy controlling every stochastic consumer in an evaluation.
    pub seed_policy: SeedPolicy,
    /// Explicit arousal model for this run.
    pub arousal_model: ArousalModel,
    /// Fixed arousal value used when `arousal_model=fixed`.
    pub fixed_arousal: Option<f64>,
    /// Required for CandidateV2; absent for every legacy evaluation.
    pub level_calibration_profile: Option<LevelCalibrationProfile>,
    /// Selects the score-inert CandidateV2 auditory diagnostic contract.
    pub candidate_auditory_feature_revision: CandidateAuditoryFeatureRevision,
    /// Versioned conversion of auditory envelopes from 48 kHz to 1 kHz.
    pub candidate_decimation_revision: AuditoryDecimationRevision,
    /// Opt-in P-05A diagnostics; requires the P-15 candidate front-end.
    pub assr_analysis_enabled: bool,
    /// P-04 dynamics for new Candidate runs; None preserves historical schema 4–7.
    pub candidate_dynamics: Option<CandidateDynamicsConfig>,
    /// Fixed engineering input contract; None replays historical schema 8.
    pub candidate_input_drive_revision: Option<InputDriveRevision>,

    // ── Priority 18 — Theta-Alpha Coexistence parameters ───────────────
    //
    // Three parameters previously hardcoded inside `evaluate_preset_detailed`.
    // Promoted to `SimulationConfig` so they can be tuned per-run via CLI
    // without recompilation. Defaults match the historical hardcoded values
    // exactly, so legacy callers (those that build `SimulationConfig` via
    // `..Default::default()`) get bit-identical behaviour.
    /// Priority 18a — Stochastic noise σ on JR input drive `p`.
    ///
    /// Per Ableidinger, Buckwar & Hinterleitner (2017), noise on the
    /// JR system can drive transitions between the alpha attractor
    /// (~10 Hz limit cycle) and lower-frequency basins (theta/delta).
    /// Their preferred placement is on the velocity state variables
    /// (their σ₃, σ₄, σ₅), but our existing implementation places noise
    /// on the input drive `p` — a different stochastic model that still
    /// modulates basin escape, just less directly.
    ///
    /// Default 15.0 mirrors the pre-Priority-18 hardcoded constant.
    /// Useful range: 50–300 for breaking single-attractor lock on
    /// relaxation-family goals (Priority 18a Phase 1 sweep). Only takes
    /// effect when `stochastic_jr_enabled = true`; otherwise σ is forced
    /// to 0 so the model is fully deterministic.
    ///
    /// **Numerical stability note** (Ableidinger 2017 Fig. 9):
    /// Euler-Maruyama produces spurious bifurcations at σ ≈ 1000 with
    /// dt ∈ {1e-3, 2e-3, 5e-3}. Our RK4 integrator at dt = 1 ms is
    /// adequate for σ ≤ 200; values much larger should be validated
    /// case-by-case before production use.
    pub jr_stochastic_sigma: f64,

    /// Priority 18b — Slow inhibitory population decay rate `b_slow` (1/s)
    /// for the CET parallel slow-GABA loop in JR.
    ///
    /// Per Ursino, Cona & Zavaglia (2010): a second inhibitory population
    /// with a different time constant produces simultaneous multi-band
    /// rhythms in a single column. At the pre-Priority-18 default of
    /// 5.0 (τ = 200 ms), the slow population resonates near 0.8 Hz —
    /// effectively a DC offset, not a theta oscillator. Increasing to
    /// 25.0 (τ = 40 ms) places the resonance in the theta band (5–8 Hz)
    /// and produces a more balanced theta/alpha ratio.
    ///
    /// Default 5.0 preserves legacy behaviour. Only takes effect when
    /// `cet_enabled = true`; otherwise forced to 0.0.
    pub cet_b_slow_rate: f64,

    /// Priority 18b — Slow inhibitory population synaptic gain `B_slow` (mV)
    /// for the CET parallel slow-GABA loop in JR.
    ///
    /// Per Wendling et al. (2002): the gain on the slow inhibitory
    /// synapse controls whether the column produces alpha (B ≈ 45 in
    /// their paper's scale), sporadic spikes (B ≈ 38), or gamma (B ≈ 8).
    /// Our parameterisation uses a smaller absolute gain because the
    /// slow population is additive on top of the standard Wendling-JR
    /// fast inhibition; recommended range when retuning for theta is
    /// 12–20 mV.
    ///
    /// Default 10.0 preserves legacy behaviour. Only takes effect when
    /// `cet_enabled = true`; otherwise forced to 0.0.
    pub cet_b_slow_gain: f64,
}

impl Default for SimulationConfig {
    fn default() -> Self {
        SimulationConfig {
            duration_secs: 12.0,
            environment_render_revision: EnvironmentRenderRevision::DspOnlyV2,
            warmup_discard_secs: DEFAULT_WARMUP_DISCARD_SECS,
            brain_type: BrainType::Normal,
            assr_enabled: true,
            thalamic_gate_enabled: true,
            habituation_enabled: true,
            stochastic_jr_enabled: true,
            cet_enabled: true,
            physiological_thalamic_gate_enabled: false,
            acoustic_scoring_enabled: false,
            acoustic_score_fusion_enabled: false,
            acoustic_constraints_enabled: false,
            model_version: ModelVersion::LegacyV1,
            scoring_profile: ScoringProfile::LegacyV1,
            seed_policy: SeedPolicy::LegacyFixedV1,
            arousal_model: ArousalModel::LegacyHeuristic,
            fixed_arousal: None,
            level_calibration_profile: None,
            candidate_auditory_feature_revision:
                CandidateAuditoryFeatureRevision::CochlearModulationV1,
            candidate_decimation_revision: AuditoryDecimationRevision::LinearPhaseFirV1,
            assr_analysis_enabled: false,
            candidate_dynamics: Some(CandidateDynamicsConfig::default()),
            candidate_input_drive_revision: Some(InputDriveRevision::FixedPressureMeanV1),
            jr_stochastic_sigma: 15.0,
            cet_b_slow_rate: 5.0,
            cet_b_slow_gain: 10.0,
        }
    }
}

impl SimulationConfig {
    pub fn dynamic_candidate(&self) -> bool {
        self.model_version == ModelVersion::CandidateV2 && self.candidate_dynamics.is_some()
    }
    fn candidate_fhn_eeg_gain(&self) -> f64 {
        if self.dynamic_candidate() {
            return candidate_dynamics::FHN_READOUT_GAIN;
        }
        match self.candidate_decimation_revision {
            AuditoryDecimationRevision::BlockAverageV0 => FHN_EEG_GAIN_V1,
            AuditoryDecimationRevision::LinearPhaseFirV1 => FHN_EEG_GAIN_FIR_V1,
        }
    }

    pub fn model_signature(&self) -> ModelSignature {
        let (schema_version, renderer_revision, revisions, seeds, legacy_fixed_rng) =
            match self.seed_policy {
                SeedPolicy::LegacyFixedV1 => (
                    LEGACY_MODEL_SIGNATURE_SCHEMA_VERSION,
                    RendererRevision::DspBrownHfV2BinauralBeatV1,
                    (None, None, None, None, None, None),
                    ReproducibilitySeeds::default(),
                    true,
                ),
                SeedPolicy::DomainSeparatedV1 {
                    run_seed,
                    panel,
                    replicate_index,
                } => (
                    MODEL_SIGNATURE_SCHEMA_VERSION,
                    RendererRevision::DspBrownHfV2BinauralBeatV1SeededV1,
                    (
                        Some(SEED_DERIVATION_REVISION.to_string()),
                        Some(RNG_ALGORITHM_REVISION.to_string()),
                        Some(RNG_ALGORITHM_REVISION.to_string()),
                        Some(RNG_ALGORITHM_REVISION.to_string()),
                        Some(NORMAL_TRANSFORM_REVISION.to_string()),
                        Some(noise_generator_core::SEED_DERIVATION_REVISION.to_string()),
                    ),
                    ReproducibilitySeeds {
                        primary_seed: Some(run_seed),
                        panel: Some(panel),
                        replicate_index: Some(replicate_index),
                        ..ReproducibilitySeeds::default()
                    },
                    false,
                ),
            };
        let candidate = self.model_version == ModelVersion::CandidateV2;
        let dynamic = self.dynamic_candidate();
        let level_profile_hash = self
            .level_calibration_profile
            .as_ref()
            .and_then(|profile| profile.hash().ok());
        ModelSignature {
            schema_version: if dynamic && self.candidate_input_drive_revision.is_some() {
                INPUT_DRIVE_MODEL_SIGNATURE_SCHEMA_VERSION
            } else if dynamic {
                DYNAMIC_CANDIDATE_MODEL_SIGNATURE_SCHEMA_VERSION
            } else if candidate {
                match self.candidate_auditory_feature_revision {
                    CandidateAuditoryFeatureRevision::StandardizedBandsV0 => {
                        CALIBRATED_MODEL_SIGNATURE_SCHEMA_VERSION
                    }
                    CandidateAuditoryFeatureRevision::CochlearModulationV1 => {
                        match self.candidate_decimation_revision {
                            AuditoryDecimationRevision::BlockAverageV0 => {
                                COCHLEAR_MODULATION_MODEL_SIGNATURE_SCHEMA_VERSION
                            }
                            AuditoryDecimationRevision::LinearPhaseFirV1 => {
                                if self.assr_analysis_enabled {
                                    ASSR_ANALYSIS_MODEL_SIGNATURE_SCHEMA_VERSION
                                } else {
                                    ANTIALIAS_DECIMATION_MODEL_SIGNATURE_SCHEMA_VERSION
                                }
                            }
                        }
                    }
                }
            } else {
                schema_version
            },
            renderer_revision,
            environment_render_revision: self.environment_render_revision,
            renderer_source_revision: Some(DSP_SOURCE_REVISION.to_string()),
            seed_derivation_revision: revisions.0,
            optimizer_rng_revision: revisions.1,
            movement_rng_revision: revisions.2,
            neural_rng_revision: revisions.3,
            normal_transform_revision: revisions.4,
            renderer_seed_derivation_revision: revisions.5,
            version: self.model_version,
            pipeline_variant: match self.model_version {
                ModelVersion::LegacyV1 => PipelineVariant::EvaluateCanonical,
                ModelVersion::CandidateV2 => PipelineVariant::EvaluateCandidateV2,
            },
            scoring_profile: self.scoring_profile,
            normalization_mode: if candidate {
                NormalizationMode::CalibratedPressureV1
            } else {
                NormalizationMode::GlobalPerEar
            },
            brain_type: self.brain_type,
            audio_sample_rate_hz: SAMPLE_RATE,
            neural_decimation_factor: DECIMATION_FACTOR,
            neural_sample_rate_hz: NEURAL_SR,
            auditory_flags: AuditoryFeatureFlags {
                assr_enabled: !dynamic && self.assr_enabled,
                thalamic_gate_enabled: !dynamic && self.thalamic_gate_enabled,
                physiological_thalamic_gate_enabled: !dynamic
                    && self.physiological_thalamic_gate_enabled,
                cet_enabled: !dynamic && self.cet_enabled,
                habituation_enabled: !dynamic && self.habituation_enabled,
                acoustic_scoring_enabled: self.acoustic_scoring_enabled,
                acoustic_score_fusion_enabled: self.acoustic_score_fusion_enabled,
                acoustic_constraints_enabled: self.acoustic_constraints_enabled,
                arousal_model: if dynamic {
                    ArousalModel::Fixed
                } else {
                    self.arousal_model
                },
            },
            neural_flags: NeuralFeatureFlags {
                stochastic_jr_enabled: !dynamic && self.stochastic_jr_enabled,
            },
            numeric_params: NumericParamsSnapshot::from_runtime(
                // Schema 8 uses the neutral FHN readout; JR fields are inactive.
                if dynamic {
                    BrainType::Normal
                } else {
                    self.brain_type
                },
                if dynamic {
                    0.0
                } else {
                    self.jr_stochastic_sigma
                },
                if dynamic { 0.0 } else { self.cet_b_slow_rate },
                if dynamic { 0.0 } else { self.cet_b_slow_gain },
                if dynamic {
                    Some(self.fixed_arousal.unwrap_or(0.5))
                } else {
                    self.fixed_arousal
                },
                !dynamic && self.habituation_enabled,
                !dynamic && self.cet_enabled,
                legacy_fixed_rng,
            ),
            warmup_discard_secs: self.warmup_discard_secs,
            duration_secs: self.duration_secs,
            seeds,
            candidate_brain_profile_v2: match self.model_version {
                ModelVersion::LegacyV1 => None,
                ModelVersion::CandidateV2 => Some(self.brain_type.candidate_profile_v2()),
            },
            level_calibration_profile: if candidate {
                self.level_calibration_profile.clone()
            } else {
                None
            },
            level_calibration_profile_hash: if candidate { level_profile_hash } else { None },
            neural_reference_level_db_spl: candidate.then_some(MODEL_REFERENCE_LEVEL_DB_SPL),
            fhn_eeg_gain: candidate.then_some(self.candidate_fhn_eeg_gain()),
            candidate_drive_abs_limit: candidate.then_some(CANDIDATE_DRIVE_ABS_LIMIT),
            fhn_input_abs_limit: candidate.then_some(FHN_INPUT_ABS_LIMIT),
            candidate_auditory_feature_revision: (candidate
                && self.candidate_auditory_feature_revision
                    == CandidateAuditoryFeatureRevision::CochlearModulationV1)
                .then_some(CandidateAuditoryFeatureRevision::CochlearModulationV1),
            candidate_feature_analysis: (candidate
                && self.candidate_auditory_feature_revision
                    == CandidateAuditoryFeatureRevision::CochlearModulationV1)
                .then(|| {
                    CandidateFeatureAnalysisSnapshot::cochlear_modulation_v1(DECIMATION_FACTOR)
                }),
            auditory_decimation: (candidate
                && self.candidate_auditory_feature_revision
                    == CandidateAuditoryFeatureRevision::CochlearModulationV1
                && self.candidate_decimation_revision
                    == AuditoryDecimationRevision::LinearPhaseFirV1)
                .then(AuditoryDecimationSnapshot::linear_phase_fir_v1),
            candidate_input_drive: if dynamic { self.candidate_input_drive_revision.map(|r| r.snapshot()) } else { None },
            candidate_dynamics: if dynamic {
                self.candidate_dynamics
                    .as_ref()
                    .map(|c| c.snapshot(self.brain_type))
            } else {
                None
            },
            assr_analysis: (candidate && (self.assr_analysis_enabled || dynamic))
                .then(AssrAnalysisConfig::default),
        }
    }
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct SignatureReplayError {
    reason: String,
}

impl SignatureReplayError {
    fn new(reason: impl Into<String>) -> Self {
        Self {
            reason: reason.into(),
        }
    }
}

impl std::fmt::Display for SignatureReplayError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str(&self.reason)
    }
}

impl std::error::Error for SignatureReplayError {}

impl TryFrom<&ModelSignature> for SimulationConfig {
    type Error = SignatureReplayError;

    fn try_from(signature: &ModelSignature) -> Result<Self, Self::Error> {
        if !matches!(
            signature.schema_version,
            LEGACY_MODEL_SIGNATURE_SCHEMA_VERSION
                | MODEL_SIGNATURE_SCHEMA_VERSION
                | CALIBRATED_MODEL_SIGNATURE_SCHEMA_VERSION
                | COCHLEAR_MODULATION_MODEL_SIGNATURE_SCHEMA_VERSION
                | ANTIALIAS_DECIMATION_MODEL_SIGNATURE_SCHEMA_VERSION
                | ASSR_ANALYSIS_MODEL_SIGNATURE_SCHEMA_VERSION
                | DYNAMIC_CANDIDATE_MODEL_SIGNATURE_SCHEMA_VERSION
                | INPUT_DRIVE_MODEL_SIGNATURE_SCHEMA_VERSION
        ) {
            return Err(SignatureReplayError::new(format!(
                "unsupported model signature schema {}; expected {}, {}, {}, {}, {}, {}, {}, or {}",
                signature.schema_version,
                LEGACY_MODEL_SIGNATURE_SCHEMA_VERSION,
                MODEL_SIGNATURE_SCHEMA_VERSION,
                CALIBRATED_MODEL_SIGNATURE_SCHEMA_VERSION,
                COCHLEAR_MODULATION_MODEL_SIGNATURE_SCHEMA_VERSION,
                ANTIALIAS_DECIMATION_MODEL_SIGNATURE_SCHEMA_VERSION,
                ASSR_ANALYSIS_MODEL_SIGNATURE_SCHEMA_VERSION,
                DYNAMIC_CANDIDATE_MODEL_SIGNATURE_SCHEMA_VERSION,
                INPUT_DRIVE_MODEL_SIGNATURE_SCHEMA_VERSION
            )));
        }
        let is_calibrated = matches!(
            signature.schema_version,
            CALIBRATED_MODEL_SIGNATURE_SCHEMA_VERSION
                | COCHLEAR_MODULATION_MODEL_SIGNATURE_SCHEMA_VERSION
                | ANTIALIAS_DECIMATION_MODEL_SIGNATURE_SCHEMA_VERSION
                | ASSR_ANALYSIS_MODEL_SIGNATURE_SCHEMA_VERSION
                | DYNAMIC_CANDIDATE_MODEL_SIGNATURE_SCHEMA_VERSION
                | INPUT_DRIVE_MODEL_SIGNATURE_SCHEMA_VERSION
        );
        let is_cochlear_modulation = matches!(
            signature.schema_version,
            COCHLEAR_MODULATION_MODEL_SIGNATURE_SCHEMA_VERSION
                | ANTIALIAS_DECIMATION_MODEL_SIGNATURE_SCHEMA_VERSION
                | ASSR_ANALYSIS_MODEL_SIGNATURE_SCHEMA_VERSION
                | DYNAMIC_CANDIDATE_MODEL_SIGNATURE_SCHEMA_VERSION
                | INPUT_DRIVE_MODEL_SIGNATURE_SCHEMA_VERSION
        );
        let has_antialias_decimation = matches!(
            signature.schema_version,
            ANTIALIAS_DECIMATION_MODEL_SIGNATURE_SCHEMA_VERSION
                | ASSR_ANALYSIS_MODEL_SIGNATURE_SCHEMA_VERSION
                | DYNAMIC_CANDIDATE_MODEL_SIGNATURE_SCHEMA_VERSION
                | INPUT_DRIVE_MODEL_SIGNATURE_SCHEMA_VERSION
        );
        let is_seeded = signature.schema_version == MODEL_SIGNATURE_SCHEMA_VERSION || is_calibrated;
        let expected_renderer = if is_seeded {
            RendererRevision::DspBrownHfV2BinauralBeatV1SeededV1
        } else {
            RendererRevision::DspBrownHfV2BinauralBeatV1
        };
        if signature.renderer_revision != expected_renderer {
            return Err(SignatureReplayError::new(format!(
                "unsupported renderer revision {}",
                signature.renderer_revision.as_str()
            )));
        }
        if signature.renderer_source_revision.as_deref() != Some(DSP_SOURCE_REVISION) {
            return Err(SignatureReplayError::new(format!(
                "renderer source revision mismatch: export={:?}, binary={DSP_SOURCE_REVISION}",
                signature.renderer_source_revision
            )));
        }
        let linked_renderer_revision = if is_seeded {
            noise_generator_core::SEEDED_RENDERER_REVISION
        } else {
            noise_generator_core::RENDERER_REVISION
        };
        if linked_renderer_revision != signature.renderer_revision.as_str() {
            return Err(SignatureReplayError::new(format!(
                "renderer semantic revision mismatch: dsp={}, signature={}",
                linked_renderer_revision,
                signature.renderer_revision.as_str()
            )));
        }
        let seed_policy = if is_seeded {
            let require_revision = |label: &str,
                                    actual: Option<&str>,
                                    expected: &str|
             -> Result<(), SignatureReplayError> {
                if actual == Some(expected) {
                    Ok(())
                } else {
                    Err(SignatureReplayError::new(format!(
                        "{label} mismatch: export={actual:?}, binary={expected}"
                    )))
                }
            };
            require_revision(
                "seed derivation revision",
                signature.seed_derivation_revision.as_deref(),
                SEED_DERIVATION_REVISION,
            )?;
            require_revision(
                "optimizer RNG revision",
                signature.optimizer_rng_revision.as_deref(),
                RNG_ALGORITHM_REVISION,
            )?;
            require_revision(
                "movement RNG revision",
                signature.movement_rng_revision.as_deref(),
                RNG_ALGORITHM_REVISION,
            )?;
            require_revision(
                "neural RNG revision",
                signature.neural_rng_revision.as_deref(),
                RNG_ALGORITHM_REVISION,
            )?;
            require_revision(
                "normal transform revision",
                signature.normal_transform_revision.as_deref(),
                NORMAL_TRANSFORM_REVISION,
            )?;
            require_revision(
                "renderer seed derivation revision",
                signature.renderer_seed_derivation_revision.as_deref(),
                noise_generator_core::SEED_DERIVATION_REVISION,
            )?;
            let run_seed = signature
                .seeds
                .primary_seed
                .ok_or_else(|| SignatureReplayError::new("seeded signature is missing run_seed"))?;
            let panel = signature.seeds.panel.ok_or_else(|| {
                SignatureReplayError::new("seeded signature is missing seed panel")
            })?;
            let replicate_index = signature.seeds.replicate_index.ok_or_else(|| {
                SignatureReplayError::new("seeded signature is missing replicate_index")
            })?;
            SeedPolicy::domain_separated(run_seed, panel, replicate_index)
        } else {
            if signature.seed_derivation_revision.is_some()
                || signature.optimizer_rng_revision.is_some()
                || signature.movement_rng_revision.is_some()
                || signature.neural_rng_revision.is_some()
                || signature.normal_transform_revision.is_some()
                || signature.renderer_seed_derivation_revision.is_some()
                || signature.seeds.panel.is_some()
                || signature.seeds.replicate_index.is_some()
            {
                return Err(SignatureReplayError::new(
                    "schema 2 signature cannot contain schema 3 seed metadata",
                ));
            }
            SeedPolicy::LegacyFixedV1
        };
        let expected_pipeline = match signature.version {
            ModelVersion::LegacyV1 => PipelineVariant::EvaluateCanonical,
            ModelVersion::CandidateV2 => PipelineVariant::EvaluateCandidateV2,
        };
        if signature.pipeline_variant != expected_pipeline {
            return Err(SignatureReplayError::new(format!(
                "signature pipeline {:?} cannot be replayed as {:?}",
                signature.pipeline_variant, expected_pipeline
            )));
        }
        let expected_normalization = if is_calibrated {
            NormalizationMode::CalibratedPressureV1
        } else {
            NormalizationMode::GlobalPerEar
        };
        if signature.normalization_mode != expected_normalization {
            return Err(SignatureReplayError::new(
                "signature uses an unsupported normalization mode",
            ));
        }
        if is_calibrated && signature.version != ModelVersion::CandidateV2 {
            return Err(SignatureReplayError::new(
                "calibrated candidate schemas are reserved for candidate_v2",
            ));
        }
        if !is_calibrated && signature.version == ModelVersion::CandidateV2 {
            return Err(SignatureReplayError::new(
                "candidate_v2 requires schema 4, 5, 6, 7, or 8",
            ));
        }
        let level_calibration_profile = if is_calibrated {
            let profile = signature.level_calibration_profile.clone().ok_or_else(|| {
                SignatureReplayError::new(
                    "calibrated candidate signature is missing its level calibration profile",
                )
            })?;
            profile
                .validate()
                .map_err(|error| SignatureReplayError::new(error.to_string()))?;
            let actual_hash = profile
                .hash()
                .map_err(|error| SignatureReplayError::new(error.to_string()))?;
            if signature.level_calibration_profile_hash.as_deref() != Some(&actual_hash) {
                return Err(SignatureReplayError::new(format!(
                    "level calibration profile hash mismatch: expected {:?}, computed {actual_hash}",
                    signature.level_calibration_profile_hash
                )));
            }
            Some(profile)
        } else {
            if signature.level_calibration_profile.is_some()
                || signature.level_calibration_profile_hash.is_some()
                || signature.neural_reference_level_db_spl.is_some()
                || signature.fhn_eeg_gain.is_some()
                || signature.candidate_drive_abs_limit.is_some()
                || signature.fhn_input_abs_limit.is_some()
            {
                return Err(SignatureReplayError::new(
                    "legacy schemas cannot contain calibrated-level fields",
                ));
            }
            None
        };
        if signature.seeds.disturbance_left_spike_seed.is_some()
            || signature.seeds.disturbance_right_spike_seed.is_some()
        {
            return Err(SignatureReplayError::new(
                "disturbance seeds are not valid for preset evaluation replay",
            ));
        }

        let config = Self {
            duration_secs: signature.duration_secs,
            environment_render_revision: signature.environment_render_revision,
            warmup_discard_secs: signature.warmup_discard_secs,
            brain_type: signature.brain_type,
            assr_enabled: signature.auditory_flags.assr_enabled,
            thalamic_gate_enabled: signature.auditory_flags.thalamic_gate_enabled,
            habituation_enabled: signature.auditory_flags.habituation_enabled,
            stochastic_jr_enabled: signature.neural_flags.stochastic_jr_enabled,
            cet_enabled: signature.auditory_flags.cet_enabled,
            physiological_thalamic_gate_enabled: signature
                .auditory_flags
                .physiological_thalamic_gate_enabled,
            acoustic_scoring_enabled: signature.auditory_flags.acoustic_scoring_enabled,
            acoustic_score_fusion_enabled: signature.auditory_flags.acoustic_score_fusion_enabled,
            acoustic_constraints_enabled: signature.auditory_flags.acoustic_constraints_enabled,
            model_version: signature.version,
            scoring_profile: signature.scoring_profile,
            seed_policy,
            arousal_model: signature.auditory_flags.arousal_model,
            fixed_arousal: signature.numeric_params.fixed_arousal,
            level_calibration_profile,
            candidate_auditory_feature_revision: if is_cochlear_modulation {
                CandidateAuditoryFeatureRevision::CochlearModulationV1
            } else {
                CandidateAuditoryFeatureRevision::StandardizedBandsV0
            },
            candidate_decimation_revision: if has_antialias_decimation {
                AuditoryDecimationRevision::LinearPhaseFirV1
            } else {
                AuditoryDecimationRevision::BlockAverageV0
            },
            assr_analysis_enabled: signature.assr_analysis.is_some(),
            candidate_input_drive_revision: if signature.schema_version == INPUT_DRIVE_MODEL_SIGNATURE_SCHEMA_VERSION {
                Some(signature.candidate_input_drive.as_ref().ok_or_else(|| SignatureReplayError::new("schema 9 requires input drive contract"))?.revision)
            } else { None },
            candidate_dynamics: if matches!(signature.schema_version, DYNAMIC_CANDIDATE_MODEL_SIGNATURE_SCHEMA_VERSION | INPUT_DRIVE_MODEL_SIGNATURE_SCHEMA_VERSION)
            {
                Some(
                    signature
                        .candidate_dynamics
                        .as_ref()
                        .ok_or_else(|| {
                            SignatureReplayError::new("schemas 8 and 9 require candidate dynamics")
                        })?
                        .config
                        .clone(),
                )
            } else {
                None
            },
            jr_stochastic_sigma: signature.numeric_params.jr_stochastic_sigma,
            cet_b_slow_rate: signature.numeric_params.cet_b_slow_rate,
            cet_b_slow_gain: signature.numeric_params.cet_b_slow_gain,
        };

        if config.dynamic_candidate() {
            validate_evaluation_config(&config)
                .map_err(|e| SignatureReplayError::new(e.to_string()))?;
        }
        let rebuilt = config.model_signature();
        let mut normalized_signature = signature.clone();
        if !is_seeded {
            // Schema 2's primary seed was metadata-only. It cannot affect replay.
            normalized_signature.seeds.primary_seed = None;
        }
        if rebuilt != normalized_signature {
            let expected = serde_json::to_value(&normalized_signature).unwrap();
            let actual = serde_json::to_value(&rebuilt).unwrap();
            let fields: Vec<_> = expected
                .as_object()
                .unwrap()
                .iter()
                .filter(|(key, value)| actual.get(*key) != Some(*value))
                .map(|(key, _)| key.as_str())
                .collect();
            return Err(SignatureReplayError::new(format!(
                "signature contains derived rates, flags, or numeric parameters that do not match this binary: {}", fields.join(", ")
            )));
        }
        Ok(config)
    }
}

pub struct SimulationResult {
    pub model_signature: ModelSignature,
    pub score: f64,
    pub multi_score: MultiScoreResult,
    pub fhn_firing_rate: f64,
    pub fhn_isi_cv: f64,
    pub dominant_freq: f64,
    pub delta_power: f64,
    pub theta_power: f64,
    pub alpha_power: f64,
    pub beta_power: f64,
    pub gamma_power: f64,
    /// Spectral brightness [0, 1] — dark (brown) to bright (white).
    pub brightness: f64,
    /// Energy fraction per tonotopic band [Low, Low-mid, Mid-high, High].
    pub band_energy_fractions: [f64; 4],
    /// Left hemisphere dominant frequency (Hz).
    pub left_dominant_freq: f64,
    /// Right hemisphere dominant frequency (Hz).
    pub right_dominant_freq: f64,
    /// Alpha asymmetry index: (left_alpha - right_alpha) / (left_alpha + right_alpha).
    pub alpha_asymmetry: f64,
    /// Performance vector: entrainment, E/I stability, spectral centroid.
    pub performance: PerformanceVector,
    /// Stage 2 diagnostics-only observability payload (not used for scoring).
    pub scientific_diagnostics: Option<ScientificDiagnostics>,
    /// Optional acoustic-scoring payload reserved for later rollout phases.
    pub acoustic_score: Option<AcousticScoreResult>,
    /// Present only for the calibrated CandidateV2 path.
    pub level_diagnostics: Option<LevelDiagnostics>,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct MultiScoreResult {
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub candidate_dynamic: Option<f64>,
    pub legacy_v1_neural: Option<f64>,
    pub legacy_v1_fused: Option<f64>,
    pub candidate_research_v2: Option<f64>,
    pub product_acoustic: Option<f64>,
}

pub struct DetailedSimulationResult {
    /// Canonical scalar summary used by optimizer, matrix mode, export, etc.
    pub summary: SimulationResult,
    /// Full FHN output used by single-preset diagnostics.
    pub fhn: FhnResult,
    /// Full bilateral cortical result used by single-preset diagnostics.
    pub bilateral: BilateralResult,
    /// Optional rendered stereo ear signal reserved for acoustic analysis.
    pub acoustic_render: Option<RenderedStereoAudio>,
}

#[derive(Clone)]
pub(crate) struct AuditoryPreparedState {
    pub rendered_audio: RenderedStereoAudio,
    pub left_bands_dec: [Vec<f64>; 4],
    pub right_bands_dec: [Vec<f64>; 4],
    pub left_energy: [f64; 4],
    pub right_energy: [f64; 4],
    pub band_energy_fractions: [f64; 4],
    pub cet_envelope_ref: Option<Vec<f64>>,
    pub brightness: f64,
    pub arousal: f64,
    pub arousal_source: ArousalSource,
    pub thalamic_band_shifts: [f64; 4],
    pub target_lfo_freq: Option<f64>,
    pub assr_effective_gain: Option<f64>,
    pub level_diagnostics: Option<LevelDiagnostics>,
    pub candidate_left_channels: Option<CochlearChannelInput>,
    pub candidate_right_channels: Option<CochlearChannelInput>,
}

pub(crate) struct CanonicalCorticalStageOutput {
    pub candidate_input_drive: Option<InputDriveDiagnostics>,
    pub candidate_dynamic: Option<CandidateDynamicResponse>,
    pub bilateral: BilateralResult,
    pub fhn: FhnResult,
    pub performance: PerformanceVector,
    pub fhn_limit_exceeded: bool,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct ArousalSweepPoint {
    pub arousal: f64,
    pub score: f64,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct ArousalSensitivityDiagnostics {
    pub estimated_arousal: f64,
    pub estimated_score: f64,
    pub sweep: Vec<ArousalSweepPoint>,
    pub local_derivative: f64,
    pub max_abs_slope: f64,
    pub score_span: f64,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct ScientificDiagnostics {
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub candidate_input_drive: Option<InputDriveDiagnostics>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub candidate_dynamic: Option<CandidateDynamicResponse>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub rendered_assr_v1: Option<Vec<AssrAnalysis>>,
    pub spectral_parameterization: SpectralParameterization,
    pub assr: AssrDiagnostics,
    pub arousal_sensitivity: ArousalSensitivityDiagnostics,
    pub candidate_auditory_features: Option<CandidateAuditoryFeatures>,
    pub candidate_cortical_response: Option<CandidateCorticalResponse>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub candidate_stimulus_features_v1: Option<CandidateStimulusFeaturesV1>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub candidate_modulation_routing_v1: Option<CandidateModulationRoutingV1>,
}

/// Compute spectral brightness from audio via FFT.
///
/// Returns a value in [0, 1] where 0 = very dark (all energy < 200 Hz)
/// and 1 = very bright (all energy > 4 kHz). Based on the spectral centroid
/// mapped through the audible range on a log scale.
pub(crate) fn spectral_brightness(audio: &[f32], sample_rate: f64) -> f64 {
    let n = audio.len();
    let fft_len = n.next_power_of_two();
    let mut planner = FftPlanner::<f64>::new();
    let fft = planner.plan_fft_forward(fft_len);

    let mut buf: Vec<Complex<f64>> = (0..fft_len)
        .map(|i| {
            if i < n {
                Complex::new(audio[i] as f64, 0.0)
            } else {
                Complex::new(0.0, 0.0)
            }
        })
        .collect();
    fft.process(&mut buf);

    let freq_res = sample_rate / fft_len as f64;
    let mut weighted_sum = 0.0_f64;
    let mut total_power = 0.0_f64;

    // Only consider 20 Hz – 20 kHz (audible range)
    let min_bin = (20.0 / freq_res).ceil() as usize;
    let max_bin = ((20000.0 / freq_res).floor() as usize).min(fft_len / 2);

    for bin in min_bin..max_bin {
        let freq = bin as f64 * freq_res;
        let power = buf[bin].norm_sqr();
        weighted_sum += freq * power;
        total_power += power;
    }

    let centroid = if total_power > 0.0 {
        weighted_sum / total_power
    } else {
        500.0
    };

    // Map centroid to [0, 1] on a log scale over 100 Hz – 10 kHz
    let log_low = 100.0_f64.ln();
    let log_high = 10000.0_f64.ln();
    let brightness = ((centroid.max(100.0).ln() - log_low) / (log_high - log_low)).clamp(0.0, 1.0);

    brightness
}

/// **HEURISTIC** — per-source volume range, in dB.
///
/// Returns `20·log10(max_volume / min_volume)` over the preset's
/// active objects (`active=true` and `volume > 1e-4`). Encodes the
/// user-facing `feedback_balanced_cocoon` rule: "active sources within
/// ~6 dB of each other; no single source should dominate".
///
/// Returns `0.0` when zero or one source is effectively active (no
/// pairwise comparison to make).
///
/// **What this is NOT.** It is not a K-weighted measurement of each
/// source's perceptual SPL. It deliberately ignores color (white,
/// pink, brown all have different K-weighted SPLs at the same volume
/// parameter), tint EQ, modulator gain, spread, reverb send, and
/// tone-source amplitude. Two sources at the same `volume` but
/// different colors will sound different in practice and this proxy
/// will not detect that imbalance.
///
/// **Why volume-only.**
///   1. No extra audio rendering required (free at runtime).
///   2. Directly mirrors the user-facing tuning rule.
///   3. For the typical Shield / Sleep / Flow color mix (pink, brown,
///      grey at similar RMS), volume ratios correlate reasonably with
///      K-weighted SPL ratios.
///
/// **Upgrade path.** Render each active source in isolation for ~0.5 s,
/// apply BS.1770-5 K-weighting, compute mean square per source,
/// convert to dB and return max−min. This costs ~0.5 s per active
/// source per evaluation. Worth doing if empirical tuning shows the
/// volume-only proxy missing audible imbalances.
/// **HEURISTIC** — Count of *effectively active* sources in the preset.
///
/// An object counts as effectively active when both `active=true` and
/// `volume > 1e-4`. The volume floor matches the
/// `compute_source_balance_db_range` helper so the two metrics agree on
/// "what is active". Used by `Goal::comfort_violation` to penalise
/// cocoon goals that collapse to 1–2 sources (which trivially satisfy
/// the per-source loudness-equity constraint but defeat the design
/// intent of a multi-source spatial cocoon).
pub fn compute_active_source_count(preset: &Preset) -> u32 {
    const VOLUME_FLOOR: f32 = 1e-4;
    preset
        .objects
        .iter()
        .filter(|obj| obj.active && obj.volume > VOLUME_FLOOR)
        .count() as u32
}

pub fn compute_source_balance_db_range(preset: &Preset) -> f64 {
    const VOLUME_FLOOR: f32 = 1e-4;
    let active_volumes: Vec<f64> = preset
        .objects
        .iter()
        .filter(|obj| obj.active && obj.volume > VOLUME_FLOOR)
        .map(|obj| obj.volume as f64)
        .collect();
    if active_volumes.len() <= 1 {
        return 0.0;
    }
    let max = active_volumes
        .iter()
        .cloned()
        .fold(f64::NEG_INFINITY, f64::max);
    let min = active_volumes.iter().cloned().fold(f64::INFINITY, f64::min);
    if !(max.is_finite() && min.is_finite()) || min < VOLUME_FLOOR as f64 {
        return 0.0;
    }
    20.0 * (max / min).log10()
}

/// Evaluate a preset against a goal.
///
/// This is the core function the optimizer calls for each candidate.
pub fn evaluate_preset(
    preset: &Preset,
    goal: &Goal,
    config: &SimulationConfig,
) -> SimulationResult {
    try_evaluate_preset(preset, goal, config)
        .unwrap_or_else(|error| panic!("evaluation failed: {error}"))
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct EvaluationError(String);

impl EvaluationError {
    fn new(message: impl Into<String>) -> Self {
        Self(message.into())
    }
}

impl std::fmt::Display for EvaluationError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str(&self.0)
    }
}

impl std::error::Error for EvaluationError {}

/// Render a preset and extract only the score-inert P-03 stimulus features.
/// This stops before JR/Wilson-Cowan/FHN simulation and is the intended API
/// for feature benchmarks and dataset generation.
pub fn try_extract_candidate_stimulus_features(
    preset: &Preset,
    config: &SimulationConfig,
) -> Result<CandidateStimulusFeaturesV1, EvaluationError> {
    validate_evaluation_config(config)?;
    if config.model_version != ModelVersion::CandidateV2
        || config.candidate_auditory_feature_revision
            != CandidateAuditoryFeatureRevision::CochlearModulationV1
    {
        return Err(EvaluationError::new(
            "P-03 feature extraction requires candidate_v2 with cochlear_modulation_v1",
        ));
    }
    let auditory = prepare_canonical_auditory_state(preset, config);
    let left = auditory
        .candidate_left_channels
        .as_ref()
        .ok_or_else(|| EvaluationError::new("left cochlear channel envelopes were not captured"))?;
    let right = auditory.candidate_right_channels.as_ref().ok_or_else(|| {
        EvaluationError::new("right cochlear channel envelopes were not captured")
    })?;
    let level = auditory.level_diagnostics.as_ref().map(|diagnostics| {
        let reported = diagnostics
            .model_reference_level_db_spl_50_8k
            .as_ref()
            .or(diagnostics.estimated_device_spl_db_50_8k.as_ref());
        LevelFeatureView {
            profile_id: diagnostics.profile_id.clone(),
            left_model_input_rms: diagnostics.model_input_rms.left,
            right_model_input_rms: diagnostics.model_input_rms.right,
            left_level_db: reported.map(|value| value.left),
            right_level_db: reported.map(|value| value.right),
        }
    });
    Ok(extract_candidate_stimulus_features_v1(
        left,
        right,
        NEURAL_SR,
        level,
        auditory.arousal,
        auditory.arousal_source,
    ))
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct CandidateEegScaleMeasurement {
    pub p95_abs_eeg: f64,
    pub max_abs_eeg: f64,
}

/// Measure the raw, unnormalised candidate cortical output used to freeze the
/// fixed FHN gain. This intentionally bypasses FHN and score calculation.
pub fn measure_candidate_eeg_scale(
    preset: &Preset,
    config: &SimulationConfig,
) -> Result<CandidateEegScaleMeasurement, EvaluationError> {
    validate_evaluation_config(config)?;
    if config.model_version != ModelVersion::CandidateV2 {
        return Err(EvaluationError::new(
            "EEG scale measurement requires candidate_v2",
        ));
    }
    let auditory = prepare_canonical_auditory_state(preset, config);
    if let Some(levels) = auditory.level_diagnostics.as_ref() {
        if levels.renderer_clipped_samples > 0 || levels.drive_limit_exceeded {
            return Err(EvaluationError::new(
                "invalid calibrated input during EEG scale measurement",
            ));
        }
    }
    let cortical = run_canonical_cortical_stage(&auditory, config);
    let mut absolute: Vec<f64> = cortical
        .bilateral
        .combined
        .eeg
        .iter()
        .map(|value| value.abs())
        .collect();
    if absolute.is_empty() || absolute.iter().any(|value| !value.is_finite()) {
        return Err(EvaluationError::new(
            "candidate EEG scale measurement is empty or non-finite",
        ));
    }
    absolute.sort_unstable_by(|a, b| a.total_cmp(b));
    let index = ((absolute.len() as f64 * 0.95).floor() as usize).min(absolute.len() - 1);
    Ok(CandidateEegScaleMeasurement {
        p95_abs_eeg: absolute[index],
        max_abs_eeg: *absolute.last().unwrap(),
    })
}

fn validate_evaluation_config(config: &SimulationConfig) -> Result<(), EvaluationError> {
    if config.dynamic_candidate() {
        config
            .candidate_dynamics
            .as_ref()
            .unwrap()
            .validate()
            .map_err(EvaluationError::new)?;
        if config.candidate_auditory_feature_revision
            != CandidateAuditoryFeatureRevision::CochlearModulationV1
            || config.candidate_decimation_revision != AuditoryDecimationRevision::LinearPhaseFirV1
        {
            return Err(EvaluationError::new(
                "P-04 dynamics require the P-03/P-15 front-end",
            ));
        }
        if config.duration_secs as f64 - config.warmup_discard_secs as f64 <= 1.006 {
            return Err(EvaluationError::new(
                "P-04 needs more than 1.006s after auditory warm-up for cortical guards",
            ));
        }
        if config
            .fixed_arousal
            .is_some_and(|a| !a.is_finite() || !(0.0..=1.0).contains(&a))
        {
            return Err(EvaluationError::new(
                "candidate fixed arousal must be finite and within [0,1]",
            ));
        }
    }
    if config.assr_analysis_enabled
        && (config.model_version != ModelVersion::CandidateV2
            || config.candidate_auditory_feature_revision
                != CandidateAuditoryFeatureRevision::CochlearModulationV1
            || config.candidate_decimation_revision != AuditoryDecimationRevision::LinearPhaseFirV1)
    {
        return Err(EvaluationError::new("P-05A analysis requires candidate_v2 with cochlear_modulation_v1 and linear_phase_fir_v1"));
    }
    validate_analysis_window(config.duration_secs, config.warmup_discard_secs)
        .map_err(EvaluationError::new)?;
    match config.model_version {
        ModelVersion::LegacyV1 => {
            if config.level_calibration_profile.is_some() {
                return Err(EvaluationError::new(
                    "legacy_v1 cannot use a level calibration profile",
                ));
            }
        }
        ModelVersion::CandidateV2 => {
            if config.candidate_auditory_feature_revision
                == CandidateAuditoryFeatureRevision::StandardizedBandsV0
                && config.candidate_decimation_revision
                    != AuditoryDecimationRevision::BlockAverageV0
            {
                return Err(EvaluationError::new(
                    "standardized_bands_v0 requires block_average_v0 decimation",
                ));
            }
            if !matches!(config.seed_policy, SeedPolicy::DomainSeparatedV1 { .. }) {
                return Err(EvaluationError::new(
                    "candidate_v2 requires the domain-separated seed policy",
                ));
            }
            if config.scoring_profile != ScoringProfile::LegacyV1 {
                return Err(EvaluationError::new(
                    "P-02 candidate_v2 currently requires legacy_v1 scoring",
                ));
            }
            let profile = config.level_calibration_profile.as_ref().ok_or_else(|| {
                EvaluationError::new("candidate_v2 requires an explicit level calibration profile")
            })?;
            profile
                .validate()
                .map_err(|error| EvaluationError::new(error.to_string()))?;
            if profile.sample_rate_hz != SAMPLE_RATE {
                return Err(EvaluationError::new(format!(
                    "level profile sample rate {} does not match renderer sample rate {SAMPLE_RATE}",
                    profile.sample_rate_hz
                )));
            }
        }
    }
    Ok(())
}

fn validate_candidate_level_diagnostics(
    diagnostics: &LevelDiagnostics,
    config: &SimulationConfig,
) -> Result<(), EvaluationError> {
    if config.model_version != ModelVersion::CandidateV2 {
        return Ok(());
    }
    if diagnostics.renderer_clipped_samples > 0 {
        return Err(EvaluationError::new(format!(
            "renderer clipping detected in {} samples; calibrated evaluation aborted",
            diagnostics.renderer_clipped_samples
        )));
    }
    if diagnostics.drive_limit_exceeded {
        return Err(EvaluationError::new(format!(
            "candidate neural drive exceeded the absolute limit {CANDIDATE_DRIVE_ABS_LIMIT}; evaluation aborted"
        )));
    }
    if diagnostics.fhn_limit_exceeded {
        return Err(EvaluationError::new(format!(
            "fixed-gain FHN input exceeded the absolute limit {FHN_INPUT_ABS_LIMIT}; evaluation aborted"
        )));
    }
    if diagnostics.status != LevelStatus::Silence {
        let levels = diagnostics
            .model_reference_level_db_spl_50_8k
            .as_ref()
            .or(diagnostics.estimated_device_spl_db_50_8k.as_ref())
            .expect("non-silent candidate has calibrated levels");
        let profile = config.level_calibration_profile.as_ref().unwrap();
        for (side, level) in [("left", levels.left), ("right", levels.right)] {
            if !level.is_finite()
                || level < profile.valid_range.min_level_db_spl
                || level > profile.valid_range.max_level_db_spl
            {
                return Err(EvaluationError::new(format!(
                    "{side} level {level:.3} dB SPL is outside profile range {:.3}..{:.3} dB SPL",
                    profile.valid_range.min_level_db_spl, profile.valid_range.max_level_db_spl
                )));
            }
        }
    }
    Ok(())
}

fn validate_candidate_result(
    result: &DetailedSimulationResult,
    config: &SimulationConfig,
) -> Result<(), EvaluationError> {
    if config.model_version != ModelVersion::CandidateV2 {
        return Ok(());
    }
    let diagnostics =
        result.summary.level_diagnostics.as_ref().ok_or_else(|| {
            EvaluationError::new("candidate_v2 did not produce level diagnostics")
        })?;
    validate_candidate_level_diagnostics(diagnostics, config)?;
    if !result.summary.score.is_finite() {
        return Err(EvaluationError::new(
            "candidate evaluation produced a non-finite score",
        ));
    }
    Ok(())
}

pub fn try_evaluate_preset(
    preset: &Preset,
    goal: &Goal,
    config: &SimulationConfig,
) -> Result<SimulationResult, EvaluationError> {
    validate_evaluation_config(config)?;
    let detailed = evaluate_preset_detailed_internal(preset, goal, config, false)?;
    validate_candidate_result(&detailed, config)?;
    Ok(detailed.summary)
}

/// Evaluate all legacy goals from one stochastic cortical realization.
///
/// This is used by the P-06 replication benchmark so changing the goal does
/// not re-render a different stochastic realization. It is valid only for the
/// unfused `LegacyV1` scoring profile.
pub fn evaluate_preset_goal_scores(
    preset: &Preset,
    config: &SimulationConfig,
) -> Vec<(GoalKind, f64)> {
    assert_eq!(
        config.scoring_profile,
        ScoringProfile::LegacyV1,
        "multi-goal scoring requires legacy_v1 scoring"
    );
    assert!(
        !config.acoustic_score_fusion_enabled,
        "multi-goal scoring does not support acoustic fusion"
    );
    validate_evaluation_config(config)
        .unwrap_or_else(|error| panic!("invalid SimulationConfig: {error}"));
    let auditory = prepare_canonical_auditory_state(preset, config);
    let cortical = run_canonical_cortical_stage(&auditory, config);
    if config.model_version == ModelVersion::CandidateV2 {
        let mut diagnostics = auditory
            .level_diagnostics
            .clone()
            .expect("candidate_v2 auditory path produces level diagnostics");
        diagnostics.fhn_limit_exceeded = cortical.fhn_limit_exceeded;
        validate_candidate_level_diagnostics(&diagnostics, config)
            .unwrap_or_else(|error| panic!("candidate evaluation failed: {error}"));
    }
    let scores: Vec<_> = GoalKind::all()
        .iter()
        .copied()
        .map(|kind| {
            let goal = Goal::new(kind);
            (kind, compute_neural_score(&goal, &cortical))
        })
        .collect();
    assert!(
        scores.iter().all(|(_, score)| score.is_finite()),
        "multi-goal evaluation produced a non-finite score"
    );
    scores
}

pub(crate) fn render_preset_stereo_dry(preset: &Preset, duration_secs: f32) -> RenderedStereoAudio {
    render_preset_stereo_dry_with_seed_plan(preset, duration_secs, None)
}

fn render_preset_stereo_dry_with_seed_plan(
    preset: &Preset,
    duration_secs: f32,
    seed_plan: Option<EvaluationSeedPlan>,
) -> RenderedStereoAudio {
    if !duration_secs.is_finite() || duration_secs <= 0.0 {
        panic!("invalid render duration: {duration_secs:.3}s");
    }

    let num_frames = (SAMPLE_RATE as f32 * duration_secs) as u32;
    let engine = match seed_plan {
        Some(plan) => NoiseEngine::seeded(SAMPLE_RATE, 0.8, plan.audio_seed()),
        None => NoiseEngine::new(SAMPLE_RATE, 0.8),
    };
    preset.apply_to_engine(&engine);

    let mut movement = match seed_plan {
        Some(plan) => MovementController::from_preset_seeded(preset, plan),
        None => MovementController::from_preset(preset),
    };
    let warmup_frames = (SAMPLE_RATE as f32 * 1.0) as u32;
    let chunk_frames = (SAMPLE_RATE as f32 * 0.05) as u32;

    if movement.has_movement() {
        let warmup_chunks = warmup_frames / chunk_frames;
        let dt = chunk_frames as f64 / SAMPLE_RATE as f64;
        for _ in 0..warmup_chunks {
            movement.tick(dt, &engine);
            let _ = engine.render_audio(chunk_frames);
        }
    } else {
        let _ = engine.render_audio(warmup_frames);
    }

    let audio = if movement.has_movement() {
        let dt = chunk_frames as f64 / SAMPLE_RATE as f64;
        let mut all_audio = Vec::with_capacity((num_frames * 2) as usize);
        let mut rendered = 0_u32;
        while rendered < num_frames {
            let this_chunk = chunk_frames.min(num_frames - rendered);
            movement.tick(dt, &engine);
            all_audio.extend_from_slice(&engine.render_audio(this_chunk));
            rendered += this_chunk;
        }
        all_audio
    } else {
        engine.render_audio(num_frames)
    };

    let (left, right) = deinterleave(&audio);
    RenderedStereoAudio::new(SAMPLE_RATE, left, right)
}

pub(crate) fn render_preset_ear_signals(
    preset: &Preset,
    duration_secs: f32,
) -> RenderedStereoAudio {
    render_preset_ear_signals_with_seed_plan(
        preset,
        duration_secs,
        None,
        EnvironmentRenderRevision::LegacyDspPlusSyntheticRirV1,
    )
}

fn render_preset_ear_signals_with_seed_plan(
    preset: &Preset,
    duration_secs: f32,
    seed_plan: Option<EvaluationSeedPlan>,
    environment_render_revision: EnvironmentRenderRevision,
) -> RenderedStereoAudio {
    let rendered = render_preset_stereo_dry_with_seed_plan(preset, duration_secs, seed_plan);
    if environment_render_revision == EnvironmentRenderRevision::DspOnlyV2 {
        return rendered;
    }
    if preset.room.uses_image_source() {
        return rendered;
    }
    let env_params = EnvironmentParams::from_index(preset.environment);
    if env_params.is_anechoic() {
        rendered
    } else {
        let rir = match seed_plan {
            Some(plan) => generate_rir_seeded(
                &env_params,
                rendered.sample_rate_hz,
                plan.environment_rir_seed(),
            ),
            None => generate_rir(&env_params, rendered.sample_rate_hz),
        };
        let left = apply_rir(&rendered.left, &rir, env_params.wet_mix);
        let right = apply_rir(&rendered.right, &rir, env_params.wet_mix);
        RenderedStereoAudio::new(rendered.sample_rate_hz, left, right)
    }
}

fn extract_target_lfo_frequency_from_preset(preset: &Preset) -> Option<f64> {
    AssrTransfer::new()
        .summarize_preset_modulation(preset)
        .dominant_modulation_hz
}

fn compute_thalamic_band_shifts_for_arousal(config: &SimulationConfig, arousal: f64) -> [f64; 4] {
    if config.dynamic_candidate() {
        return [0.0; 4];
    }
    if config.physiological_thalamic_gate_enabled {
        let gate = PhysiologicalThalamicGate::new(arousal);
        gate.band_offset_shifts()
    } else if config.thalamic_gate_enabled {
        let gate = ThalamicGate::new(arousal);
        gate.band_offset_shifts()
    } else {
        [0.0; 4]
    }
}

fn validate_arousal_model_config(config: &SimulationConfig) {
    if matches!(config.arousal_model, ArousalModel::Fixed) && config.fixed_arousal.is_none() {
        panic!("invalid SimulationConfig: arousal_model=fixed requires fixed_arousal");
    }
}

pub(crate) fn prepare_canonical_auditory_state(
    preset: &Preset,
    config: &SimulationConfig,
) -> AuditoryPreparedState {
    validate_arousal_model_config(config);
    let rendered_audio = render_preset_ear_signals_with_seed_plan(
        preset,
        config.duration_secs,
        config.seed_policy.evaluation_plan(),
        config.environment_render_revision,
    );
    let sr = rendered_audio.sample_rate_hz as f64;
    let left = rendered_audio.left.clone();
    let right = rendered_audio.right.clone();

    // 4. Cochlear model: tonotopic band-grouped processing.
    let mut filterbank_l = GammatoneFilterbank::new(sr);
    let mut filterbank_r = GammatoneFilterbank::new(sr);
    let (
        bands_l,
        bands_r,
        left_bands,
        right_bands,
        level_diagnostics,
        candidate_left_channels,
        candidate_right_channels,
        candidate_left_bands_decimated,
        candidate_right_bands_decimated,
    ) = if config.model_version == ModelVersion::CandidateV2 {
        let profile = config
            .level_calibration_profile
            .as_ref()
            .expect("CandidateV2 configuration must be validated before auditory preparation");
        let (
            bands_l,
            bands_r,
            candidate_left_channels,
            candidate_right_channels,
            candidate_left_bands_decimated,
            candidate_right_bands_decimated,
        ) = if config.candidate_auditory_feature_revision
            == CandidateAuditoryFeatureRevision::CochlearModulationV1
        {
            let output_l = filterbank_l
                .process_to_calibrated_band_groups_with_channels_revision(
                    &left,
                    profile,
                    true,
                    config.candidate_decimation_revision,
                )
                .expect("validated left calibration profile");
            let output_r = filterbank_r
                .process_to_calibrated_band_groups_with_channels_revision(
                    &right,
                    profile,
                    false,
                    config.candidate_decimation_revision,
                )
                .expect("validated right calibration profile");
            let discard = (config.warmup_discard_secs as f64 * NEURAL_SR) as usize;
            let channel_input =
                |output: &crate::auditory::CalibratedChannelEnvelopeOutput| CochlearChannelInput {
                    center_frequencies_hz: output.channel_center_frequencies_hz.clone(),
                    envelopes: output
                        .channel_envelopes_decimated
                        .iter()
                        .map(|values| values[discard.min(values.len())..].to_vec())
                        .collect(),
                };
            let left_channels = channel_input(&output_l);
            let right_channels = channel_input(&output_r);
            let left_bands_decimated = output_l.band_envelopes_decimated.clone();
            let right_bands_decimated = output_r.band_envelopes_decimated.clone();
            (
                output_l.bands,
                output_r.bands,
                Some(left_channels),
                Some(right_channels),
                left_bands_decimated,
                right_bands_decimated,
            )
        } else {
            let bands_l = filterbank_l
                .process_to_calibrated_band_groups(&left, profile, true)
                .expect("validated left calibration profile");
            let bands_r = filterbank_r
                .process_to_calibrated_band_groups(&right, profile, false)
                .expect("validated right calibration profile");
            (bands_l, bands_r, None, None, None, None)
        };
        let left_bands = bands_l.signals.clone();
        let right_bands = bands_r.signals.clone();
        let band_rms = |bands: &[Vec<f64>; 4]| -> [f64; 4] {
            std::array::from_fn(|band| {
                if bands[band].is_empty() {
                    0.0
                } else {
                    (bands[band].iter().map(|value| value * value).sum::<f64>()
                        / bands[band].len() as f64)
                        .sqrt()
                }
            })
        };
        let side_rms = |bands: &[Vec<f64>; 4]| {
            let count = bands.iter().map(Vec::len).sum::<usize>();
            if count == 0 {
                0.0
            } else {
                (bands
                    .iter()
                    .flatten()
                    .map(|value| value * value)
                    .sum::<f64>()
                    / count as f64)
                    .sqrt()
            }
        };
        let side_peak =
            |bands: &[Vec<f64>; 4]| bands.iter().flatten().copied().fold(0.0_f64, f64::max);
        let raw_rms_l = rms(&left);
        let raw_rms_r = rms(&right);
        let corrected_rms_l =
            calibrated_band_rms(&left, rendered_audio.sample_rate_hz, profile, true)
                .expect("validated left calibration range");
        let corrected_rms_r =
            calibrated_band_rms(&right, rendered_audio.sample_rate_hz, profile, false)
                .expect("validated right calibration range");
        let level_l = profile
            .level_from_rms(corrected_rms_l, true)
            .unwrap_or(f64::NEG_INFINITY);
        let level_r = profile
            .level_from_rms(corrected_rms_r, false)
            .unwrap_or(f64::NEG_INFINITY);
        let levels = StereoLevelValue {
            left: level_l,
            right: level_r,
        };
        let calibrated_levels = match profile.kind {
            CalibrationKind::VirtualReference => (
                Some(levels.clone()),
                None,
                LevelStatus::ValidVirtualReference,
            ),
            CalibrationKind::MeasuredDevice => {
                (None, Some(levels), LevelStatus::ValidMeasuredDevice)
            }
        };
        let silent = corrected_rms_l <= 1e-12 && corrected_rms_r <= 1e-12;
        let renderer_clipped_samples = left
            .iter()
            .chain(right.iter())
            .filter(|sample| !sample.is_finite() || sample.abs() > 1.0)
            .count();
        let peak_l = side_peak(&left_bands);
        let peak_r = side_peak(&right_bands);
        let diagnostics = LevelDiagnostics {
            profile_id: profile.id.clone(),
            profile_hash: profile.hash().expect("validated profile hash"),
            calibration_kind: profile.kind,
            status: if silent {
                LevelStatus::Silence
            } else {
                calibrated_levels.2
            },
            digital_rms_dbfs: StereoLevelValue {
                left: amplitude_to_dbfs(raw_rms_l),
                right: amplitude_to_dbfs(raw_rms_r),
            },
            model_reference_level_db_spl_50_8k: calibrated_levels.0,
            estimated_device_spl_db_50_8k: calibrated_levels.1,
            measurement_uncertainty: profile
                .measurement
                .as_ref()
                .map(|measurement| measurement.uncertainty.clone()),
            model_input_rms: StereoLevelValue {
                left: side_rms(&left_bands),
                right: side_rms(&right_bands),
            },
            model_input_peak: StereoLevelValue {
                left: peak_l,
                right: peak_r,
            },
            model_input_band_rms: StereoBandValues {
                left: band_rms(&left_bands),
                right: band_rms(&right_bands),
            },
            renderer_clipped_samples,
            drive_limit_exceeded: peak_l > CANDIDATE_DRIVE_ABS_LIMIT
                || peak_r > CANDIDATE_DRIVE_ABS_LIMIT,
            fhn_limit_exceeded: false,
        };
        (
            bands_l,
            bands_r,
            left_bands,
            right_bands,
            Some(diagnostics),
            candidate_left_channels,
            candidate_right_channels,
            candidate_left_bands_decimated,
            candidate_right_bands_decimated,
        )
    } else {
        let bands_l = filterbank_l.process_to_band_groups(&left);
        let bands_r = filterbank_r.process_to_band_groups(&right);
        // Frozen LegacyV1 behavior: normalize each ear by its own global maximum.
        let global_max_l = (0..4)
            .map(|b| bands_l.signals[b].iter().copied().fold(0.0_f64, f64::max))
            .fold(0.0, f64::max);
        let global_max_r = (0..4)
            .map(|b| bands_r.signals[b].iter().copied().fold(0.0_f64, f64::max))
            .fold(0.0, f64::max);
        let norm_l = if global_max_l > 1e-10 {
            1.0 / global_max_l
        } else {
            1.0
        };
        let norm_r = if global_max_r > 1e-10 {
            1.0 / global_max_r
        } else {
            1.0
        };
        let left_bands =
            std::array::from_fn(|band| bands_l.signals[band].iter().map(|x| x * norm_l).collect());
        let right_bands =
            std::array::from_fn(|band| bands_r.signals[band].iter().map(|x| x * norm_r).collect());
        (
            bands_l,
            bands_r,
            left_bands,
            right_bands,
            None,
            None,
            None,
            None,
            None,
        )
    };

    // Average energy fractions for display.
    let mut band_energy_fractions = [0.0_f64; 4];
    for b in 0..4 {
        band_energy_fractions[b] =
            (bands_l.energy_fractions[b] + bands_r.energy_fractions[b]) * 0.5;
    }
    let ef_sum: f64 = band_energy_fractions.iter().sum();
    if ef_sum > 1e-30 {
        for ef in &mut band_energy_fractions {
            *ef /= ef_sum;
        }
    }

    // 5b. Spectral brightness from audio FFT (psychoacoustic complement).
    let brightness = spectral_brightness(&left, sr);

    // 5c. Decimate band signals from 48 kHz → 1 kHz for neural models.
    let discard_samples = (config.warmup_discard_secs as f64 * NEURAL_SR) as usize;
    let trim = |signal: &[f64]| -> Vec<f64> {
        let dec = decimate(signal, DECIMATION_FACTOR);
        let skip = discard_samples.min(dec.len());
        dec[skip..].to_vec()
    };
    let trim_decimated = |signal: &[f64]| -> Vec<f64> {
        let skip = discard_samples.min(signal.len());
        signal[skip..].to_vec()
    };

    let mut left_bands_dec: [Vec<f64>; 4] = match candidate_left_bands_decimated {
        Some(bands) => std::array::from_fn(|band| trim_decimated(&bands[band])),
        None => std::array::from_fn(|band| trim(&left_bands[band])),
    };
    let mut right_bands_dec: [Vec<f64>; 4] = match candidate_right_bands_decimated {
        Some(bands) => std::array::from_fn(|band| trim_decimated(&bands[band])),
        None => std::array::from_fn(|band| trim(&right_bands[band])),
    };

    // 5d. (Optional) Cortical Envelope Tracking crossover (Priority 13a).
    let mut cet_slow_left: Option<[Vec<f64>; 4]> = None;
    let mut cet_slow_right: Option<[Vec<f64>; 4]> = None;
    if config.cet_enabled && !config.dynamic_candidate() {
        let mut slow_l: [Vec<f64>; 4] = [vec![], vec![], vec![], vec![]];
        let mut slow_r: [Vec<f64>; 4] = [vec![], vec![], vec![], vec![]];
        for b in 0..4 {
            let mut xover_l = ButterworthCrossover::cet_default(NEURAL_SR);
            let mut xover_r = ButterworthCrossover::cet_default(NEURAL_SR);
            let (sl, fl) = xover_l.process_signal(&left_bands_dec[b]);
            let (sr_l, fr) = xover_r.process_signal(&right_bands_dec[b]);
            left_bands_dec[b] = fl;
            right_bands_dec[b] = fr;
            slow_l[b] = sl;
            slow_r[b] = sr_l;
        }
        cet_slow_left = Some(slow_l);
        cet_slow_right = Some(slow_r);
    }

    // 5e. (Optional) ASSR attenuation on AC component only.
    let mut assr_effective_gain = None;
    if config.assr_enabled && !config.dynamic_candidate() {
        let assr = AssrTransfer::new();
        let assr_summary = assr.summarize_preset_modulation(preset);
        let assr_mod = assr_summary.effective_amplitude_gain.unwrap_or(1.0);
        assr_effective_gain = assr_summary.effective_amplitude_gain;
        if assr_mod < 1.0 - 1e-10 {
            for bands in [&mut left_bands_dec, &mut right_bands_dec] {
                for band in bands.iter_mut() {
                    let n = band.len();
                    if n == 0 {
                        continue;
                    }
                    let mean = band.iter().sum::<f64>() / n as f64;
                    for sample in band.iter_mut() {
                        let ac = *sample - mean;
                        *sample = mean + ac * assr_mod;
                    }
                }
            }
        }
    }

    // 5f. Recombine CET slow path and build envelope reference.
    let cet_envelope_ref: Option<Vec<f64>> =
        if let (Some(slow_l), Some(slow_r)) = (&cet_slow_left, &cet_slow_right) {
            for b in 0..4 {
                for i in 0..left_bands_dec[b].len() {
                    left_bands_dec[b][i] += slow_l[b][i];
                }
                for i in 0..right_bands_dec[b].len() {
                    right_bands_dec[b][i] += slow_r[b][i];
                }
            }
            let n_env = slow_l[0].len();
            let mut env = vec![0.0_f64; n_env];
            for b in 0..4 {
                let w = (bands_l.energy_fractions[b] + bands_r.energy_fractions[b]) * 0.5;
                if w < 1e-10 {
                    continue;
                }
                for i in 0..n_env {
                    env[i] += w * 0.5 * (slow_l[b][i] + slow_r[b][i]);
                }
            }
            Some(env)
        } else {
            None
        };

    // 5g. Thalamic gating control signals.
    let arousal_estimate = if config.dynamic_candidate() {
        crate::auditory::ArousalEstimate {
            value: config.fixed_arousal.unwrap_or(0.5),
            source: ArousalSource::Fixed,
        }
    } else {
        estimate_arousal(
            preset,
            brightness,
            config.arousal_model,
            config.fixed_arousal,
        )
    };
    let arousal = arousal_estimate.value;

    let thalamic_band_shifts = compute_thalamic_band_shifts_for_arousal(config, arousal);

    AuditoryPreparedState {
        rendered_audio,
        left_bands_dec,
        right_bands_dec,
        left_energy: bands_l.energy_fractions,
        right_energy: bands_r.energy_fractions,
        band_energy_fractions,
        cet_envelope_ref,
        brightness,
        arousal,
        arousal_source: arousal_estimate.source,
        thalamic_band_shifts,
        target_lfo_freq: if config.dynamic_candidate() {
            None
        } else {
            extract_target_lfo_frequency_from_preset(preset)
        },
        assr_effective_gain,
        level_diagnostics,
        candidate_left_channels,
        candidate_right_channels,
    }
}

pub(crate) fn run_canonical_cortical_stage(
    auditory: &AuditoryPreparedState,
    config: &SimulationConfig,
) -> CanonicalCorticalStageOutput {
    if config.dynamic_candidate() {
        let snapshot = config
            .candidate_dynamics
            .as_ref()
            .unwrap()
            .snapshot(config.brain_type);
        let (response, input_diagnostics) = if let Some(revision) = config.candidate_input_drive_revision {
            let (response, diagnostics) = input_drive::simulate(
                auditory.candidate_left_channels.as_ref().unwrap(),
                auditory.candidate_right_channels.as_ref().unwrap(), &snapshot,
                auditory.arousal, config.seed_policy.evaluation_plan().unwrap(),
                config.warmup_discard_secs as f64, NEURAL_SR, revision,
            ).expect("validated candidate input drive");
            (response, Some(diagnostics))
        } else {
        let response = candidate_dynamics::simulate(
            auditory.candidate_left_channels.as_ref().unwrap(),
            auditory.candidate_right_channels.as_ref().unwrap(),
            &snapshot,
            auditory.arousal,
            config.seed_policy.evaluation_plan().unwrap(),
            config.warmup_discard_secs as f64,
        );
            (response, None)
        };
        let bilateral = response.bilateral_adapter();
        let valid = response.valid_start_sample..response.valid_end_sample;
        let eeg = &bilateral.combined.eeg[valid];
        // Existing FHN activity readout and goal weights are provisional until P-08.
        // It consumes only the new WC output; no legacy cortical simulation occurs.
        let input: Vec<_> = eeg
            .iter()
            .map(|x| x * candidate_dynamics::FHN_READOUT_GAIN)
            .collect();
        let fhn =
            FhnModel::new(NEURAL_SR).simulate(&input, candidate_dynamics::FHN_READOUT_INPUT_SCALE);
        let performance = PerformanceVector::compute(eeg, &[], NEURAL_SR, None);
        return CanonicalCorticalStageOutput {
            bilateral,
            fhn,
            performance,
            candidate_dynamic: Some(response),
            candidate_input_drive: input_diagnostics,
            fhn_limit_exceeded: false,
        };
    }
    let neural_params = config.brain_type.params();
    let mut bilateral = config.brain_type.bilateral_params();
    for b in 0..4 {
        if auditory.thalamic_band_shifts[b].abs() > 1e-10 {
            bilateral.left.band_offsets[b] += auditory.thalamic_band_shifts[b];
            bilateral.right.band_offsets[b] += auditory.thalamic_band_shifts[b];
        }
    }

    let fast_inhib = FastInhibParams {
        g_fast_gain: neural_params.jansen_rit.g_fast_gain,
        g_fast_rate: neural_params.jansen_rit.g_fast_rate,
        c5: neural_params.jansen_rit.c5,
        c6: neural_params.jansen_rit.c6,
        c7: neural_params.jansen_rit.c7,
    };

    let (b_slow_gain, b_slow_rate, c_slow) = if config.cet_enabled {
        (config.cet_b_slow_gain, config.cet_b_slow_rate, 30.0)
    } else {
        (0.0, 0.0, 0.0)
    };

    let bilateral_result = simulate_bilateral_with_seed_plan(
        &auditory.left_bands_dec,
        &auditory.right_bands_dec,
        &auditory.left_energy,
        &auditory.right_energy,
        &bilateral,
        neural_params.jansen_rit.c,
        neural_params.jansen_rit.input_scale,
        NEURAL_SR,
        &fast_inhib,
        neural_params.jansen_rit.v0,
        if config.habituation_enabled {
            0.0003
        } else {
            0.0
        },
        if config.habituation_enabled {
            0.0001
        } else {
            0.0
        },
        if config.stochastic_jr_enabled {
            config.jr_stochastic_sigma
        } else {
            0.0
        },
        b_slow_gain,
        b_slow_rate,
        c_slow,
        auditory.arousal,
        config.seed_policy.evaluation_plan(),
        if config.model_version == ModelVersion::CandidateV2 {
            CorticalAmplitudeMode::CalibratedV1
        } else {
            CorticalAmplitudeMode::LegacyNormalized
        },
    );

    let jr_result = &bilateral_result.combined;
    let fhn = FhnModel::with_params(
        NEURAL_SR,
        neural_params.fhn.a,
        neural_params.fhn.b,
        neural_params.fhn.epsilon,
        neural_params.fhn.time_scale,
    );
    let (fhn_input, fhn_limit_exceeded): (Vec<f64>, bool) =
        if config.model_version == ModelVersion::CandidateV2 {
            let fhn_gain = config.candidate_fhn_eeg_gain();
            let exceeded = jr_result
                .eeg
                .iter()
                .any(|value| !value.is_finite() || (value * fhn_gain).abs() > FHN_INPUT_ABS_LIMIT);
            (
                jr_result.eeg.iter().map(|value| value * fhn_gain).collect(),
                exceeded,
            )
        } else {
            let mut abs_values: Vec<f64> = jr_result.eeg.iter().map(|x| x.abs()).collect();
            abs_values.sort_unstable_by(|a, b| a.partial_cmp(b).unwrap());
            let p95_idx = (abs_values.len() as f64 * 0.95) as usize;
            let p95 = abs_values[p95_idx.min(abs_values.len() - 1)];
            let scale = if p95 > 1e-10 { 1.0 / p95 } else { 1.0 };
            (
                jr_result
                    .eeg
                    .iter()
                    .map(|x| (x * scale).clamp(-3.0, 3.0))
                    .collect(),
                false,
            )
        };
    let fhn_result = fhn.simulate(&fhn_input, neural_params.fhn.input_scale);

    let eeg_mean = jr_result.eeg.iter().sum::<f64>() / jr_result.eeg.len() as f64;
    let eeg_detrended: Vec<f64> = jr_result.eeg.iter().map(|x| x - eeg_mean).collect();
    let performance = PerformanceVector::compute_with_envelope(
        &eeg_detrended,
        &jr_result.fast_inhib_trace,
        NEURAL_SR,
        auditory.target_lfo_freq,
        auditory.cet_envelope_ref.as_deref(),
    );

    CanonicalCorticalStageOutput {
        candidate_dynamic: None,
        candidate_input_drive: None,
        bilateral: bilateral_result,
        fhn: fhn_result,
        performance,
        fhn_limit_exceeded,
    }
}

fn compute_neural_score(goal: &Goal, cortical: &CanonicalCorticalStageOutput) -> f64 {
    goal.evaluate_full(
        &cortical.fhn,
        &cortical.bilateral.combined,
        cortical.bilateral.alpha_asymmetry,
        cortical.performance.plv,
        cortical.performance.envelope_plv,
    )
}

fn compute_scalar_score(
    goal: &Goal,
    config: &SimulationConfig,
    cortical: &CanonicalCorticalStageOutput,
    acoustic: Option<&AcousticScoreResult>,
) -> f64 {
    let neural_score = compute_neural_score(goal, cortical);
    if !config.acoustic_score_fusion_enabled {
        return neural_score;
    }
    if let Some(acoustic) = acoustic {
        if let Some(fused) = goal.evaluate_with_acoustic_fusion(neural_score, acoustic) {
            return fused.fused_score;
        }
    }
    neural_score
}

fn compute_candidate_research_forty_hz_score(cortical: &CanonicalCorticalStageOutput) -> f64 {
    let peak_term = cortical
        .bilateral
        .combined
        .band_powers
        .normalized()
        .gamma
        .clamp(0.0, 1.0);
    let plv_term = cortical.performance.plv.unwrap_or(0.0).clamp(0.0, 1.0);
    let envelope_term = cortical
        .performance
        .envelope_plv
        .unwrap_or(0.0)
        .clamp(0.0, 1.0);
    let freq_term = (cortical.bilateral.combined.dominant_freq / 40.0).clamp(0.0, 1.0);
    (0.35 * plv_term + 0.25 * envelope_term + 0.20 * peak_term + 0.20 * freq_term).clamp(0.0, 1.0)
}

fn compute_product_acoustic_score(acoustic: Option<&AcousticScoreResult>) -> Option<f64> {
    let acoustic = acoustic?;
    let privacy = acoustic.speech_privacy?;
    let intelligibility = acoustic.intelligibility_proxy?;
    let features = &acoustic.features;
    let comfort_lufs = features
        .lufs_asymmetry_lu
        .map(|v| (1.0 - (v / 2.0)).clamp(0.0, 1.0))
        .unwrap_or(0.5);
    let comfort_peak = features
        .true_peak_dbfs
        .map(|v| (1.0 - ((v + 6.0) / 6.0).max(0.0)).clamp(0.0, 1.0))
        .unwrap_or(0.5);
    let comfort = 0.5 * comfort_lufs + 0.5 * comfort_peak;
    let masking = (0.7 * privacy + 0.3 * (1.0 - intelligibility)).clamp(0.0, 1.0);
    Some((0.65 * masking + 0.35 * comfort).clamp(0.0, 1.0))
}

fn max_abs_slope(sweep: &[ArousalSweepPoint]) -> f64 {
    if sweep.len() < 2 {
        return 0.0;
    }
    let mut sorted = sweep.to_vec();
    sorted.sort_by(|a, b| {
        a.arousal
            .partial_cmp(&b.arousal)
            .unwrap_or(std::cmp::Ordering::Equal)
    });
    let mut max_abs = 0.0_f64;
    for pair in sorted.windows(2) {
        let dx = (pair[1].arousal - pair[0].arousal).max(1e-9);
        let slope = (pair[1].score - pair[0].score) / dx;
        max_abs = max_abs.max(slope.abs());
    }
    max_abs
}

fn diagnostic_score_at_arousal(
    goal: &Goal,
    config: &SimulationConfig,
    auditory: &AuditoryPreparedState,
    acoustic_score: Option<&AcousticScoreResult>,
    arousal: f64,
) -> f64 {
    let mut sweep_auditory = auditory.clone();
    sweep_auditory.arousal = arousal.clamp(0.0, 1.0);
    sweep_auditory.thalamic_band_shifts =
        compute_thalamic_band_shifts_for_arousal(config, sweep_auditory.arousal);
    let sweep_cortical = run_canonical_cortical_stage(&sweep_auditory, config);
    compute_scalar_score(goal, config, &sweep_cortical, acoustic_score)
}

fn local_derivative_at_arousal(
    goal: &Goal,
    config: &SimulationConfig,
    auditory: &AuditoryPreparedState,
    acoustic_score: Option<&AcousticScoreResult>,
    estimated_arousal: f64,
) -> f64 {
    let delta = 0.05_f64;
    let center = estimated_arousal.clamp(0.0, 1.0);
    let left = (center - delta).max(0.0);
    let right = (center + delta).min(1.0);

    if (right - left).abs() < 1e-12 {
        return 0.0;
    }

    if center <= delta {
        let s0 = diagnostic_score_at_arousal(goal, config, auditory, acoustic_score, center);
        let s1 = diagnostic_score_at_arousal(goal, config, auditory, acoustic_score, right);
        return (s1 - s0) / (right - center).max(1e-9);
    }

    if center >= 1.0 - delta {
        let s0 = diagnostic_score_at_arousal(goal, config, auditory, acoustic_score, left);
        let s1 = diagnostic_score_at_arousal(goal, config, auditory, acoustic_score, center);
        return (s1 - s0) / (center - left).max(1e-9);
    }

    let s_left = diagnostic_score_at_arousal(goal, config, auditory, acoustic_score, left);
    let s_right = diagnostic_score_at_arousal(goal, config, auditory, acoustic_score, right);
    (s_right - s_left) / (right - left).max(1e-9)
}

fn measure_rendered_assr(
    auditory: &AuditoryPreparedState,
    cortical: &CanonicalCorticalStageOutput,
    config: &SimulationConfig,
    features: &CandidateStimulusFeaturesV1,
) -> Vec<AssrAnalysis> {
    let targets: Vec<_> = features
        .peaks
        .iter()
        .filter(|p| {
            p.status == crate::auditory::candidate_features_v1::ModulationPeakStatusV1::Reliable
        })
        .map(|p| AssrTarget {
            frequency_hz: p.frequency_hz,
            origin: TargetOrigin::AudioPeak,
        })
        .collect();
    let mut analysis_config = AssrAnalysisConfig::default();
    let sides = [
        ("left", auditory.candidate_left_channels.as_ref().unwrap()),
        ("right", auditory.candidate_right_channels.as_ref().unwrap()),
    ];
    analysis_config.family_comparisons =
        (sides.iter().map(|(_, x)| x.envelopes.len()).sum::<usize>() * targets.len()).max(1);
    let mut results = Vec::new();
    for (ear, channels) in sides {
        // Preserve every channel: no cancellation across ears or carrier groups.
        for (index, (reference, carrier)) in channels
            .envelopes
            .iter()
            .zip(&channels.center_frequencies_hz)
            .enumerate()
        {
            let response = match &cortical.candidate_dynamic {
                Some(dynamic) => {
                    if ear == "left" {
                        &dynamic.left.response
                    } else {
                        &dynamic.right.response
                    }
                }
                None => &cortical.bilateral.combined.eeg,
            };
            assert_eq!(reference.len(), response.len(), "P-05A signal alignment");
            let start = ((analysis_config.pipeline_start_guard_secs * NEURAL_SR) as usize)
                .min(reference.len());
            let end = reference
                .len()
                .saturating_sub(
                    (analysis_config.pipeline_end_guard_secs * NEURAL_SR).ceil() as usize
                )
                .max(start);
            let trials = [AssrTrial {
                id: "single_pipeline_realization",
                reference,
                response: Some(response),
                valid: start..end,
                time_origin_secs: config.warmup_discard_secs as f64,
                independent: false,
                timing_markers: None,
            }];
            let id = format!("{ear}_cochlear_{index}");
            let input = AssrInput {
                reference_id: &id,
                ear,
                carrier_hz: Some(*carrier),
                level_profile_id: Some(&config.level_calibration_profile.as_ref().unwrap().id),
                sample_rate_hz: NEURAL_SR,
                response_source: if config.dynamic_candidate() {
                    ResponseSource::CandidateDynamic
                } else {
                    ResponseSource::LegacyModel
                },
                response_unit: if config.dynamic_candidate() {
                    candidate_dynamics::OUTPUT_UNIT
                } else {
                    "calibrated_model_eeg"
                },
                targets: &targets,
                trials: &trials,
            };
            results.push(
                assr_analysis::analyze_assr(&input, &analysis_config)
                    .expect("validated canonical ASSR input"),
            );
        }
    }
    results
}

fn build_scientific_diagnostics(
    goal: &Goal,
    config: &SimulationConfig,
    auditory: &AuditoryPreparedState,
    cortical: &CanonicalCorticalStageOutput,
    acoustic_score: Option<&AcousticScoreResult>,
    estimated_score: f64,
) -> ScientificDiagnostics {
    let spectral_signal = match &cortical.candidate_dynamic {
        Some(response) => {
            &cortical.bilateral.combined.eeg[response.valid_start_sample..response.valid_end_sample]
        }
        None => &cortical.bilateral.combined.eeg[..],
    };
    let spectral_parameterization = aperiodic::parameterize_signal_psd(
        spectral_signal,
        NEURAL_SR,
        DIAGNOSTIC_PSD_MIN_HZ,
        DIAGNOSTIC_PSD_MAX_HZ,
    );
    let assr = diagnostics_for_modulation(
        AssrModulationSummary {
            dominant_modulation_hz: auditory.target_lfo_freq,
            effective_amplitude_gain: auditory.assr_effective_gain,
        },
        config.assr_enabled && !config.dynamic_candidate(),
    );
    let spectral_tilt_db_per_oct = acoustic_score
        .and_then(|a| a.features.spectral_tilt_db_per_oct)
        .or_else(|| extract_features_v1(&auditory.rendered_audio).spectral_tilt_db_per_oct);
    let candidate_features = Some(extract_candidate_auditory_features(
        &auditory.left_bands_dec,
        &auditory.right_bands_dec,
        auditory.band_energy_fractions,
        auditory.brightness,
        spectral_tilt_db_per_oct,
        auditory.arousal,
        auditory.arousal_source,
        NEURAL_SR,
    ));
    let candidate_cortical_response =
        if config.model_version == ModelVersion::CandidateV2 && !config.dynamic_candidate() {
            candidate_features.as_ref().map(|candidate| {
                simulate_candidate_v2(
                    &candidate.temporal_modulation,
                    &candidate.latent_state,
                    &config.brain_type,
                )
            })
        } else {
            None
        };
    let candidate_stimulus_features_v1 = if config.model_version == ModelVersion::CandidateV2
        && config.candidate_auditory_feature_revision
            == CandidateAuditoryFeatureRevision::CochlearModulationV1
    {
        auditory
            .candidate_left_channels
            .as_ref()
            .zip(auditory.candidate_right_channels.as_ref())
            .map(|(left, right)| {
                let level = auditory.level_diagnostics.as_ref().map(|diagnostics| {
                    let reported = diagnostics
                        .model_reference_level_db_spl_50_8k
                        .as_ref()
                        .or(diagnostics.estimated_device_spl_db_50_8k.as_ref());
                    LevelFeatureView {
                        profile_id: diagnostics.profile_id.clone(),
                        left_model_input_rms: diagnostics.model_input_rms.left,
                        right_model_input_rms: diagnostics.model_input_rms.right,
                        left_level_db: reported.map(|value| value.left),
                        right_level_db: reported.map(|value| value.right),
                    }
                });
                extract_candidate_stimulus_features_v1(
                    left,
                    right,
                    NEURAL_SR,
                    level,
                    auditory.arousal,
                    auditory.arousal_source,
                )
            })
    } else {
        None
    };
    let candidate_modulation_routing_v1 = candidate_stimulus_features_v1
        .as_ref()
        .map(route_candidate_modulation_v1);

    let mut sweep = Vec::with_capacity(AROUSAL_SWEEP_GRID.len());
    for arousal in AROUSAL_SWEEP_GRID {
        let sweep_score =
            diagnostic_score_at_arousal(goal, config, auditory, acoustic_score, arousal);
        sweep.push(ArousalSweepPoint {
            arousal,
            score: if sweep_score.is_finite() {
                sweep_score
            } else {
                0.0
            },
        });
    }
    let local_derivative =
        local_derivative_at_arousal(goal, config, auditory, acoustic_score, auditory.arousal);
    let max_abs_slope = max_abs_slope(&sweep);
    let mut min_score = f64::INFINITY;
    let mut max_score = f64::NEG_INFINITY;
    for point in &sweep {
        min_score = min_score.min(point.score);
        max_score = max_score.max(point.score);
    }
    let score_span = if min_score.is_finite() && max_score.is_finite() {
        (max_score - min_score).max(0.0)
    } else {
        0.0
    };

    let rendered_assr_v1 =
        (config.assr_analysis_enabled || config.dynamic_candidate()).then(|| {
            measure_rendered_assr(
                auditory,
                cortical,
                config,
                candidate_stimulus_features_v1.as_ref().unwrap(),
            )
        });
    ScientificDiagnostics {
        candidate_dynamic: cortical.candidate_dynamic.clone(),
        candidate_input_drive: cortical.candidate_input_drive.clone(),
        rendered_assr_v1,
        spectral_parameterization,
        assr,
        arousal_sensitivity: ArousalSensitivityDiagnostics {
            estimated_arousal: auditory.arousal,
            estimated_score,
            sweep,
            local_derivative: if local_derivative.is_finite() {
                local_derivative
            } else {
                0.0
            },
            max_abs_slope: if max_abs_slope.is_finite() {
                max_abs_slope
            } else {
                0.0
            },
            score_span,
        },
        candidate_auditory_features: candidate_features,
        candidate_cortical_response,
        candidate_stimulus_features_v1,
        candidate_modulation_routing_v1,
    }
}

/// Canonical detailed evaluation path used by the human-facing `evaluate`
/// command. Returns the same scalar summary as `evaluate_preset()` plus the
/// full neural results needed for diagnosis, without re-running a second
/// shadow pipeline from `main.rs`.
pub fn evaluate_preset_detailed(
    preset: &Preset,
    goal: &Goal,
    config: &SimulationConfig,
) -> DetailedSimulationResult {
    try_evaluate_preset_detailed(preset, goal, config)
        .unwrap_or_else(|error| panic!("evaluation failed: {error}"))
}

pub fn try_evaluate_preset_detailed(
    preset: &Preset,
    goal: &Goal,
    config: &SimulationConfig,
) -> Result<DetailedSimulationResult, EvaluationError> {
    validate_evaluation_config(config)?;
    let result = evaluate_preset_detailed_internal(preset, goal, config, true)?;
    validate_candidate_result(&result, config)?;
    Ok(result)
}

fn evaluate_preset_detailed_internal(
    preset: &Preset,
    goal: &Goal,
    config: &SimulationConfig,
    include_scientific_diagnostics: bool,
) -> Result<DetailedSimulationResult, EvaluationError> {
    validate_arousal_model_config(config);
    validate_analysis_window(config.duration_secs, config.warmup_discard_secs)
        .unwrap_or_else(|message| panic!("invalid SimulationConfig: {message}"));
    if config.acoustic_score_fusion_enabled && !config.acoustic_scoring_enabled {
        panic!("invalid SimulationConfig: acoustic score fusion requires acoustic scoring");
    }
    // Priority 28 Phase 2 invariants — see `acoustic_constraints_enabled`
    // doc comment. Constraints need the comfort metrics to compute the
    // violation, and they cannot coexist with fusion (double-count).
    if config.acoustic_constraints_enabled && !config.acoustic_scoring_enabled {
        panic!("invalid SimulationConfig: acoustic constraints require acoustic scoring");
    }
    if config.acoustic_constraints_enabled && config.acoustic_score_fusion_enabled {
        panic!(
            "invalid SimulationConfig: acoustic constraints are incompatible with acoustic score fusion (would double-count comfort)"
        );
    }
    if config.scoring_profile == ScoringProfile::ProductAcoustic && !config.acoustic_scoring_enabled
    {
        panic!("invalid SimulationConfig: product_acoustic scoring requires acoustic scoring");
    }
    let auditory = prepare_canonical_auditory_state(preset, config);
    if config.dynamic_candidate() && config.candidate_input_drive_revision.is_some() {
        for channels in [&auditory.candidate_left_channels, &auditory.candidate_right_channels] {
            input_drive::validate_channels(channels.as_ref().ok_or_else(||
                EvaluationError::new("missing candidate input channels"))?, NEURAL_SR)
                .map_err(EvaluationError::new)?;
        }
        validate_candidate_level_diagnostics(auditory.level_diagnostics.as_ref().ok_or_else(||
            EvaluationError::new("missing candidate level diagnostics"))?, config)?;
    }
    let mut acoustic_score = config
        .acoustic_scoring_enabled
        .then(|| extract_score_result_v1(&auditory.rendered_audio));
    if let Some(payload) = acoustic_score.as_mut() {
        payload.features.source_balance_db_range = Some(compute_source_balance_db_range(preset));
        payload.features.active_source_count = Some(compute_active_source_count(preset));
    }
    let acoustic_render = config
        .acoustic_scoring_enabled
        .then(|| auditory.rendered_audio.clone());

    let cortical = run_canonical_cortical_stage(&auditory, config);
    let jr_result = &cortical.bilateral.combined;

    // 9. Score: neural model + asymmetry penalty + carrier PLV bonus + envelope PLV bonus.
    let neural_score = compute_neural_score(goal, &cortical);
    let score = compute_scalar_score(goal, config, &cortical, acoustic_score.as_ref());
    if config.acoustic_score_fusion_enabled {
        if let Some(acoustic) = acoustic_score.as_mut() {
            if let Some(fused) = goal.evaluate_with_acoustic_fusion(neural_score, acoustic) {
                acoustic.acoustic_goal_score = Some(fused.acoustic_goal_score);
                acoustic.comfort_score = Some(fused.comfort_score);
                acoustic.legacy_nmm_score = Some(neural_score);
                acoustic.fused_score_preview = Some(fused.fused_score);
            }
        }
    }
    let scientific_diagnostics = if include_scientific_diagnostics {
        Some(build_scientific_diagnostics(
            goal,
            config,
            &auditory,
            &cortical,
            acoustic_score.as_ref(),
            score,
        ))
    } else {
        None
    };
    let candidate_research_v2 = match goal.kind() {
        crate::scoring::GoalKind::Ignition if !config.dynamic_candidate() => {
            Some(compute_candidate_research_forty_hz_score(&cortical))
        }
        _ => None,
    };
    let product_acoustic = compute_product_acoustic_score(acoustic_score.as_ref());
    let multi_score = MultiScoreResult {
        candidate_dynamic: config.dynamic_candidate().then_some(score),
        legacy_v1_neural: (!config.dynamic_candidate()).then_some(neural_score),
        legacy_v1_fused: if config.acoustic_score_fusion_enabled && !config.dynamic_candidate() {
            Some(score)
        } else {
            None
        },
        candidate_research_v2,
        product_acoustic,
    };
    let active_score = match config.scoring_profile {
        ScoringProfile::LegacyV1 => score,
        ScoringProfile::CandidateResearchV2 => {
            multi_score.candidate_research_v2.unwrap_or_else(|| {
                panic!(
                    "selected CandidateResearchV2 profile unavailable for goal {}",
                    goal.kind()
                )
            })
        }
        ScoringProfile::ProductAcoustic => multi_score.product_acoustic.unwrap_or_else(|| {
            panic!("selected ProductAcoustic profile unavailable for current evaluation inputs")
        }),
    };
    let norm_bands = jr_result.band_powers.normalized();

    let mut level_diagnostics = auditory.level_diagnostics.clone();
    if let Some(levels) = level_diagnostics.as_mut() {
        levels.fhn_limit_exceeded = cortical.fhn_limit_exceeded;
    }
    let summary = SimulationResult {
        model_signature: config.model_signature(),
        score: active_score,
        multi_score,
        fhn_firing_rate: cortical.fhn.firing_rate,
        fhn_isi_cv: cortical.fhn.isi_cv,
        dominant_freq: jr_result.dominant_freq,
        delta_power: norm_bands.delta,
        theta_power: norm_bands.theta,
        alpha_power: norm_bands.alpha,
        beta_power: norm_bands.beta,
        gamma_power: norm_bands.gamma,
        brightness: auditory.brightness,
        band_energy_fractions: auditory.band_energy_fractions,
        left_dominant_freq: cortical.bilateral.left_dominant_freq,
        right_dominant_freq: cortical.bilateral.right_dominant_freq,
        alpha_asymmetry: cortical.bilateral.alpha_asymmetry,
        performance: cortical.performance,
        scientific_diagnostics,
        acoustic_score,
        level_diagnostics,
    };

    Ok(DetailedSimulationResult {
        summary,
        fhn: cortical.fhn,
        bilateral: cortical.bilateral,
        acoustic_render,
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::f64::consts::PI;

    fn calibrated_candidate_config() -> SimulationConfig {
        SimulationConfig {
            duration_secs: 2.1,
            model_version: ModelVersion::CandidateV2,
            candidate_dynamics: None, // Frozen pre-P-04 compatibility case.
            scoring_profile: ScoringProfile::LegacyV1,
            seed_policy: SeedPolicy::domain_separated(
                42,
                crate::reproducibility::SeedPanel::Direct,
                0,
            ),
            level_calibration_profile: Some(LevelCalibrationProfile::virtual_reference_v1()),
            assr_enabled: false,
            thalamic_gate_enabled: false,
            cet_enabled: false,
            ..SimulationConfig::default()
        }
    }

    fn calibrated_test_preset() -> Preset {
        serde_json::from_str(include_str!("../presets/isolation_normal_clean.json")).unwrap()
    }

    #[test]
    fn candidate_requires_profile_and_legacy_rejects_one() {
        let preset = calibrated_test_preset();
        let goal = Goal::new(GoalKind::Focus);
        let mut candidate = calibrated_candidate_config();
        candidate.level_calibration_profile = None;
        assert!(try_evaluate_preset(&preset, &goal, &candidate)
            .err()
            .unwrap()
            .to_string()
            .contains("requires an explicit"));
        let legacy = SimulationConfig {
            duration_secs: 2.1,
            level_calibration_profile: Some(LevelCalibrationProfile::virtual_reference_v1()),
            ..SimulationConfig::default()
        };
        assert!(try_evaluate_preset(&preset, &goal, &legacy)
            .err()
            .unwrap()
            .to_string()
            .contains("legacy_v1 cannot"));
    }

    #[test]
    fn candidate_master_gain_doubling_reaches_model_as_six_db() {
        let config = calibrated_candidate_config();
        let mut quiet = calibrated_test_preset();
        quiet.master_gain = 0.25;
        let mut loud = quiet.clone();
        loud.master_gain = 0.5;
        let quiet_state = prepare_canonical_auditory_state(&quiet, &config);
        let loud_state = prepare_canonical_auditory_state(&loud, &config);
        let quiet_peak = quiet_state.level_diagnostics.unwrap().model_input_peak.left;
        let loud_peak = loud_state.level_diagnostics.unwrap().model_input_peak.left;
        let difference_db = 20.0 * (loud_peak / quiet_peak).log10();
        assert!(
            (difference_db - 6.020_599_913).abs() < 0.05,
            "{difference_db}"
        );
    }

    #[test]
    fn candidate_profile_asymmetry_survives_the_auditory_pipeline() {
        let preset = calibrated_test_preset();
        let baseline_config = calibrated_candidate_config();
        let baseline = prepare_canonical_auditory_state(&preset, &baseline_config)
            .level_diagnostics
            .unwrap();
        let mut asymmetric_config = baseline_config.clone();
        let profile = asymmetric_config
            .level_calibration_profile
            .as_mut()
            .unwrap();
        for point in &mut profile.frequency_response {
            point.left_offset_db += 6.0;
        }
        let asymmetric = prepare_canonical_auditory_state(&preset, &asymmetric_config)
            .level_diagnostics
            .unwrap();
        let left_change =
            20.0 * (asymmetric.model_input_peak.left / baseline.model_input_peak.left).log10();
        let right_change =
            20.0 * (asymmetric.model_input_peak.right / baseline.model_input_peak.right).log10();
        assert!((left_change - 6.0).abs() < 0.05, "{left_change}");
        assert!(right_change.abs() < 0.05, "{right_change}");
    }

    #[test]
    fn measured_profile_uses_device_label_and_exports_uncertainty() {
        let preset = calibrated_test_preset();
        let goal = Goal::new(GoalKind::Isolation);
        let mut config = calibrated_candidate_config();
        let profile = config.level_calibration_profile.as_mut().unwrap();
        profile.id = "measured-fixture-v1".to_string();
        profile.kind = CalibrationKind::MeasuredDevice;
        profile.reference_point =
            crate::level_calibration::AcousticReferencePoint::EarReferencePoint;
        profile.measurement = Some(crate::level_calibration::MeasurementMetadata {
            device_id: "fixture-headphones".to_string(),
            output_chain_id: "fixture-dac".to_string(),
            volume_setting: "42/100".to_string(),
            method: "fixture coupler measurement".to_string(),
            equipment: "fixture artificial ear".to_string(),
            measured_at: "2026-09-17".to_string(),
            uncertainty: crate::level_calibration::CalibrationUncertainty {
                expanded_uncertainty_db: 1.2,
                coverage_factor: 2.0,
            },
        });

        let result = try_evaluate_preset(&preset, &goal, &config).unwrap();
        let diagnostics = result.level_diagnostics.unwrap();
        assert_eq!(diagnostics.status, LevelStatus::ValidMeasuredDevice);
        assert!(diagnostics.model_reference_level_db_spl_50_8k.is_none());
        assert!(diagnostics.estimated_device_spl_db_50_8k.is_some());
        assert_eq!(
            diagnostics.measurement_uncertainty.unwrap(),
            crate::level_calibration::CalibrationUncertainty {
                expanded_uncertainty_db: 1.2,
                coverage_factor: 2.0,
            }
        );
    }

    #[test]
    fn candidate_drive_is_ordered_at_40_55_70_85_db_spl() {
        let preset = calibrated_test_preset();
        let goal = Goal::new(GoalKind::Isolation);
        let mut drives = Vec::new();
        let mut scores = Vec::new();
        // The preset is about 19 dB below the profile's digital reference;
        // these reference levels therefore place this identical waveform at
        // approximately 40, 55, 70 and 85 dB SPL.
        for reference_level in [59.0, 74.0, 89.0, 104.0] {
            let mut config = calibrated_candidate_config();
            let profile = config.level_calibration_profile.as_mut().unwrap();
            profile.reference_signal.left_level_db_spl = reference_level;
            profile.reference_signal.right_level_db_spl = reference_level;
            profile.valid_range.max_level_db_spl = 110.0;
            let result = try_evaluate_preset(&preset, &goal, &config).unwrap();
            drives.push(
                result
                    .level_diagnostics
                    .as_ref()
                    .unwrap()
                    .model_input_peak
                    .left,
            );
            scores.push(result.score);
        }
        assert!(
            drives.windows(2).all(|pair| pair[0] < pair[1]),
            "{drives:?}"
        );
        assert!(scores.iter().all(|score| score.is_finite()));
        assert!(
            scores
                .windows(2)
                .any(|pair| pair[0].to_bits() != pair[1].to_bits()),
            "{scores:?}"
        );
    }

    #[test]
    fn candidate_reports_silence_and_rejects_profile_level_range_violation() {
        let silence =
            prepare_canonical_auditory_state(&Preset::default(), &calibrated_candidate_config());
        assert_eq!(
            silence.level_diagnostics.unwrap().status,
            LevelStatus::Silence
        );

        let preset = calibrated_test_preset();
        let goal = Goal::new(GoalKind::Isolation);
        let mut config = calibrated_candidate_config();
        let profile = config.level_calibration_profile.as_mut().unwrap();
        profile.valid_range.min_level_db_spl = 55.0;
        let error = try_evaluate_preset(&preset, &goal, &config).err().unwrap();
        assert!(
            error.to_string().contains("outside profile range"),
            "{error}"
        );
    }

    #[test]
    fn candidate_replays_exactly_and_embeds_schema_six_decimation_contract() {
        let preset = calibrated_test_preset();
        let goal = Goal::new(GoalKind::Focus);
        let config = calibrated_candidate_config();
        let first = try_evaluate_preset(&preset, &goal, &config).unwrap();
        let second = try_evaluate_preset(&preset, &goal, &config).unwrap();
        assert_eq!(first.score.to_bits(), second.score.to_bits());
        assert_eq!(first.model_signature, second.model_signature);
        assert_eq!(
            first.model_signature.schema_version,
            ANTIALIAS_DECIMATION_MODEL_SIGNATURE_SCHEMA_VERSION
        );
        assert!(first.model_signature.level_calibration_profile.is_some());
        assert!(first
            .model_signature
            .level_calibration_profile_hash
            .is_some());
        assert_eq!(
            first.model_signature.candidate_auditory_feature_revision,
            Some(CandidateAuditoryFeatureRevision::CochlearModulationV1)
        );
        assert!(first.model_signature.candidate_feature_analysis.is_some());
        assert_eq!(
            first
                .model_signature
                .auditory_decimation
                .as_ref()
                .unwrap()
                .coefficient_blake3,
            crate::auditory::decimation::FIR_COEFFICIENT_BLAKE3
        );
    }

    #[test]
    fn candidate_aborts_when_fixed_drive_limit_is_exceeded() {
        let preset = calibrated_test_preset();
        let goal = Goal::new(GoalKind::Focus);
        let mut config = calibrated_candidate_config();
        let profile = config.level_calibration_profile.as_mut().unwrap();
        profile.reference_signal.left_level_db_spl = 130.0;
        profile.reference_signal.right_level_db_spl = 130.0;
        profile.valid_range.max_level_db_spl = 160.0;
        let error = try_evaluate_preset(&preset, &goal, &config).err().unwrap();
        assert!(error.to_string().contains("drive exceeded"), "{error}");
    }

    fn audio_hash(audio: &RenderedStereoAudio) -> blake3::Hash {
        let mut bytes = Vec::with_capacity((audio.left.len() + audio.right.len()) * 4);
        for sample in audio.left.iter().chain(audio.right.iter()) {
            bytes.extend_from_slice(&sample.to_bits().to_le_bytes());
        }
        blake3::hash(&bytes)
    }

    fn seeded_noise_preset() -> Preset {
        let mut preset = Preset::default();
        preset.anchor_volume = 0.0;
        preset.objects[0].active = true;
        preset.objects[0].volume = 0.8;
        preset.objects[0].color = 2;
        preset
    }

    #[test]
    fn seeded_audio_hash_replays_and_changes_with_replicate() {
        let preset = seeded_noise_preset();
        let tree = crate::reproducibility::SeedTreeV1::new(42);
        let first_plan = tree.evaluation(crate::reproducibility::SeedPanel::Direct, 0);
        let second_plan = tree.evaluation(crate::reproducibility::SeedPanel::Direct, 1);
        let first = render_preset_stereo_dry_with_seed_plan(&preset, 0.1, Some(first_plan));
        let replay = render_preset_stereo_dry_with_seed_plan(&preset, 0.1, Some(first_plan));
        let second = render_preset_stereo_dry_with_seed_plan(&preset, 0.1, Some(second_plan));
        assert_eq!(audio_hash(&first), audio_hash(&replay));
        assert_ne!(audio_hash(&first), audio_hash(&second));
    }

    #[test]
    fn inactive_object_does_not_shift_existing_seeded_audio_streams() {
        let preset = seeded_noise_preset();
        let mut with_inactive_object = preset.clone();
        with_inactive_object.objects[7].active = false;
        with_inactive_object.objects[7].volume = 0.93;
        with_inactive_object.objects[7].color = 0;
        with_inactive_object.objects[7].bass_mod.kind = 4;
        let plan = crate::reproducibility::SeedTreeV1::new(42)
            .evaluation(crate::reproducibility::SeedPanel::Direct, 0);
        let baseline = render_preset_stereo_dry_with_seed_plan(&preset, 0.1, Some(plan));
        let changed =
            render_preset_stereo_dry_with_seed_plan(&with_inactive_object, 0.1, Some(plan));
        assert_eq!(audio_hash(&baseline), audio_hash(&changed));
    }

    #[test]
    fn pure_binaural_tone_audio_does_not_depend_on_replicate() {
        let mut preset = Preset::default();
        preset.anchor_volume = 0.0;
        preset.binaural_beat.enabled = true;
        preset.binaural_beat.gain_db = -24.0;
        let tree = crate::reproducibility::SeedTreeV1::new(42);
        let first = render_preset_stereo_dry_with_seed_plan(
            &preset,
            0.1,
            Some(tree.evaluation(crate::reproducibility::SeedPanel::Direct, 0)),
        );
        let second = render_preset_stereo_dry_with_seed_plan(
            &preset,
            0.1,
            Some(tree.evaluation(crate::reproducibility::SeedPanel::Direct, 1)),
        );
        assert_eq!(audio_hash(&first), audio_hash(&second));

        let goal = Goal::new(crate::scoring::GoalKind::Focus);
        let neural_trace = |replicate_index| {
            let config = SimulationConfig {
                duration_secs: 2.1,
                seed_policy: SeedPolicy::domain_separated(
                    42,
                    crate::reproducibility::SeedPanel::Direct,
                    replicate_index,
                ),
                ..SimulationConfig::default()
            };
            evaluate_preset_detailed(&preset, &goal, &config)
                .bilateral
                .combined
                .eeg
        };
        assert_ne!(neural_trace(0), neural_trace(1));
    }

    #[test]
    fn seeded_simulation_replays_exactly_and_changes_across_replicates() {
        let preset = seeded_noise_preset();
        let goal = Goal::new(crate::scoring::GoalKind::Focus);
        let base = SimulationConfig {
            duration_secs: 2.1,
            ..SimulationConfig::default()
        };
        let run = |replicate_index| {
            let mut config = base.clone();
            config.seed_policy = SeedPolicy::domain_separated(
                42,
                crate::reproducibility::SeedPanel::Direct,
                replicate_index,
            );
            evaluate_preset(&preset, &goal, &config)
        };
        let first = run(0);
        let replay = run(0);
        let second = run(1);
        assert_eq!(first.model_signature, replay.model_signature);
        for (left, right) in [
            (first.score, replay.score),
            (first.fhn_firing_rate, replay.fhn_firing_rate),
            (first.dominant_freq, replay.dominant_freq),
            (first.delta_power, replay.delta_power),
            (first.theta_power, replay.theta_power),
            (first.alpha_power, replay.alpha_power),
            (first.beta_power, replay.beta_power),
            (first.gamma_power, replay.gamma_power),
        ] {
            assert_eq!(left.to_bits(), right.to_bits());
        }
        assert_ne!(first.score.to_bits(), second.score.to_bits());
    }

    // ---------------------------------------------------------------
    // Constants
    // ---------------------------------------------------------------

    #[test]
    fn neural_sr_is_1000() {
        assert_eq!(NEURAL_SR, 1000.0);
        assert_eq!(SAMPLE_RATE as f64 / DECIMATION_FACTOR as f64, 1000.0);
    }

    #[test]
    fn default_config_uses_legacy_v1_model_version() {
        let cfg = SimulationConfig::default();
        assert_eq!(cfg.model_version, ModelVersion::LegacyV1);
    }

    #[test]
    fn model_version_supports_reserved_candidate_v2() {
        let json = serde_json::to_string(&ModelVersion::CandidateV2)
            .expect("candidate_v2 model version should serialize");
        assert_eq!(json, "\"candidate_v2\"");
    }

    // ---------------------------------------------------------------
    // decimate
    // ---------------------------------------------------------------

    #[test]
    fn decimate_constant_signal_unchanged() {
        let signal = vec![3.0; 480]; // 480 samples / 48 = 10 output
        let dec = decimate(&signal, 48);
        assert_eq!(dec.len(), 10);
        for &v in &dec {
            assert!(
                (v - 3.0).abs() < 1e-12,
                "Constant signal should decimate to same value"
            );
        }
    }

    #[test]
    fn decimate_averages_blocks() {
        // Block of [0, 1, 2, 3] averaged = 1.5
        let signal: Vec<f64> = (0..8).map(|i| i as f64).collect();
        let dec = decimate(&signal, 4);
        assert_eq!(dec.len(), 2);
        assert!((dec[0] - 1.5).abs() < 1e-12); // (0+1+2+3)/4
        assert!((dec[1] - 5.5).abs() < 1e-12); // (4+5+6+7)/4
    }

    #[test]
    fn decimate_output_length() {
        let signal = vec![0.0; 4800];
        let dec = decimate(&signal, 48);
        assert_eq!(dec.len(), 100); // 4800 / 48
    }

    #[test]
    fn decimate_discards_remainder() {
        // 100 samples / 48 = 2 full blocks (96 samples), 4 remainder discarded
        let signal = vec![1.0; 100];
        let dec = decimate(&signal, 48);
        assert_eq!(dec.len(), 2);
    }

    #[test]
    fn decimate_preserves_low_frequency() {
        // A 10 Hz sine at 48 kHz, decimated to 1 kHz, should still be ~10 Hz
        let n = 48_000; // 1 second
        let signal: Vec<f64> = (0..n)
            .map(|i| (2.0 * PI * 10.0 * i as f64 / 48_000.0).sin())
            .collect();
        let dec = decimate(&signal, 48);
        assert_eq!(dec.len(), 1000);

        // The decimated signal should still oscillate at ~10 Hz
        // Check it crosses zero multiple times (10 Hz → ~20 crossings/sec)
        let mut crossings = 0;
        for w in dec.windows(2) {
            if w[0] * w[1] < 0.0 {
                crossings += 1;
            }
        }
        assert!(
            crossings >= 15 && crossings <= 25,
            "10 Hz sine should have ~20 zero crossings after decimation, got {crossings}"
        );
    }

    // ---------------------------------------------------------------
    // deinterleave
    // ---------------------------------------------------------------

    #[test]
    fn deinterleave_splits_correctly() {
        let interleaved = vec![1.0_f32, 2.0, 3.0, 4.0, 5.0, 6.0];
        let (left, right) = deinterleave(&interleaved);
        assert_eq!(left, vec![1.0, 3.0, 5.0]);
        assert_eq!(right, vec![2.0, 4.0, 6.0]);
    }

    #[test]
    fn deinterleave_empty() {
        let (left, right) = deinterleave(&[]);
        assert!(left.is_empty());
        assert!(right.is_empty());
    }

    #[test]
    fn deinterleave_output_length() {
        let interleaved = vec![0.0_f32; 200];
        let (left, right) = deinterleave(&interleaved);
        assert_eq!(left.len(), 100);
        assert_eq!(right.len(), 100);
    }

    fn simple_active_preset() -> crate::preset::Preset {
        let mut preset = crate::preset::Preset::default();
        preset.source_count = 1;
        preset.objects[0].active = true;
        preset.objects[0].color = 1;
        preset.objects[0].volume = 0.8;
        preset.objects[0].x = 1.5;
        preset.objects[0].z = 1.0;
        preset
    }

    /// Helper: build a preset with the given vector of (active, volume)
    /// pairs. Used by §28b source-balance tests.
    fn preset_with_volumes(volumes: &[(bool, f32)]) -> crate::preset::Preset {
        let mut preset = crate::preset::Preset::default();
        for (i, &(active, vol)) in volumes.iter().take(crate::preset::MAX_OBJECTS).enumerate() {
            preset.objects[i].active = active;
            preset.objects[i].color = 1;
            preset.objects[i].volume = vol;
        }
        preset.source_count = volumes.iter().filter(|(a, v)| *a && *v > 1e-4).count() as u32;
        preset
    }

    // ── Priority 28 §28b — compute_source_balance_db_range ────────────

    #[test]
    fn source_balance_zero_for_empty_preset() {
        let p = crate::preset::Preset::default();
        assert_eq!(compute_source_balance_db_range(&p), 0.0);
    }

    #[test]
    fn source_balance_zero_for_single_active_source() {
        let p = preset_with_volumes(&[(true, 0.5)]);
        assert_eq!(compute_source_balance_db_range(&p), 0.0);
    }

    #[test]
    fn source_balance_zero_for_equal_volumes() {
        let p = preset_with_volumes(&[(true, 0.3), (true, 0.3), (true, 0.3)]);
        assert!(compute_source_balance_db_range(&p).abs() < 1e-12);
    }

    #[test]
    fn source_balance_matches_log_ratio() {
        // 0.5 / 0.25 = 2× → 6.02 dB
        let p = preset_with_volumes(&[(true, 0.5), (true, 0.25)]);
        let r = compute_source_balance_db_range(&p);
        assert!(
            (r - 6.0).abs() < 0.05,
            "2× volume ratio should be ~6 dB, got {r:.4}"
        );
    }

    #[test]
    fn source_balance_ignores_inactive_sources() {
        // 0.5 active and 0.05 inactive → only 0.5 counts → 0 dB
        let p = preset_with_volumes(&[(true, 0.5), (false, 0.05)]);
        assert_eq!(compute_source_balance_db_range(&p), 0.0);
    }

    #[test]
    fn source_balance_ignores_below_volume_floor() {
        // active but vol < 1e-4 is treated as silent
        let p = preset_with_volumes(&[(true, 0.5), (true, 1e-6)]);
        assert_eq!(compute_source_balance_db_range(&p), 0.0);
    }

    #[test]
    fn source_balance_seed_shield_v5_within_six_db() {
        // Seed preset volumes from presets/normal_set_shield_v5.json:
        // 0.35, 0.35, 0.35, 0.20, 0.22 → 20·log10(0.35/0.20) ≈ 4.86 dB
        let p = preset_with_volumes(&[
            (true, 0.35),
            (true, 0.35),
            (true, 0.35),
            (true, 0.20),
            (true, 0.22),
        ]);
        let r = compute_source_balance_db_range(&p);
        assert!(
            (r - 4.86).abs() < 0.1,
            "shield_v5 source balance should be ~4.86 dB, got {r:.4}"
        );
        assert!(
            r < 6.0,
            "shield_v5 should be within Shield's 6 dB threshold"
        );
    }

    /// Pin the imbalance-detection contract using volumes from the
    /// optimized preset that motivated §28b: vols 0.28, 0.28, 0.11, 0.51
    /// → range 20·log10(0.51/0.11) ≈ 13.3 dB, well past any goal threshold.
    #[test]
    fn source_balance_dominant_source_violates_six_db() {
        let p = preset_with_volumes(&[
            (true, 0.28),
            (true, 0.28),
            (false, 0.0), // skipped (vol 0)
            (true, 0.11),
            (true, 0.51),
        ]);
        let r = compute_source_balance_db_range(&p);
        assert!(
            (r - 13.3).abs() < 0.1,
            "dominant-source preset should be ~13.3 dB, got {r:.4}"
        );
        assert!(r > 6.0, "must violate Shield's 6 dB threshold");
        assert!(r > 8.0, "must violate even the looser 8 dB threshold");
    }

    #[test]
    fn source_balance_finite_under_extreme_volume_ratio() {
        // Two sources with volumes 1.0 and 1e-3 → range ≈ 60 dB.
        let p = preset_with_volumes(&[(true, 1.0), (true, 1e-3)]);
        let r = compute_source_balance_db_range(&p);
        assert!(r.is_finite());
        assert!(
            (r - 60.0).abs() < 0.5,
            "1000× ratio should be ~60 dB, got {r:.3}"
        );
    }

    #[test]
    fn render_preset_ear_signals_short_silence_is_finite() {
        let rendered = render_preset_ear_signals(&crate::preset::Preset::default(), 0.25);
        assert_eq!(rendered.sample_rate_hz, SAMPLE_RATE);
        assert_eq!(rendered.frame_count(), (SAMPLE_RATE as f32 * 0.25) as usize);
        assert!(rendered.is_finite());
    }

    #[test]
    fn render_preset_ear_signals_normal_preset_is_finite() {
        let rendered = render_preset_ear_signals(&simple_active_preset(), 0.5);
        assert_eq!(rendered.sample_rate_hz, SAMPLE_RATE);
        assert_eq!(rendered.frame_count(), (SAMPLE_RATE as f32 * 0.5) as usize);
        assert!(rendered.is_finite());
    }

    #[test]
    fn dsp_only_environment_skips_the_second_nmm_rir() {
        let mut preset = simple_active_preset();
        preset.environment = 3;
        let plan = crate::reproducibility::SeedTreeV1::new(991)
            .evaluation(crate::reproducibility::SeedPanel::Search, 0);
        let dsp_only = render_preset_ear_signals_with_seed_plan(
            &preset,
            0.25,
            Some(plan),
            EnvironmentRenderRevision::DspOnlyV2,
        );
        let direct = render_preset_stereo_dry_with_seed_plan(&preset, 0.25, Some(plan));
        assert_eq!(dsp_only.left, direct.left);
        assert_eq!(dsp_only.right, direct.right);

        let legacy = render_preset_ear_signals_with_seed_plan(
            &preset,
            0.25,
            Some(plan),
            EnvironmentRenderRevision::LegacyDspPlusSyntheticRirV1,
        );
        assert!(
            legacy
                .left
                .iter()
                .zip(&dsp_only.left)
                .any(|(a, b)| a.to_bits() != b.to_bits()),
            "legacy room path should add the NMM RIR"
        );
    }

    #[test]
    fn anechoic_audio_is_identical_across_environment_revisions() {
        let mut preset = simple_active_preset();
        preset.environment = 0;
        let plan = crate::reproducibility::SeedTreeV1::new(992)
            .evaluation(crate::reproducibility::SeedPanel::Search, 0);
        let legacy = render_preset_ear_signals_with_seed_plan(
            &preset,
            0.25,
            Some(plan),
            EnvironmentRenderRevision::LegacyDspPlusSyntheticRirV1,
        );
        let dsp_only = render_preset_ear_signals_with_seed_plan(
            &preset,
            0.25,
            Some(plan),
            EnvironmentRenderRevision::DspOnlyV2,
        );
        assert_eq!(legacy.left, dsp_only.left);
        assert_eq!(legacy.right, dsp_only.right);
    }

    #[test]
    fn historical_signature_without_environment_revision_replays_legacy_room_path() {
        let signature = SimulationConfig::default().model_signature();
        let mut json = serde_json::to_value(signature).unwrap();
        json.as_object_mut()
            .unwrap()
            .remove("environment_render_revision");
        let restored: crate::model_signature::ModelSignature =
            serde_json::from_value(json).unwrap();
        assert_eq!(
            restored.environment_render_revision,
            EnvironmentRenderRevision::LegacyDspPlusSyntheticRirV1
        );
        assert_eq!(
            SimulationConfig::default().environment_render_revision,
            EnvironmentRenderRevision::DspOnlyV2
        );
    }

    #[test]
    #[should_panic(expected = "acoustic score fusion requires acoustic scoring")]
    fn acoustic_fusion_requires_acoustic_scoring() {
        let preset = simple_active_preset();
        let goal = crate::scoring::Goal::new(crate::scoring::GoalKind::Shield);
        let config = SimulationConfig {
            duration_secs: 3.0,
            acoustic_scoring_enabled: false,
            acoustic_score_fusion_enabled: true,
            ..SimulationConfig::default()
        };

        let _ = evaluate_preset_detailed(&preset, &goal, &config);
    }

    #[test]
    #[should_panic(expected = "acoustic constraints require acoustic scoring")]
    fn acoustic_constraints_require_acoustic_scoring() {
        let preset = simple_active_preset();
        let goal = crate::scoring::Goal::new(crate::scoring::GoalKind::Shield);
        let config = SimulationConfig {
            duration_secs: 3.0,
            acoustic_scoring_enabled: false,
            acoustic_constraints_enabled: true,
            ..SimulationConfig::default()
        };
        let _ = evaluate_preset_detailed(&preset, &goal, &config);
    }

    #[test]
    #[should_panic(expected = "acoustic constraints are incompatible with acoustic score fusion")]
    fn acoustic_constraints_incompatible_with_fusion() {
        let preset = simple_active_preset();
        let goal = crate::scoring::Goal::new(crate::scoring::GoalKind::Shield);
        let config = SimulationConfig {
            duration_secs: 3.0,
            acoustic_scoring_enabled: true,
            acoustic_score_fusion_enabled: true,
            acoustic_constraints_enabled: true,
            ..SimulationConfig::default()
        };
        let _ = evaluate_preset_detailed(&preset, &goal, &config);
    }

    #[test]
    fn acoustic_constraints_with_scoring_alone_is_ok() {
        let preset = simple_active_preset();
        let goal = crate::scoring::Goal::new(crate::scoring::GoalKind::Shield);
        let config = SimulationConfig {
            duration_secs: 3.0,
            acoustic_scoring_enabled: true,
            acoustic_score_fusion_enabled: false,
            acoustic_constraints_enabled: true,
            ..SimulationConfig::default()
        };
        // Must not panic — this is the production constrained-mode config.
        let result = evaluate_preset_detailed(&preset, &goal, &config);
        // Acoustic features must be populated so comfort_violation has data.
        let acoustic = result
            .summary
            .acoustic_score
            .as_ref()
            .expect("acoustic_score must be populated when scoring is enabled");
        assert!(acoustic.features.lufs_integrated.is_some());
        assert!(acoustic.features.spectral_tilt_db_per_oct.is_some());
    }

    // ---------------------------------------------------------------
    // spectral_brightness
    // ---------------------------------------------------------------

    #[test]
    fn brightness_dark_for_low_freq_sine() {
        // 100 Hz sine → centroid ≈ 100 Hz → brightness ≈ 0.0
        let n = 48_000;
        let sr = 48_000.0;
        let audio: Vec<f32> = (0..n)
            .map(|i| (2.0 * PI * 100.0 * i as f64 / sr).sin() as f32)
            .collect();
        let b = spectral_brightness(&audio, sr);
        assert!(
            b < 0.15,
            "100 Hz sine should be dark, got brightness={b:.3}"
        );
    }

    #[test]
    fn brightness_bright_for_high_freq_sine() {
        // 8000 Hz sine → centroid ≈ 8000 Hz → brightness ≈ 0.95
        let n = 48_000;
        let sr = 48_000.0;
        let audio: Vec<f32> = (0..n)
            .map(|i| (2.0 * PI * 8000.0 * i as f64 / sr).sin() as f32)
            .collect();
        let b = spectral_brightness(&audio, sr);
        assert!(
            b > 0.80,
            "8 kHz sine should be bright, got brightness={b:.3}"
        );
    }

    #[test]
    fn brightness_in_zero_to_one() {
        let sr = 48_000.0;
        // Test with various signals
        for &freq in &[50.0, 500.0, 5000.0, 15000.0] {
            let n = 48_000;
            let audio: Vec<f32> = (0..n)
                .map(|i| (2.0 * PI * freq * i as f64 / sr).sin() as f32)
                .collect();
            let b = spectral_brightness(&audio, sr);
            assert!(
                b >= 0.0 && b <= 1.0,
                "Brightness should be [0,1] for {freq} Hz, got {b:.3}"
            );
        }
    }

    #[test]
    fn brightness_higher_for_higher_freq() {
        let n = 48_000;
        let sr = 48_000.0;
        let low: Vec<f32> = (0..n)
            .map(|i| (2.0 * PI * 200.0 * i as f64 / sr).sin() as f32)
            .collect();
        let high: Vec<f32> = (0..n)
            .map(|i| (2.0 * PI * 5000.0 * i as f64 / sr).sin() as f32)
            .collect();
        let b_low = spectral_brightness(&low, sr);
        let b_high = spectral_brightness(&high, sr);
        assert!(
            b_high > b_low,
            "Higher freq should be brighter: {b_low:.3} vs {b_high:.3}"
        );
    }

    #[test]
    fn brightness_silence_returns_mid_range() {
        let audio = vec![0.0_f32; 48_000];
        let b = spectral_brightness(&audio, 48_000.0);
        // Default centroid 500 Hz → brightness ≈ 0.35
        assert!(
            b >= 0.0 && b <= 1.0,
            "Silence brightness should be in [0,1], got {b:.3}"
        );
    }

    // ---------------------------------------------------------------
    // SimulationConfig defaults
    // ---------------------------------------------------------------

    #[test]
    fn default_config_values() {
        let config = SimulationConfig::default();
        assert_eq!(config.duration_secs, 12.0);
        assert_eq!(config.warmup_discard_secs, DEFAULT_WARMUP_DISCARD_SECS);
        assert_eq!(config.brain_type, BrainType::Normal);
    }

    /// **Priority 18 backward-compat pin.** The new SimulationConfig
    /// fields (`jr_stochastic_sigma`, `cet_b_slow_rate`, `cet_b_slow_gain`)
    /// must default to the historical hardcoded constants, otherwise
    /// every existing call site that builds `SimulationConfig` via
    /// `..Default::default()` would silently shift behaviour.
    #[test]
    fn priority18_default_params_match_pre_p18_constants() {
        let config = SimulationConfig::default();
        assert_eq!(
            config.jr_stochastic_sigma, 15.0,
            "default JR sigma must match pre-P18 hardcoded constant"
        );
        assert_eq!(
            config.cet_b_slow_rate, 5.0,
            "default CET b_slow rate must match pre-P18 hardcoded constant"
        );
        assert_eq!(
            config.cet_b_slow_gain, 10.0,
            "default CET B_slow gain must match pre-P18 hardcoded constant"
        );
    }

    /// Changing `jr_stochastic_sigma` must change the EEG output (sanity
    /// check that the new field is wired through, not silently ignored).
    #[test]
    fn priority18_jr_sigma_change_alters_output() {
        let preset = simple_active_preset();
        let goal = crate::scoring::Goal::new(crate::scoring::GoalKind::Shield);
        let config_legacy = SimulationConfig {
            duration_secs: 3.0,
            ..SimulationConfig::default()
        };
        let config_high = SimulationConfig {
            duration_secs: 3.0,
            jr_stochastic_sigma: 200.0,
            ..SimulationConfig::default()
        };

        let r_legacy = evaluate_preset(&preset, &goal, &config_legacy);
        let r_high = evaluate_preset(&preset, &goal, &config_high);

        // High sigma should noticeably alter band powers vs default sigma=15.
        // We don't pin direction (depends on attractor structure), only that
        // some metric moved by more than measurement noise.
        let any_band_changed = (r_legacy.delta_power - r_high.delta_power).abs() > 1e-6
            || (r_legacy.theta_power - r_high.theta_power).abs() > 1e-6
            || (r_legacy.alpha_power - r_high.alpha_power).abs() > 1e-6
            || (r_legacy.beta_power - r_high.beta_power).abs() > 1e-6;
        assert!(
            any_band_changed,
            "jr_stochastic_sigma must affect band powers; got identical bands at sigma=15 and sigma=200"
        );
    }

    /// Changing `cet_b_slow_rate` must change the EEG output (sanity
    /// check that the new field is wired through, only when CET is on).
    #[test]
    fn priority18_b_slow_rate_change_alters_output_with_cet() {
        let preset = simple_active_preset();
        let goal = crate::scoring::Goal::new(crate::scoring::GoalKind::Shield);
        let config_legacy = SimulationConfig {
            duration_secs: 3.0,
            cet_enabled: true,
            ..SimulationConfig::default()
        };
        let config_retuned = SimulationConfig {
            duration_secs: 3.0,
            cet_enabled: true,
            cet_b_slow_rate: 25.0,
            cet_b_slow_gain: 18.0,
            ..SimulationConfig::default()
        };

        let r_legacy = evaluate_preset(&preset, &goal, &config_legacy);
        let r_retuned = evaluate_preset(&preset, &goal, &config_retuned);

        let any_band_changed = (r_legacy.delta_power - r_retuned.delta_power).abs() > 1e-6
            || (r_legacy.theta_power - r_retuned.theta_power).abs() > 1e-6
            || (r_legacy.alpha_power - r_retuned.alpha_power).abs() > 1e-6
            || (r_legacy.beta_power - r_retuned.beta_power).abs() > 1e-6;
        assert!(
            any_band_changed,
            "cet_b_slow_rate / cet_b_slow_gain must affect band powers when CET is enabled"
        );
    }

    /// CET-off path must ignore the new `cet_b_slow_*` parameters
    /// entirely — they only take effect when `cet_enabled = true`.
    #[test]
    fn priority18_b_slow_params_ignored_when_cet_disabled() {
        let preset = simple_active_preset();
        let goal = crate::scoring::Goal::new(crate::scoring::GoalKind::Shield);
        let config_a = SimulationConfig {
            duration_secs: 3.0,
            cet_enabled: false,
            ..SimulationConfig::default()
        };
        let config_b = SimulationConfig {
            duration_secs: 3.0,
            cet_enabled: false,
            cet_b_slow_rate: 25.0,
            cet_b_slow_gain: 18.0,
            ..SimulationConfig::default()
        };

        let r_a = evaluate_preset(&preset, &goal, &config_a);
        let r_b = evaluate_preset(&preset, &goal, &config_b);

        // CET disabled → both runs should produce bit-identical results.
        assert_eq!(
            r_a.delta_power, r_b.delta_power,
            "CET-off must ignore cet_b_slow_rate"
        );
        assert_eq!(r_a.alpha_power, r_b.alpha_power);
        assert_eq!(r_a.score, r_b.score);
    }

    /// stochastic_jr_enabled = false must force σ to 0 regardless of
    /// `jr_stochastic_sigma` value, preserving the deterministic-mode
    /// invariant (same input → bit-identical output).
    #[test]
    fn priority18_stochastic_off_overrides_jr_sigma() {
        let preset = simple_active_preset();
        let goal = crate::scoring::Goal::new(crate::scoring::GoalKind::Shield);
        let config_a = SimulationConfig {
            duration_secs: 3.0,
            stochastic_jr_enabled: false,
            jr_stochastic_sigma: 15.0,
            ..SimulationConfig::default()
        };
        let config_b = SimulationConfig {
            duration_secs: 3.0,
            stochastic_jr_enabled: false,
            jr_stochastic_sigma: 200.0, // would matter if stoch were on
            ..SimulationConfig::default()
        };

        let r_a = evaluate_preset(&preset, &goal, &config_a);
        let r_b = evaluate_preset(&preset, &goal, &config_b);

        assert_eq!(
            r_a.delta_power, r_b.delta_power,
            "stochastic_jr_enabled=false must zero σ regardless of jr_stochastic_sigma"
        );
        assert_eq!(r_a.score, r_b.score);
    }

    #[test]
    fn warmup_discard_samples_count() {
        let config = SimulationConfig::default();
        let discard = (config.warmup_discard_secs as f64 * NEURAL_SR) as usize;
        assert_eq!(discard, 2000); // 2s × 1000 Hz
    }

    #[test]
    fn validate_analysis_window_returns_effective_duration() {
        let analysis = validate_analysis_window(3.0, DEFAULT_WARMUP_DISCARD_SECS).unwrap();
        assert!((analysis - 1.0).abs() < 1e-6);
    }

    #[test]
    fn validate_analysis_window_rejects_duration_not_exceeding_warmup() {
        let err = validate_analysis_window(2.0, DEFAULT_WARMUP_DISCARD_SECS).unwrap_err();
        assert!(err.contains("must exceed warm-up discard"));
    }

    // ---------------------------------------------------------------
    // Pipeline data flow: signal lengths
    // ---------------------------------------------------------------

    #[test]
    fn decimation_then_trim_length() {
        // 12 seconds at 48 kHz = 576000 samples
        // Decimated by 48 = 12000 samples at 1 kHz
        // Discard 2000 (2s warmup) = 10000 samples
        let n = 576_000;
        let signal = vec![0.5; n];
        let dec = decimate(&signal, DECIMATION_FACTOR);
        assert_eq!(dec.len(), 12_000);

        let discard = 2000_usize;
        let trimmed = &dec[discard..];
        assert_eq!(trimmed.len(), 10_000);
    }

    // ---------------------------------------------------------------
    // CET Priority 13a precheck — AC/DC ratio of band 0 with 5 Hz NeuralLfo.
    // Decision gate documented in update_model.md Priority 13a:
    //   AC fraction ≥ 0.30 → proceed with full CET plan (13a → 13b → 13c)
    //   AC fraction 0.15–0.30 → implement 13b (slow GABA_B) first, then retry
    //   AC fraction < 0.15 → JR-input-coupling is the bottleneck, abort 13a
    // ---------------------------------------------------------------

    /// Mirrors the front half of `evaluate_preset()` (engine → gammatone → global
    /// normalize → decimate → trim) and returns the decimated band 0 signal so a
    /// test can measure its AC/DC composition without instrumenting production
    /// code. Kept under cfg(test) to avoid leaking debug helpers into the binary.
    fn precheck_band0_signal(preset: &crate::preset::Preset, duration_secs: f32) -> Vec<f64> {
        use crate::auditory::GammatoneFilterbank;
        use noise_generator_core::NoiseEngine;
        use std::sync::Arc;

        let num_frames = (SAMPLE_RATE as f32 * duration_secs) as u32;
        let sr = SAMPLE_RATE as f64;

        let engine: Arc<NoiseEngine> = NoiseEngine::new(SAMPLE_RATE, 0.8);
        preset.apply_to_engine(&engine);

        // 1s engine warmup (matches evaluate_preset)
        let warmup_frames = (SAMPLE_RATE as f32 * 1.0) as u32;
        let _ = engine.render_audio(warmup_frames);

        let audio = engine.render_audio(num_frames);
        let (left, _right) = deinterleave(&audio);

        let mut filterbank_l = GammatoneFilterbank::new(sr);
        let bands_l = filterbank_l.process_to_band_groups(&left);

        // Global normalisation across all bands (matches evaluate_preset)
        let global_max_l = (0..4)
            .map(|b| bands_l.signals[b].iter().cloned().fold(0.0_f64, f64::max))
            .fold(0.0_f64, f64::max);
        let norm_l = if global_max_l > 1e-10 {
            1.0 / global_max_l
        } else {
            1.0
        };
        let band0_norm: Vec<f64> = bands_l.signals[0].iter().map(|x| x * norm_l).collect();

        // Decimate + 2s warmup discard (matches evaluate_preset's trim closure)
        let dec = decimate(&band0_norm, DECIMATION_FACTOR);
        let discard = (2.0_f64 * NEURAL_SR) as usize;
        let skip = discard.min(dec.len());
        dec[skip..].to_vec()
    }

    /// Build a synthetic preset: one active object emitting pink noise with a
    /// 5 Hz NeuralLfo at depth 0.9. This is the canonical "slow envelope on
    /// broadband noise" stimulus from the CET literature (Doelling 2014).
    fn synthetic_5hz_pink_preset() -> crate::preset::Preset {
        use crate::preset::{ModConfig, ObjectConfig, Preset};
        let mut p = Preset::default();
        p.master_gain = 0.8;
        p.spatial_mode = 1;
        p.source_count = 1;
        p.anchor_color = 1; // pink
        p.anchor_volume = 0.0;
        p.environment = 0;
        p.objects[0] = ObjectConfig {
            active: true,
            color: 1, // pink
            position_space: 0,
            x: 0.0,
            y: 0.0,
            z: 1.5,
            volume: 0.9,
            reverb_send: 0.05,
            spread: 0.0,
            bass_mod: ModConfig {
                kind: 4,
                param_a: 5.0,
                param_b: 0.9,
                param_c: 0.0,
            },
            satellite_mod: ModConfig {
                kind: 4,
                param_a: 5.0,
                param_b: 0.9,
                param_c: 0.0,
            },
            movement: Default::default(),
            tint_freq: 0.0,
            tint_db: 0.0,
            source_kind: 0,
            tone_freq: 200.0,
            tone_amplitude: 0.0,
        };
        p
    }

    fn ac_dc_stats(signal: &[f64]) -> (f64, f64, f64, f64) {
        let n = signal.len() as f64;
        let mean = signal.iter().sum::<f64>() / n;
        let total_power = signal.iter().map(|x| x * x).sum::<f64>() / n;
        let ac_power = signal.iter().map(|x| (x - mean).powi(2)).sum::<f64>() / n;
        let ac_fraction = if total_power > 1e-30 {
            ac_power / total_power
        } else {
            0.0
        };
        (mean, total_power, ac_power, ac_fraction)
    }

    #[test]
    fn cet_precheck_band0_ac_dc_5hz_neural_lfo() {
        let preset = synthetic_5hz_pink_preset();
        let band0 = precheck_band0_signal(&preset, 10.0);
        assert!(!band0.is_empty(), "decimated band 0 should be non-empty");
        let (mean, total_power, ac_power, ac_fraction) = ac_dc_stats(&band0);
        // Print so cargo test --nocapture surfaces the precheck verdict.
        // Decision gate per update_model.md Priority 13a.
        eprintln!("=== CET 13a precheck ===");
        eprintln!("  duration: 10s, preset: pink + 5 Hz NeuralLfo (depth 0.9)");
        eprintln!("  band 0 length:    {}", band0.len());
        eprintln!("  band 0 mean (DC): {mean:.6}");
        eprintln!("  total power:      {total_power:.6}");
        eprintln!("  AC power:         {ac_power:.6}");
        eprintln!("  AC fraction:      {ac_fraction:.4}");
        let verdict = if ac_fraction >= 0.30 {
            "GREEN — proceed with full CET plan"
        } else if ac_fraction >= 0.15 {
            "YELLOW — implement 13b (slow GABA_B) first, then retry 13a"
        } else {
            "RED — JR input coupling is the bottleneck, revisit Priority 1b finding"
        };
        eprintln!("  verdict:          {verdict}");
        // The test never fails on the verdict — its job is to MEASURE.
        // It only fails if the pipeline produces nonsense.
        assert!(ac_fraction.is_finite(), "AC fraction must be finite");
        assert!(
            total_power.is_finite() && total_power >= 0.0,
            "total power finite & nonneg"
        );
    }

    #[test]
    fn stage2_local_derivative_is_centered_on_estimated_arousal() {
        let preset = synthetic_5hz_pink_preset();
        let goal = Goal::new(crate::scoring::GoalKind::Focus);
        let config = SimulationConfig {
            duration_secs: 4.0,
            ..SimulationConfig::default()
        };
        let auditory = prepare_canonical_auditory_state(&preset, &config);
        let delta = 0.05;
        let center = auditory.arousal.clamp(0.0, 1.0);
        let left = (center - delta).max(0.0);
        let right = (center + delta).min(1.0);
        let deriv = local_derivative_at_arousal(&goal, &config, &auditory, None, center);
        assert!(deriv.is_finite(), "local derivative must be finite");

        if center > delta && center < 1.0 - delta {
            let s_left = diagnostic_score_at_arousal(&goal, &config, &auditory, None, left);
            let s_right = diagnostic_score_at_arousal(&goal, &config, &auditory, None, right);
            let expected_centered = (s_right - s_left) / (right - left);
            assert!(
                (deriv - expected_centered).abs() < 1e-12,
                "local derivative should use centered finite difference around estimated arousal"
            );
        }
    }

    #[test]
    fn stage2_local_derivative_uses_one_sided_difference_near_bounds() {
        let preset = synthetic_5hz_pink_preset();
        let goal = Goal::new(crate::scoring::GoalKind::Focus);
        let config = SimulationConfig {
            duration_secs: 4.0,
            ..SimulationConfig::default()
        };
        let auditory = prepare_canonical_auditory_state(&preset, &config);
        let delta = 0.05;

        let center_low = 0.01_f64;
        let right_low = (center_low + delta).min(1.0_f64);
        let deriv_low = local_derivative_at_arousal(&goal, &config, &auditory, None, center_low);
        let s_low0 = diagnostic_score_at_arousal(&goal, &config, &auditory, None, center_low);
        let s_low1 = diagnostic_score_at_arousal(&goal, &config, &auditory, None, right_low);
        let expected_low = (s_low1 - s_low0) / (right_low - center_low);
        assert!((deriv_low - expected_low).abs() < 1e-12);
        assert!(deriv_low.is_finite());

        let center_high = 0.99_f64;
        let left_high = (center_high - delta).max(0.0_f64);
        let deriv_high = local_derivative_at_arousal(&goal, &config, &auditory, None, center_high);
        let s_high0 = diagnostic_score_at_arousal(&goal, &config, &auditory, None, left_high);
        let s_high1 = diagnostic_score_at_arousal(&goal, &config, &auditory, None, center_high);
        let expected_high = (s_high1 - s_high0) / (center_high - left_high);
        assert!((deriv_high - expected_high).abs() < 1e-12);
        assert!(deriv_high.is_finite());
    }
}
