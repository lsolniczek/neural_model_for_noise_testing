/// Disturbance Test — measures neural resilience after an acoustic spike.
///
/// Runs the standard auditory→neural pipeline, injects a broadband spike
/// into the decimated tonotopic signals at a specified time, then tracks
/// entrainment ratio and dominant frequency through sliding-window analysis
/// to measure perturbation impact and recovery dynamics.
use crate::auditory::ArousalModel;
use crate::brain_type::BrainType;
use crate::model_signature::{
    AuditoryFeatureFlags, EnvironmentRenderRevision, ModelSignature, ModelVersion,
    NeuralFeatureFlags, NormalizationMode, NumericParamsSnapshot, PipelineVariant,
    RendererRevision, ReproducibilitySeeds, ScoringProfile, DSP_SOURCE_REVISION,
    LEGACY_MODEL_SIGNATURE_SCHEMA_VERSION,
};
use crate::neural::BilateralResult;
use crate::pipeline::{
    decimate, prepare_canonical_auditory_state, render_preset_stereo_dry,
    run_canonical_cortical_stage, spectral_brightness, validate_analysis_window, SimulationConfig,
    DECIMATION_FACTOR, DEFAULT_WARMUP_DISCARD_SECS, NEURAL_SR, SAMPLE_RATE,
};
use crate::preset::Preset;
use crate::reproducibility::{seed_u64, Hemisphere, SeedPolicy};
use rand::RngCore;
use rand_chacha::ChaCha12Rng;
use rustfft::{num_complex::Complex, FftPlanner};

// ── Sliding-window metrics ──────────────────────────────────────────────────

/// Metrics computed at each sliding window position.
#[derive(Debug, Clone)]
pub struct WindowMetrics {
    /// Centre time of the window (seconds from analysis start).
    pub time_s: f64,
    /// Entrainment ratio at target frequency (None if no target).
    pub entrainment_ratio: Option<f64>,
    /// Dominant frequency in this window (Hz).
    pub dominant_freq: f64,
    /// Spectral centroid in this window (Hz).
    pub spectral_centroid: f64,
    /// Normalized EEG band powers [delta, theta, alpha, beta, gamma].
    /// Per Pfurtscheller & Lopes da Silva (1999): band power fractions
    /// are the foundation for ERD/ERS-based resilience metrics.
    pub band_powers: [f64; 5],
}

/// Summary of the disturbance test.
pub struct DisturbResult {
    pub model_signature: ModelSignature,
    /// Per-window metrics across the entire simulation.
    pub windows: Vec<WindowMetrics>,
    /// Baseline mean entrainment ratio (pre-spike).
    pub baseline_entrainment: Option<f64>,
    /// Baseline mean dominant frequency (pre-spike).
    pub baseline_dominant_freq: f64,
    /// Baseline mean spectral centroid (pre-spike).
    pub baseline_centroid: f64,
    /// Baseline mean band powers [delta, theta, alpha, beta, gamma].
    pub baseline_band_powers: [f64; 5],
    /// Minimum entrainment ratio during/after spike.
    pub nadir_entrainment: Option<f64>,
    /// Time of nadir (seconds).
    pub nadir_time: f64,
    /// Peak frequency deviation from baseline (Hz).
    pub peak_freq_deviation: f64,
    /// Time to 50% entrainment recovery (seconds after spike, None if not recovered).
    pub recovery_50_ms: Option<f64>,
    /// Time to 90% entrainment recovery (seconds after spike, None if not recovered).
    pub recovery_90_ms: Option<f64>,

    // ── Spectral resilience metrics (Priority 15) ──────────────────
    //
    // These work for ALL preset types including binaural beats and
    // static noise, unlike the entrainment-based metrics above.
    /// Band Power Preservation Ratio (BPPR) ∈ [0, 1].
    /// Per Pfurtscheller & Lopes da Silva (1999): worst-case fractional
    /// preservation of the dominant band power after the spike.
    /// 1.0 = perfect preservation, 0.0 = complete desynchronization.
    pub bppr: f64,
    /// Spectral Recovery Time at 50% (ms after spike).
    /// How fast band power deviation drops to 50% of its nadir value.
    pub spectral_recovery_50_ms: Option<f64>,
    /// Spectral Recovery Time at 90% (ms after spike).
    pub spectral_recovery_90_ms: Option<f64>,
    /// Spectral Centroid Deviation Integral (Hz).
    /// Mean absolute centroid deviation from baseline across post-spike windows.
    /// Lower is better. 0.0 = no spectral displacement.
    pub scdi_hz: f64,
    /// Composite spectral resilience score ∈ [0, 1].
    /// 0.40×BPPR + 0.30×(1-norm_SRT) + 0.30×(1-norm_SCDI).
    /// Works for all preset types including binaural beats.
    pub spectral_resilience: f64,

    /// Combined bilateral result for full-trace diagnostics.
    pub bilateral: BilateralResult,
    /// Brightness from audio.
    pub brightness: f64,
    /// Target LFO frequency (if any).
    pub target_freq: Option<f64>,
}

pub const DISTURB_LEFT_SPIKE_SEED: u64 = 0xDEAD_BEEF_CAFE_1234;
pub const DISTURB_RIGHT_SPIKE_SEED: u64 = 0xCAFE_BABE_DEAD_5678;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum DisturbanceMode {
    Canonical,
    LegacyAblated,
}

/// Configuration for the disturbance test.
#[derive(Debug, Clone)]
pub struct DisturbConfig {
    pub mode: DisturbanceMode,
    pub spike_time_s: f64,
    pub spike_duration_s: f64,
    pub spike_gain: f64,
    pub brain_type: BrainType,
    pub duration_secs: f32,
    pub warmup_discard_secs: f32,
    pub window_s: f64,
    pub hop_s: f64,
    pub assr_enabled: bool,
    pub thalamic_gate_enabled: bool,
    pub physiological_thalamic_gate_enabled: bool,
    pub cet_enabled: bool,
    pub habituation_enabled: bool,
    pub stochastic_jr_enabled: bool,
    pub seed_policy: SeedPolicy,
    pub arousal_model: ArousalModel,
    pub fixed_arousal: Option<f64>,
    pub jr_stochastic_sigma: f64,
    pub cet_b_slow_rate: f64,
    pub cet_b_slow_gain: f64,
    pub acoustic_scoring_enabled: bool,
    pub model_version: ModelVersion,
}

impl Default for DisturbConfig {
    fn default() -> Self {
        DisturbConfig {
            mode: DisturbanceMode::Canonical,
            spike_time_s: 4.0,
            spike_duration_s: 0.05,
            spike_gain: 0.5,
            brain_type: BrainType::Normal,
            duration_secs: 15.0,
            warmup_discard_secs: DEFAULT_WARMUP_DISCARD_SECS,
            window_s: 0.5,
            hop_s: 0.05,
            assr_enabled: false,
            thalamic_gate_enabled: true,
            physiological_thalamic_gate_enabled: false,
            cet_enabled: true,
            habituation_enabled: true,
            stochastic_jr_enabled: true,
            seed_policy: SeedPolicy::LegacyFixedV1,
            arousal_model: ArousalModel::LegacyHeuristic,
            fixed_arousal: None,
            jr_stochastic_sigma: 15.0,
            cet_b_slow_rate: 5.0,
            cet_b_slow_gain: 10.0,
            acoustic_scoring_enabled: false,
            model_version: ModelVersion::LegacyV1,
        }
    }
}

impl DisturbConfig {
    fn canonical_simulation_config(&self) -> SimulationConfig {
        SimulationConfig {
            duration_secs: self.duration_secs,
            environment_render_revision: EnvironmentRenderRevision::LegacyDspPlusSyntheticRirV1,
            warmup_discard_secs: self.warmup_discard_secs,
            brain_type: self.brain_type,
            assr_enabled: self.assr_enabled,
            thalamic_gate_enabled: self.thalamic_gate_enabled,
            habituation_enabled: self.habituation_enabled,
            stochastic_jr_enabled: self.stochastic_jr_enabled,
            cet_enabled: self.cet_enabled,
            physiological_thalamic_gate_enabled: self.physiological_thalamic_gate_enabled,
            acoustic_scoring_enabled: self.acoustic_scoring_enabled,
            acoustic_score_fusion_enabled: false,
            acoustic_constraints_enabled: false,
            model_version: self.model_version,
            scoring_profile: ScoringProfile::LegacyV1,
            seed_policy: self.seed_policy,
            arousal_model: self.arousal_model,
            fixed_arousal: self.fixed_arousal,
            level_calibration_profile: None,
            candidate_auditory_feature_revision: Default::default(),
            assr_analysis_enabled: false,
            candidate_dynamics: None,
            candidate_input_drive_revision: None,
            candidate_decimation_revision:
                crate::auditory::AuditoryDecimationRevision::BlockAverageV0,
            jr_stochastic_sigma: self.jr_stochastic_sigma,
            cet_b_slow_rate: self.cet_b_slow_rate,
            cet_b_slow_gain: self.cet_b_slow_gain,
        }
    }
}

// ── Legacy-ablated auditory pipeline ────────────────────────────────────────

struct AuditoryOutput {
    left_bands_dec: [Vec<f64>; 4],
    right_bands_dec: [Vec<f64>; 4],
    left_energy: [f64; 4],
    right_energy: [f64; 4],
    brightness: f64,
    target_lfo_freq: Option<f64>,
}

/// Historical Stage-0 disturbance auditory path:
/// dry render + per-band-per-ear normalization + decimation.
fn run_legacy_ablated_auditory_pipeline(preset: &Preset, config: &DisturbConfig) -> AuditoryOutput {
    validate_analysis_window(config.duration_secs, config.warmup_discard_secs)
        .unwrap_or_else(|message| panic!("invalid DisturbConfig: {message}"));

    let sr = SAMPLE_RATE as f64;
    let rendered = render_preset_stereo_dry(preset, config.duration_secs);
    let left = rendered.left;
    let right = rendered.right;

    // 4. Gammatone filterbank
    let mut filterbank_l = crate::auditory::GammatoneFilterbank::new(sr);
    let mut filterbank_r = crate::auditory::GammatoneFilterbank::new(sr);
    let bands_l = filterbank_l.process_to_band_groups(&left);
    let bands_r = filterbank_r.process_to_band_groups(&right);

    // 5. Normalise bands (legacy per-band path)
    let mut left_bands: [Vec<f64>; 4] = [
        vec![0.0; bands_l.signals[0].len()],
        vec![0.0; bands_l.signals[1].len()],
        vec![0.0; bands_l.signals[2].len()],
        vec![0.0; bands_l.signals[3].len()],
    ];
    let mut right_bands: [Vec<f64>; 4] = [
        vec![0.0; bands_r.signals[0].len()],
        vec![0.0; bands_r.signals[1].len()],
        vec![0.0; bands_r.signals[2].len()],
        vec![0.0; bands_r.signals[3].len()],
    ];

    for b in 0..4 {
        let max_l = bands_l.signals[b].iter().cloned().fold(0.0_f64, f64::max);
        let norm_l = if max_l > 1e-10 { 1.0 / max_l } else { 1.0 };
        left_bands[b] = bands_l.signals[b].iter().map(|x| x * norm_l).collect();

        let max_r = bands_r.signals[b].iter().cloned().fold(0.0_f64, f64::max);
        let norm_r = if max_r > 1e-10 { 1.0 / max_r } else { 1.0 };
        right_bands[b] = bands_r.signals[b].iter().map(|x| x * norm_r).collect();
    }

    let brightness = spectral_brightness(&left, sr);

    // Decimate
    let discard_samples = (config.warmup_discard_secs as f64 * NEURAL_SR) as usize;
    let trim = |signal: &[f64]| -> Vec<f64> {
        let dec = decimate(signal, DECIMATION_FACTOR);
        let skip = discard_samples.min(dec.len());
        dec[skip..].to_vec()
    };

    let left_bands_dec = [
        trim(&left_bands[0]),
        trim(&left_bands[1]),
        trim(&left_bands[2]),
        trim(&left_bands[3]),
    ];
    let right_bands_dec = [
        trim(&right_bands[0]),
        trim(&right_bands[1]),
        trim(&right_bands[2]),
        trim(&right_bands[3]),
    ];

    let target_lfo_freq = extract_target_lfo_frequency_from_preset(preset);

    AuditoryOutput {
        left_bands_dec,
        right_bands_dec,
        left_energy: bands_l.energy_fractions,
        right_energy: bands_r.energy_fractions,
        brightness,
        target_lfo_freq,
    }
}

// ── Spike injection ─────────────────────────────────────────────────────────

fn extract_target_lfo_frequency_from_preset(preset: &Preset) -> Option<f64> {
    preset
        .objects
        .iter()
        .filter(|obj| obj.active)
        .flat_map(|obj| {
            let vol = obj.volume as f64;
            let mut lfos = Vec::new();
            for modcfg in [&obj.bass_mod, &obj.satellite_mod] {
                if (modcfg.kind == 4 || modcfg.kind == 5) && modcfg.param_a > 0.5 {
                    lfos.push((modcfg.param_a as f64, modcfg.param_b as f64 * vol));
                }
            }
            lfos
        })
        .max_by(|a, b| a.1.partial_cmp(&b.1).unwrap())
        .map(|(freq, _)| freq)
}

#[derive(Clone, Copy)]
struct SpikeSpec {
    time_s: f64,
    duration_s: f64,
    gain: f64,
}

enum AuditoryPerturbation {
    None,
    Spike(SpikeSpec),
}

/// Inject a broadband white noise spike into all 4 tonotopic bands.
///
/// Uses a cosine onset/offset ramp (5ms) to avoid discontinuity artifacts.
fn inject_spike(
    bands: &mut [Vec<f64>; 4],
    spike_time_s: f64,
    spike_duration_s: f64,
    spike_gain: f64,
    sample_rate: f64,
    seed: u64,
) {
    let mut state = seed;
    inject_spike_with_noise(
        bands,
        spike_time_s,
        spike_duration_s,
        spike_gain,
        sample_rate,
        || {
            state ^= state << 13;
            state ^= state >> 7;
            state ^= state << 17;
            (state as f64 / u64::MAX as f64) * 2.0 - 1.0
        },
    );
}

fn inject_spike_seeded(
    bands: &mut [Vec<f64>; 4],
    spike_time_s: f64,
    spike_duration_s: f64,
    spike_gain: f64,
    sample_rate: f64,
    mut rng: ChaCha12Rng,
) {
    inject_spike_with_noise(
        bands,
        spike_time_s,
        spike_duration_s,
        spike_gain,
        sample_rate,
        || (rng.next_u64() as f64 / u64::MAX as f64) * 2.0 - 1.0,
    );
}

fn inject_spike_with_noise(
    bands: &mut [Vec<f64>; 4],
    spike_time_s: f64,
    spike_duration_s: f64,
    spike_gain: f64,
    sample_rate: f64,
    mut next_noise: impl FnMut() -> f64,
) {
    let start = (spike_time_s * sample_rate) as usize;
    let duration = (spike_duration_s * sample_rate) as usize;
    let ramp_samples = (0.005 * sample_rate) as usize; // 5ms cosine ramp

    if bands[0].is_empty() || start + duration > bands[0].len() {
        return;
    }

    for b in 0..4 {
        for i in 0..duration {
            let sample_idx = start + i;
            // Cosine ramp envelope
            let env = if i < ramp_samples {
                0.5 * (1.0 - (std::f64::consts::PI * i as f64 / ramp_samples as f64).cos())
            } else if i >= duration - ramp_samples {
                let tail = duration - 1 - i;
                0.5 * (1.0 - (std::f64::consts::PI * tail as f64 / ramp_samples as f64).cos())
            } else {
                1.0
            };

            let noise = next_noise();
            bands[b][sample_idx] += spike_gain * env * noise;
        }
    }
}

fn apply_auditory_perturbation(
    auditory: &mut crate::pipeline::AuditoryPreparedState,
    perturbation: AuditoryPerturbation,
    left_seed: u64,
    right_seed: u64,
) {
    match perturbation {
        AuditoryPerturbation::None => {}
        AuditoryPerturbation::Spike(spec) => {
            inject_spike(
                &mut auditory.left_bands_dec,
                spec.time_s,
                spec.duration_s,
                spec.gain,
                NEURAL_SR,
                left_seed,
            );
            inject_spike(
                &mut auditory.right_bands_dec,
                spec.time_s,
                spec.duration_s,
                spec.gain,
                NEURAL_SR,
                right_seed,
            );
        }
    }
}

fn apply_seeded_auditory_perturbation(
    auditory: &mut crate::pipeline::AuditoryPreparedState,
    perturbation: AuditoryPerturbation,
    plan: crate::reproducibility::EvaluationSeedPlan,
) {
    match perturbation {
        AuditoryPerturbation::None => {}
        AuditoryPerturbation::Spike(spec) => {
            inject_spike_seeded(
                &mut auditory.left_bands_dec,
                spec.time_s,
                spec.duration_s,
                spec.gain,
                NEURAL_SR,
                plan.disturbance_rng(Hemisphere::Left),
            );
            inject_spike_seeded(
                &mut auditory.right_bands_dec,
                spec.time_s,
                spec.duration_s,
                spec.gain,
                NEURAL_SR,
                plan.disturbance_rng(Hemisphere::Right),
            );
        }
    }
}

// ── Sliding-window spectral analysis ────────────────────────────────────────

/// Compute entrainment ratio, dominant freq, and centroid in a short window.
fn analyze_window(
    eeg_window: &[f64],
    sample_rate: f64,
    target_freq: Option<f64>,
    fft: &std::sync::Arc<dyn rustfft::Fft<f64>>,
    fft_len: usize,
) -> WindowMetrics {
    // Apply Hann window
    let n = eeg_window.len();
    let mut buffer: Vec<Complex<f64>> = (0..fft_len)
        .map(|i| {
            if i < n {
                let hann = 0.5 * (1.0 - (2.0 * std::f64::consts::PI * i as f64 / n as f64).cos());
                Complex::new(eeg_window[i] * hann, 0.0)
            } else {
                Complex::new(0.0, 0.0)
            }
        })
        .collect();

    fft.process(&mut buffer);

    let freq_res = sample_rate / fft_len as f64;
    let nyquist_bin = fft_len / 2;

    // Physiological range: 1–50 Hz
    let min_bin = (1.0 / freq_res).ceil() as usize;
    let max_bin = (50.0 / freq_res).ceil().min(nyquist_bin as f64) as usize;

    let mut total_power = 0.0_f64;
    let mut weighted_sum = 0.0_f64;
    let mut peak_power = 0.0_f64;
    let mut peak_freq = 0.0_f64;
    let mut target_power = 0.0_f64;

    // Per-band power accumulators (Priority 15a)
    // Frequency ranges match JansenRitModel::compute_band_powers()
    let mut band_power = [0.0_f64; 5]; // delta, theta, alpha, beta, gamma

    let (target_lo, target_hi) = if let Some(tf) = target_freq {
        let lo = ((tf - 1.0).max(0.5) / freq_res).floor() as usize;
        let hi = ((tf + 1.0) / freq_res).ceil().min(nyquist_bin as f64) as usize;
        (lo, hi)
    } else {
        (0, 0)
    };

    for bin in min_bin..max_bin {
        let freq = bin as f64 * freq_res;
        let power = buffer[bin].norm_sqr();
        total_power += power;
        weighted_sum += freq * power;

        if power > peak_power {
            peak_power = power;
            peak_freq = freq;
        }

        if target_freq.is_some() && bin >= target_lo && bin <= target_hi {
            target_power += power;
        }

        // Accumulate per-band power
        if freq < 4.0 {
            band_power[0] += power;
        }
        // delta 0.5-4
        else if freq < 8.0 {
            band_power[1] += power;
        }
        // theta 4-8
        else if freq < 13.0 {
            band_power[2] += power;
        }
        // alpha 8-13
        else if freq < 30.0 {
            band_power[3] += power;
        }
        // beta 13-30
        else {
            band_power[4] += power;
        } // gamma 30-50
    }

    let spectral_centroid = if total_power > 1e-30 {
        weighted_sum / total_power
    } else {
        10.0
    };

    let entrainment_ratio = if target_freq.is_some() && total_power > 1e-30 {
        Some(target_power / total_power)
    } else {
        None
    };

    // Normalize band powers to fractions summing to 1.0
    let bp_sum: f64 = band_power.iter().sum();
    if bp_sum > 1e-30 {
        for p in &mut band_power {
            *p /= bp_sum;
        }
    } else {
        band_power = [0.2; 5]; // uniform fallback
    }

    WindowMetrics {
        time_s: 0.0, // filled by caller
        entrainment_ratio,
        dominant_freq: peak_freq,
        spectral_centroid,
        band_powers: band_power,
    }
}

/// Run sliding-window analysis over the EEG signal.
fn sliding_window_analysis(
    eeg: &[f64],
    sample_rate: f64,
    window_s: f64,
    hop_s: f64,
    target_freq: Option<f64>,
) -> Vec<WindowMetrics> {
    let window_samples = (window_s * sample_rate) as usize;
    let hop_samples = (hop_s * sample_rate) as usize;
    let fft_len = window_samples.next_power_of_two();

    let mut planner = FftPlanner::<f64>::new();
    let fft = planner.plan_fft_forward(fft_len);

    let mut results = Vec::new();
    let mut pos = 0_usize;

    while pos + window_samples <= eeg.len() {
        let window = &eeg[pos..pos + window_samples];
        // Detrend window
        let mean = window.iter().sum::<f64>() / window_samples as f64;
        let detrended: Vec<f64> = window.iter().map(|x| x - mean).collect();

        let mut metrics = analyze_window(&detrended, sample_rate, target_freq, &fft, fft_len);
        metrics.time_s = (pos as f64 + window_samples as f64 * 0.5) / sample_rate;
        results.push(metrics);
        pos += hop_samples;
    }

    results
}

// ── Main disturbance test runner ────────────────────────────────────────────

/// Run the disturbance test and return full results.
pub fn run_disturb(preset: &Preset, config: &DisturbConfig) -> DisturbResult {
    match config.mode {
        DisturbanceMode::Canonical => run_disturb_canonical(preset, config),
        DisturbanceMode::LegacyAblated => run_disturb_legacy_ablated(preset, config),
    }
}

fn run_disturb_canonical(preset: &Preset, config: &DisturbConfig) -> DisturbResult {
    let sim_config = config.canonical_simulation_config();
    validate_analysis_window(sim_config.duration_secs, sim_config.warmup_discard_secs)
        .unwrap_or_else(|message| panic!("invalid DisturbConfig: {message}"));

    let mut auditory = prepare_canonical_auditory_state(preset, &sim_config);
    let perturbation = if config.spike_gain.abs() <= 1e-15 || config.spike_duration_s <= 0.0 {
        AuditoryPerturbation::None
    } else {
        AuditoryPerturbation::Spike(SpikeSpec {
            time_s: config.spike_time_s,
            duration_s: config.spike_duration_s,
            gain: config.spike_gain,
        })
    };
    if let Some(plan) = sim_config.seed_policy.evaluation_plan() {
        apply_seeded_auditory_perturbation(&mut auditory, perturbation, plan);
    } else {
        apply_auditory_perturbation(
            &mut auditory,
            perturbation,
            DISTURB_LEFT_SPIKE_SEED,
            DISTURB_RIGHT_SPIKE_SEED,
        );
    }

    let cortical = run_canonical_cortical_stage(&auditory, &sim_config);
    let windows = sliding_window_analysis(
        &cortical.bilateral.combined.eeg,
        NEURAL_SR,
        config.window_s,
        config.hop_s,
        auditory.target_lfo_freq,
    );

    let mut model_signature = sim_config.model_signature();
    model_signature.pipeline_variant = PipelineVariant::DisturbCanonical;
    if let Some(plan) = sim_config.seed_policy.evaluation_plan() {
        model_signature.seeds.disturbance_left_spike_seed =
            Some(seed_u64(plan.disturbance_seed(Hemisphere::Left)));
        model_signature.seeds.disturbance_right_spike_seed =
            Some(seed_u64(plan.disturbance_seed(Hemisphere::Right)));
    } else {
        model_signature.seeds.disturbance_left_spike_seed = Some(DISTURB_LEFT_SPIKE_SEED);
        model_signature.seeds.disturbance_right_spike_seed = Some(DISTURB_RIGHT_SPIKE_SEED);
    }

    summarize_disturb_result(
        model_signature,
        config,
        windows,
        cortical.bilateral,
        auditory.brightness,
        auditory.target_lfo_freq,
    )
}

fn run_disturb_legacy_ablated(preset: &Preset, config: &DisturbConfig) -> DisturbResult {
    let audio = run_legacy_ablated_auditory_pipeline(preset, config);
    let mut left_spiked = audio.left_bands_dec.clone();
    let mut right_spiked = audio.right_bands_dec.clone();

    inject_spike(
        &mut left_spiked,
        config.spike_time_s,
        config.spike_duration_s,
        config.spike_gain,
        NEURAL_SR,
        DISTURB_LEFT_SPIKE_SEED,
    );
    inject_spike(
        &mut right_spiked,
        config.spike_time_s,
        config.spike_duration_s,
        config.spike_gain,
        NEURAL_SR,
        DISTURB_RIGHT_SPIKE_SEED,
    );

    let neural_params = config.brain_type.params();
    let bilateral_params = config.brain_type.bilateral_params();
    let fast_inhib = crate::neural::FastInhibParams {
        g_fast_gain: neural_params.jansen_rit.g_fast_gain,
        g_fast_rate: neural_params.jansen_rit.g_fast_rate,
        c5: neural_params.jansen_rit.c5,
        c6: neural_params.jansen_rit.c6,
        c7: neural_params.jansen_rit.c7,
    };

    let bi_result = crate::neural::simulate_bilateral(
        &left_spiked,
        &right_spiked,
        &audio.left_energy,
        &audio.right_energy,
        &bilateral_params,
        neural_params.jansen_rit.c,
        neural_params.jansen_rit.input_scale,
        NEURAL_SR,
        &fast_inhib,
        neural_params.jansen_rit.v0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.5,
    );

    let windows = sliding_window_analysis(
        &bi_result.combined.eeg,
        NEURAL_SR,
        config.window_s,
        config.hop_s,
        audio.target_lfo_freq,
    );

    let model_signature = ModelSignature {
        schema_version: LEGACY_MODEL_SIGNATURE_SCHEMA_VERSION,
        renderer_revision: RendererRevision::DspBrownHfV2,
        environment_render_revision: EnvironmentRenderRevision::LegacyDspPlusSyntheticRirV1,
        renderer_source_revision: Some(DSP_SOURCE_REVISION.to_string()),
        seed_derivation_revision: None,
        optimizer_rng_revision: None,
        movement_rng_revision: None,
        neural_rng_revision: None,
        normal_transform_revision: None,
        renderer_seed_derivation_revision: None,
        version: config.model_version,
        pipeline_variant: PipelineVariant::DisturbLegacyAblated,
        scoring_profile: ScoringProfile::LegacyV1,
        normalization_mode: NormalizationMode::PerBandPerEar,
        brain_type: config.brain_type,
        audio_sample_rate_hz: SAMPLE_RATE,
        neural_decimation_factor: DECIMATION_FACTOR,
        neural_sample_rate_hz: NEURAL_SR,
        auditory_flags: AuditoryFeatureFlags {
            assr_enabled: false,
            thalamic_gate_enabled: false,
            physiological_thalamic_gate_enabled: false,
            cet_enabled: false,
            habituation_enabled: false,
            acoustic_scoring_enabled: config.acoustic_scoring_enabled,
            acoustic_score_fusion_enabled: false,
            acoustic_constraints_enabled: false,
            arousal_model: config.arousal_model,
        },
        neural_flags: NeuralFeatureFlags {
            stochastic_jr_enabled: false,
        },
        numeric_params: NumericParamsSnapshot::from_runtime(
            config.brain_type,
            0.0,
            0.0,
            0.0,
            config.fixed_arousal,
            false,
            false,
            true,
        ),
        warmup_discard_secs: config.warmup_discard_secs,
        duration_secs: config.duration_secs,
        seeds: ReproducibilitySeeds {
            primary_seed: None,
            panel: None,
            replicate_index: None,
            disturbance_left_spike_seed: Some(DISTURB_LEFT_SPIKE_SEED),
            disturbance_right_spike_seed: Some(DISTURB_RIGHT_SPIKE_SEED),
        },
        candidate_brain_profile_v2: None,
        level_calibration_profile: None,
        level_calibration_profile_hash: None,
        neural_reference_level_db_spl: None,
        fhn_eeg_gain: None,
        candidate_drive_abs_limit: None,
        fhn_input_abs_limit: None,
        candidate_auditory_feature_revision: None,
        candidate_feature_analysis: None,
        auditory_decimation: None,
        assr_analysis: None,
        candidate_dynamics: None,
        candidate_input_drive: None,
    };

    summarize_disturb_result(
        model_signature,
        config,
        windows,
        bi_result,
        audio.brightness,
        audio.target_lfo_freq,
    )
}

fn summarize_disturb_result(
    model_signature: ModelSignature,
    config: &DisturbConfig,
    windows: Vec<WindowMetrics>,
    bilateral: BilateralResult,
    brightness: f64,
    target_freq: Option<f64>,
) -> DisturbResult {
    let spike_window_time = config.spike_time_s;
    let baseline_windows: Vec<&WindowMetrics> = windows
        .iter()
        .filter(|w| w.time_s + config.window_s * 0.5 < spike_window_time)
        .collect();

    let baseline_entrainment = if !baseline_windows.is_empty() {
        let vals: Vec<f64> = baseline_windows
            .iter()
            .filter_map(|w| w.entrainment_ratio)
            .collect();
        if vals.is_empty() {
            None
        } else {
            Some(vals.iter().sum::<f64>() / vals.len() as f64)
        }
    } else {
        None
    };

    let baseline_dominant_freq = if !baseline_windows.is_empty() {
        baseline_windows
            .iter()
            .map(|w| w.dominant_freq)
            .sum::<f64>()
            / baseline_windows.len() as f64
    } else {
        0.0
    };
    let baseline_centroid = if !baseline_windows.is_empty() {
        baseline_windows
            .iter()
            .map(|w| w.spectral_centroid)
            .sum::<f64>()
            / baseline_windows.len() as f64
    } else {
        10.0
    };
    let baseline_band_powers = mean_band_powers(&baseline_windows);
    let post_spike_windows: Vec<&WindowMetrics> = windows
        .iter()
        .filter(|w| w.time_s > spike_window_time)
        .collect();

    let (nadir_entrainment, nadir_time) = if let Some(base_ent) = baseline_entrainment {
        let mut min_ent = base_ent;
        let mut min_time = spike_window_time;
        for w in &post_spike_windows {
            if let Some(er) = w.entrainment_ratio {
                if er < min_ent {
                    min_ent = er;
                    min_time = w.time_s;
                }
            }
        }
        (Some(min_ent), min_time)
    } else {
        (None, spike_window_time)
    };

    let peak_freq_deviation = post_spike_windows
        .iter()
        .map(|w| (w.dominant_freq - baseline_dominant_freq).abs())
        .fold(0.0_f64, f64::max);
    let recovery_50_ms = compute_recovery_time(
        &post_spike_windows,
        baseline_entrainment,
        0.50,
        spike_window_time,
    );
    let recovery_90_ms = compute_recovery_time(
        &post_spike_windows,
        baseline_entrainment,
        0.90,
        spike_window_time,
    );
    let bppr = compute_bppr(&baseline_band_powers, &post_spike_windows);
    let spectral_recovery_50_ms = compute_spectral_recovery(
        &baseline_band_powers,
        &baseline_windows,
        &post_spike_windows,
        0.50,
        spike_window_time,
    );
    let spectral_recovery_90_ms = compute_spectral_recovery(
        &baseline_band_powers,
        &baseline_windows,
        &post_spike_windows,
        0.90,
        spike_window_time,
    );
    let scdi_hz = compute_scdi(baseline_centroid, &post_spike_windows);
    let spectral_resilience = compute_spectral_resilience(
        bppr,
        spectral_recovery_50_ms,
        spectral_recovery_90_ms,
        scdi_hz,
    );

    DisturbResult {
        model_signature,
        windows,
        baseline_entrainment,
        baseline_dominant_freq,
        baseline_centroid,
        baseline_band_powers,
        nadir_entrainment,
        nadir_time,
        peak_freq_deviation,
        recovery_50_ms,
        recovery_90_ms,
        bppr,
        spectral_recovery_50_ms,
        spectral_recovery_90_ms,
        scdi_hz,
        spectral_resilience,
        bilateral,
        brightness,
        target_freq,
    }
}

/// Find first post-spike window where entrainment recovers to `fraction` of baseline.
fn compute_recovery_time(
    post_spike: &[&WindowMetrics],
    baseline_ent: Option<f64>,
    fraction: f64,
    spike_time: f64,
) -> Option<f64> {
    let baseline = baseline_ent?;
    let threshold = baseline * fraction;

    for w in post_spike {
        if let Some(er) = w.entrainment_ratio {
            if er >= threshold {
                return Some((w.time_s - spike_time) * 1000.0);
            }
        }
    }
    None
}

// ── Spectral resilience metrics (Priority 15) ──────────────────────────────
//
// Per Pfurtscheller & Lopes da Silva (1999): ERD% = (P(t) - R) / R × 100
// We adapt this to compute Band Power Preservation Ratio (BPPR),
// Spectral Recovery Time (SRT), and Spectral Centroid Deviation Integral
// (SCDI). All three work for any preset type including binaural beats.

/// Compute the mean band powers across a set of windows.
fn mean_band_powers(windows: &[&WindowMetrics]) -> [f64; 5] {
    if windows.is_empty() {
        return [0.2; 5];
    }
    let mut sum = [0.0_f64; 5];
    for w in windows {
        for b in 0..5 {
            sum[b] += w.band_powers[b];
        }
    }
    let n = windows.len() as f64;
    for b in 0..5 {
        sum[b] /= n;
    }
    sum
}

/// Band Power Preservation Ratio (BPPR) — per Pfurtscheller 1999.
///
/// Returns the worst-case fractional preservation of band power across
/// all 5 bands during/after the spike. Weighted by a simple "all bands
/// matter equally" approach (goal-specific weighting can be added later).
///
/// BPPR = min over post-spike windows of (Σ_b min(P_b(t)/P_b_baseline, 1.0)) / 5
fn compute_bppr(baseline_bp: &[f64; 5], post_spike: &[&WindowMetrics]) -> f64 {
    if post_spike.is_empty() {
        return 1.0;
    }

    let mut worst_preservation = 1.0_f64;

    for w in post_spike {
        let mut window_preservation = 0.0_f64;
        let mut count = 0;
        for b in 0..5 {
            if baseline_bp[b] > 1e-6 {
                let ratio = (w.band_powers[b] / baseline_bp[b]).min(2.0); // cap at 2x to avoid overshoot weighting
                                                                          // ERD: ratio < 1.0 means desynchronization
                                                                          // ERS: ratio > 1.0 means rebound — treat as preserved
                window_preservation += ratio.min(1.0);
                count += 1;
            }
        }
        if count > 0 {
            let p = window_preservation / count as f64;
            if p < worst_preservation {
                worst_preservation = p;
            }
        }
    }

    worst_preservation.clamp(0.0, 1.0)
}

/// Spectral Recovery Time — how fast band power deviation returns to baseline.
///
/// Uses a baseline-variance-aware threshold: recovery means the deviation
/// drops below `baseline_std + (1-fraction) × (nadir - baseline_std)`.
/// This correctly handles presets with ongoing spectral variation (movement,
/// asymmetric modulation) where the deviation never reaches zero because
/// the baseline itself fluctuates.
///
/// `pre_spike_windows` is used to compute the baseline variance.
fn compute_spectral_recovery(
    baseline_bp: &[f64; 5],
    pre_spike_windows: &[&WindowMetrics],
    post_spike: &[&WindowMetrics],
    fraction: f64,
    spike_time: f64,
) -> Option<f64> {
    if post_spike.is_empty() {
        return Some(0.0);
    }

    // Compute deviation at each window
    let deviation_of = |w: &WindowMetrics| -> f64 {
        let mut dev = 0.0_f64;
        for b in 0..5 {
            if baseline_bp[b] > 1e-6 {
                dev += ((w.band_powers[b] - baseline_bp[b]) / baseline_bp[b]).abs();
            }
        }
        dev
    };

    // Baseline deviation variance: how much the bands naturally fluctuate
    let baseline_std = if pre_spike_windows.len() > 2 {
        let baseline_devs: Vec<f64> = pre_spike_windows.iter().map(|w| deviation_of(w)).collect();
        let mean_dev = baseline_devs.iter().sum::<f64>() / baseline_devs.len() as f64;
        let variance = baseline_devs
            .iter()
            .map(|d| (d - mean_dev).powi(2))
            .sum::<f64>()
            / baseline_devs.len() as f64;
        variance.sqrt()
    } else {
        0.0
    };

    // Post-spike deviations
    let deviations: Vec<(f64, f64)> = post_spike
        .iter()
        .map(|w| (w.time_s, deviation_of(w)))
        .collect();

    // Find the nadir (maximum deviation after spike)
    let max_dev = deviations.iter().map(|(_, d)| *d).fold(0.0_f64, f64::max);
    if max_dev < 1e-6 {
        return Some(0.0);
    }

    // Threshold: baseline_std + (1-fraction) × excess above baseline_std
    // For 90% recovery: threshold = baseline_std + 10% of (nadir - baseline_std)
    // This means "recovered" = deviation is within the normal baseline fluctuation range
    let excess = (max_dev - baseline_std).max(0.0);
    let threshold = baseline_std + excess * (1.0 - fraction);

    let nadir_time = deviations
        .iter()
        .max_by(|a, b| a.1.partial_cmp(&b.1).unwrap())
        .map(|(t, _)| *t)
        .unwrap_or(spike_time);

    for &(time, dev) in &deviations {
        if time > nadir_time && dev <= threshold {
            return Some((time - spike_time) * 1000.0);
        }
    }
    None
}

/// Spectral Centroid Deviation Integral (SCDI).
///
/// Mean absolute centroid deviation from baseline across post-spike windows.
/// Lower is better. 0.0 = no spectral displacement.
fn compute_scdi(baseline_centroid: f64, post_spike: &[&WindowMetrics]) -> f64 {
    if post_spike.is_empty() {
        return 0.0;
    }
    let sum: f64 = post_spike
        .iter()
        .map(|w| (w.spectral_centroid - baseline_centroid).abs())
        .sum();
    sum / post_spike.len() as f64
}

/// Composite spectral resilience score ∈ [0, 1].
///
/// Combines BPPR (band preservation), SRT (recovery speed), and SCDI
/// (total displacement) into a single score. Works for all preset types.
///
/// SRT strategy: uses SRT 90% if available. If not (common for dynamic
/// presets with movement/modulation where the baseline itself fluctuates),
/// falls back to SRT 50% with a penalty factor. If neither is available,
/// SRT component scores 0.
fn compute_spectral_resilience(
    bppr: f64,
    srt_50_ms: Option<f64>,
    srt_90_ms: Option<f64>,
    scdi_hz: f64,
) -> f64 {
    let norm_srt = match srt_90_ms {
        Some(ms) => (ms / 2000.0).min(1.0),
        None => match srt_50_ms {
            // Fallback: SRT 50% available but 90% never reached.
            // The 50% recovery happened, so we give partial credit:
            // fast 50% recovery (< 1s) → norm ~0.5 (half credit)
            // slow 50% recovery (> 5s) → norm ~0.9 (nearly failed)
            Some(ms) => 0.5 + 0.5 * (ms / 10000.0).min(1.0),
            None => 1.0, // nothing recovered = worst case
        },
    };
    let norm_scdi = (scdi_hz / 5.0).min(1.0);

    (0.40 * bppr + 0.30 * (1.0 - norm_srt) + 0.30 * (1.0 - norm_scdi)).clamp(0.0, 1.0)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[derive(Debug, Clone, Copy, serde::Deserialize)]
    struct DisturbGoldenSnapshot {
        baseline_dominant_freq: f64,
        peak_freq_deviation: f64,
        bppr: f64,
        spectral_resilience: f64,
        baseline_centroid: f64,
        brightness: f64,
    }

    #[derive(serde::Deserialize)]
    struct DisturbGoldenPair {
        canonical: DisturbGoldenSnapshot,
        legacy_ablated: DisturbGoldenSnapshot,
    }

    #[derive(serde::Deserialize)]
    struct P01GoldenManifest {
        renderer_revision: String,
        disturb: DisturbGoldenPair,
    }

    fn p01_disturb_goldens() -> DisturbGoldenPair {
        let manifest: P01GoldenManifest =
            serde_json::from_str(include_str!("../baselines/goldens/p01_current_v1.json"))
                .expect("P01 golden manifest must be valid JSON");
        assert_eq!(
            manifest.renderer_revision,
            RendererRevision::DspBrownHfV2.as_str()
        );
        manifest.disturb
    }

    fn assert_disturb_snapshot(result: &DisturbResult, expected: DisturbGoldenSnapshot) {
        const EPS: f64 = 1e-12;
        for (field, actual, expected) in [
            (
                "baseline_dominant_freq",
                result.baseline_dominant_freq,
                expected.baseline_dominant_freq,
            ),
            (
                "peak_freq_deviation",
                result.peak_freq_deviation,
                expected.peak_freq_deviation,
            ),
            ("bppr", result.bppr, expected.bppr),
            (
                "spectral_resilience",
                result.spectral_resilience,
                expected.spectral_resilience,
            ),
            (
                "baseline_centroid",
                result.baseline_centroid,
                expected.baseline_centroid,
            ),
            ("brightness", result.brightness, expected.brightness),
        ] {
            assert!(
                (actual - expected).abs() < EPS,
                "{field} mismatch: actual={actual:.15} expected={expected:.15}"
            );
        }
    }

    fn make_window(time: f64, bp: [f64; 5], centroid: f64) -> WindowMetrics {
        WindowMetrics {
            time_s: time,
            entrainment_ratio: None,
            dominant_freq: 10.0,
            spectral_centroid: centroid,
            band_powers: bp,
        }
    }

    #[test]
    fn disturb_result_emits_canonical_signature_metadata() {
        let preset = crate::preset::Preset::default();
        let config = DisturbConfig {
            duration_secs: 4.0,
            ..DisturbConfig::default()
        };
        let result = run_disturb(&preset, &config);
        assert_eq!(result.model_signature.version, ModelVersion::LegacyV1);
        assert_eq!(
            result.model_signature.pipeline_variant,
            PipelineVariant::DisturbCanonical
        );
        assert_eq!(
            result.model_signature.normalization_mode,
            NormalizationMode::GlobalPerEar
        );
        assert_eq!(
            result.model_signature.auditory_flags.assr_enabled,
            config.assr_enabled
        );
        assert_eq!(
            result.model_signature.auditory_flags.thalamic_gate_enabled,
            config.thalamic_gate_enabled
        );
        assert_eq!(
            result
                .model_signature
                .auditory_flags
                .physiological_thalamic_gate_enabled,
            config.physiological_thalamic_gate_enabled
        );
        assert_eq!(
            result.model_signature.auditory_flags.cet_enabled,
            config.cet_enabled
        );
        assert_eq!(
            result.model_signature.auditory_flags.habituation_enabled,
            config.habituation_enabled
        );
        assert_eq!(
            result.model_signature.neural_flags.stochastic_jr_enabled,
            config.stochastic_jr_enabled
        );
        assert_eq!(
            result.model_signature.audio_sample_rate_hz,
            crate::pipeline::SAMPLE_RATE
        );
        assert_eq!(
            result.model_signature.neural_decimation_factor,
            crate::pipeline::DECIMATION_FACTOR
        );
        assert_eq!(
            result.model_signature.neural_sample_rate_hz.to_bits(),
            crate::pipeline::NEURAL_SR.to_bits()
        );
        assert_eq!(
            result.model_signature.seeds.disturbance_left_spike_seed,
            Some(DISTURB_LEFT_SPIKE_SEED)
        );
        assert_eq!(
            result.model_signature.seeds.disturbance_right_spike_seed,
            Some(DISTURB_RIGHT_SPIKE_SEED)
        );
    }

    #[test]
    fn disturb_result_emits_legacy_signature_metadata() {
        let preset = crate::preset::Preset::default();
        let mut config = DisturbConfig {
            duration_secs: 4.0,
            ..DisturbConfig::default()
        };
        config.mode = DisturbanceMode::LegacyAblated;
        let result = run_disturb(&preset, &config);
        assert_eq!(
            result.model_signature.pipeline_variant,
            PipelineVariant::DisturbLegacyAblated
        );
        assert_eq!(
            result.model_signature.normalization_mode,
            NormalizationMode::PerBandPerEar
        );
    }

    #[test]
    fn canonical_disturb_zero_spike_matches_canonical_cortical_path() {
        let mut preset = crate::preset::Preset::default();
        preset.source_count = 1;
        preset.objects[0].active = true;
        preset.objects[0].color = 2;
        preset.objects[0].volume = 0.8;
        preset.objects[0].bass_mod.kind = 4;
        preset.objects[0].bass_mod.param_a = 6.0;
        preset.objects[0].bass_mod.param_b = 0.7;

        let config = DisturbConfig {
            duration_secs: 4.0,
            spike_gain: 0.0,
            ..DisturbConfig::default()
        };
        let disturb_result = run_disturb(&preset, &config);
        let sim_cfg = config.canonical_simulation_config();
        let eval = crate::pipeline::evaluate_preset_detailed(
            &preset,
            &crate::scoring::Goal::new(crate::scoring::GoalKind::Sleep),
            &sim_cfg,
        );

        assert_eq!(
            disturb_result.bilateral.combined.eeg.len(),
            eval.bilateral.combined.eeg.len()
        );
        assert_eq!(
            disturb_result.bilateral.combined.dominant_freq.to_bits(),
            eval.bilateral.combined.dominant_freq.to_bits()
        );
        for (a, b) in disturb_result
            .bilateral
            .combined
            .eeg
            .iter()
            .zip(eval.bilateral.combined.eeg.iter())
        {
            assert_eq!(a.to_bits(), b.to_bits());
        }
    }

    #[test]
    fn canonical_and_legacy_disturb_metadata_are_explicitly_distinct() {
        let mut preset = crate::preset::Preset::default();
        preset.source_count = 1;
        preset.objects[0].active = true;
        preset.objects[0].color = 0;
        preset.objects[0].volume = 0.85;
        preset.objects[0].bass_mod.kind = 4;
        preset.objects[0].bass_mod.param_a = 14.0;
        preset.objects[0].bass_mod.param_b = 0.8;

        let canonical = DisturbConfig {
            duration_secs: 4.0,
            ..DisturbConfig::default()
        };
        let mut legacy = DisturbConfig {
            duration_secs: 4.0,
            ..DisturbConfig::default()
        };
        legacy.mode = DisturbanceMode::LegacyAblated;

        let canonical_result = run_disturb(&preset, &canonical);
        let legacy_result = run_disturb(&preset, &legacy);

        assert_eq!(
            canonical_result.model_signature.pipeline_variant,
            PipelineVariant::DisturbCanonical
        );
        assert_eq!(
            legacy_result.model_signature.pipeline_variant,
            PipelineVariant::DisturbLegacyAblated
        );
        assert_eq!(
            canonical_result.model_signature.normalization_mode,
            NormalizationMode::GlobalPerEar
        );
        assert_eq!(
            legacy_result.model_signature.normalization_mode,
            NormalizationMode::PerBandPerEar
        );
        assert!(
            (canonical_result.baseline_dominant_freq - legacy_result.baseline_dominant_freq).abs()
                > 1e-9
                || (canonical_result.peak_freq_deviation - legacy_result.peak_freq_deviation).abs()
                    > 1e-9
        );
    }

    fn fixture_disturb_reference_preset() -> crate::preset::Preset {
        let mut preset = crate::preset::Preset::default();
        preset.source_count = 2;
        preset.objects[0].active = true;
        preset.objects[0].color = 2; // brown
        preset.objects[0].volume = 0.82;
        preset.objects[0].x = -2.0;
        preset.objects[0].reverb_send = 0.75;
        preset.objects[0].bass_mod.kind = 4;
        preset.objects[0].bass_mod.param_a = 6.0;
        preset.objects[0].bass_mod.param_b = 0.85;
        preset.objects[0].satellite_mod.kind = 2;
        preset.objects[0].satellite_mod.param_a = 3.0;
        preset.objects[0].satellite_mod.param_b = 0.5;

        preset.objects[1].active = true;
        preset.objects[1].color = 0; // white
        preset.objects[1].volume = 0.68;
        preset.objects[1].x = 2.3;
        preset.objects[1].bass_mod.kind = 5;
        preset.objects[1].bass_mod.param_a = 14.0;
        preset.objects[1].bass_mod.param_b = 0.65;
        preset
    }

    #[test]
    #[ignore]
    fn print_disturb_stage1_golden_snapshots() {
        let preset = fixture_disturb_reference_preset();
        let canonical = DisturbConfig {
            duration_secs: 6.0,
            ..DisturbConfig::default()
        };
        let mut legacy = DisturbConfig {
            duration_secs: 6.0,
            ..DisturbConfig::default()
        };
        legacy.mode = DisturbanceMode::LegacyAblated;

        let c = run_disturb(&preset, &canonical);
        let l = run_disturb(&preset, &legacy);
        println!(
            "canonical: baseline_dom={:.15} peak_dev={:.15} bppr={:.15} spectral_resilience={:.15} baseline_centroid={:.15} brightness={:.15}",
            c.baseline_dominant_freq,
            c.peak_freq_deviation,
            c.bppr,
            c.spectral_resilience,
            c.baseline_centroid,
            c.brightness
        );
        println!(
            "legacy: baseline_dom={:.15} peak_dev={:.15} bppr={:.15} spectral_resilience={:.15} baseline_centroid={:.15} brightness={:.15}",
            l.baseline_dominant_freq,
            l.peak_freq_deviation,
            l.bppr,
            l.spectral_resilience,
            l.baseline_centroid,
            l.brightness
        );
    }

    #[test]
    fn disturb_canonical_golden_snapshot_reference_case() {
        let preset = fixture_disturb_reference_preset();
        let config = DisturbConfig {
            duration_secs: 6.0,
            ..DisturbConfig::default()
        };
        let result = run_disturb(&preset, &config);

        assert_eq!(
            result.model_signature.pipeline_variant,
            PipelineVariant::DisturbCanonical
        );
        assert_eq!(
            result.model_signature.normalization_mode,
            NormalizationMode::GlobalPerEar
        );
        assert_disturb_snapshot(&result, p01_disturb_goldens().canonical);
    }

    #[test]
    fn disturb_legacy_ablated_golden_snapshot_reference_case() {
        let preset = fixture_disturb_reference_preset();
        let mut config = DisturbConfig {
            duration_secs: 6.0,
            ..DisturbConfig::default()
        };
        config.mode = DisturbanceMode::LegacyAblated;
        let result = run_disturb(&preset, &config);

        assert_eq!(
            result.model_signature.pipeline_variant,
            PipelineVariant::DisturbLegacyAblated
        );
        assert_eq!(
            result.model_signature.normalization_mode,
            NormalizationMode::PerBandPerEar
        );
        assert_disturb_snapshot(&result, p01_disturb_goldens().legacy_ablated);
    }

    #[test]
    fn disturb_is_deterministic_with_fixed_spike_seeds() {
        let preset = fixture_disturb_reference_preset();
        let config = DisturbConfig {
            duration_secs: 6.0,
            ..DisturbConfig::default()
        };
        let r1 = run_disturb(&preset, &config);
        let r2 = run_disturb(&preset, &config);

        assert_eq!(r1.windows.len(), r2.windows.len());
        assert_eq!(
            r1.baseline_dominant_freq.to_bits(),
            r2.baseline_dominant_freq.to_bits()
        );
        assert_eq!(
            r1.baseline_centroid.to_bits(),
            r2.baseline_centroid.to_bits()
        );
        assert_eq!(r1.bppr.to_bits(), r2.bppr.to_bits());
        assert_eq!(
            r1.spectral_resilience.to_bits(),
            r2.spectral_resilience.to_bits()
        );
    }

    #[test]
    fn seeded_disturbance_replays_and_changes_by_replicate() {
        let tree = crate::reproducibility::SeedTreeV1::new(42);
        let run = |replicate_index| {
            let mut auditory = crate::pipeline::AuditoryPreparedState {
                rendered_audio: crate::acoustic_score::RenderedStereoAudio::new(
                    48_000,
                    Vec::new(),
                    Vec::new(),
                ),
                left_bands_dec: std::array::from_fn(|_| vec![0.0; 100]),
                right_bands_dec: std::array::from_fn(|_| vec![0.0; 100]),
                left_energy: [0.0; 4],
                right_energy: [0.0; 4],
                band_energy_fractions: [0.0; 4],
                cet_envelope_ref: None,
                brightness: 0.0,
                arousal: 0.0,
                arousal_source: crate::auditory::ArousalSource::NeutralDefault,
                thalamic_band_shifts: [0.0; 4],
                target_lfo_freq: None,
                assr_effective_gain: None,
                level_diagnostics: None,
                candidate_left_channels: None,
                candidate_right_channels: None,
            };
            apply_seeded_auditory_perturbation(
                &mut auditory,
                AuditoryPerturbation::Spike(SpikeSpec {
                    time_s: 0.01,
                    duration_s: 0.02,
                    gain: 0.8,
                }),
                tree.evaluation(crate::reproducibility::SeedPanel::Disturb, replicate_index),
            );
            (auditory.left_bands_dec, auditory.right_bands_dec)
        };
        assert_eq!(run(0), run(0));
        assert_ne!(run(0), run(1));
    }

    // ═══ BPPR tests ═══

    #[test]
    fn bppr_perfect_when_no_change() {
        let baseline = [0.05, 0.10, 0.50, 0.30, 0.05];
        let w = make_window(5.5, baseline, 10.0);
        let post = vec![&w];
        let bppr = compute_bppr(&baseline, &post);
        assert!(
            (bppr - 1.0).abs() < 1e-6,
            "No change → BPPR=1.0, got {bppr}"
        );
    }

    #[test]
    fn bppr_drops_when_bands_shift() {
        let baseline = [0.05, 0.10, 0.50, 0.30, 0.05];
        let spike_bp = [0.20, 0.20, 0.10, 0.40, 0.10]; // alpha collapsed, others shifted
        let w = make_window(5.5, spike_bp, 10.0);
        let post = vec![&w];
        let bppr = compute_bppr(&baseline, &post);
        // BPPR measures WORST-CASE preservation across all bands.
        // Alpha drops from 0.50 to 0.10 = 20% preserved.
        // But BPPR is averaged across bands, so it's ~0.84 not ~0.20.
        // The metric should be < 1.0 for any band shift.
        assert!(bppr < 1.0, "Band shift → BPPR < 1.0, got {bppr}");
        assert!(bppr > 0.0, "BPPR should be positive, got {bppr}");

        // Total collapse should produce very low BPPR
        let total_collapse = [0.01, 0.01, 0.01, 0.01, 0.96]; // all in gamma
        let w2 = make_window(5.5, total_collapse, 10.0);
        let bppr2 = compute_bppr(&baseline, &[&w2]);
        assert!(bppr2 < 0.3, "Total collapse → BPPR < 0.3, got {bppr2}");
    }

    #[test]
    fn bppr_in_unit_range() {
        let baseline = [0.05, 0.10, 0.50, 0.30, 0.05];
        for alpha in [0.0, 0.10, 0.30, 0.50, 0.80] {
            let bp = [0.10, 0.10, alpha, 0.80 - alpha, 0.0];
            let w = make_window(5.5, bp, 10.0);
            let bppr = compute_bppr(&baseline, &[&w]);
            assert!(bppr >= 0.0 && bppr <= 1.0, "BPPR {bppr} out of [0,1]");
        }
    }

    // ═══ SRT tests ═══

    #[test]
    fn spectral_recovery_zero_when_no_deviation() {
        let baseline = [0.05, 0.10, 0.50, 0.30, 0.05];
        let pre = make_window(3.0, baseline, 10.0);
        let w = make_window(5.5, baseline, 10.0);
        let srt = compute_spectral_recovery(&baseline, &[&pre], &[&w], 0.50, 5.0);
        assert_eq!(srt, Some(0.0), "No deviation → SRT=0, got {srt:?}");
    }

    #[test]
    fn spectral_recovery_positive_after_spike() {
        let baseline = [0.05, 0.10, 0.50, 0.30, 0.05];
        let pre = make_window(3.0, baseline, 10.0);
        let spike_bp = [0.20, 0.20, 0.10, 0.40, 0.10];
        let w1 = make_window(5.2, spike_bp, 15.0);
        let w2 = make_window(5.5, [0.10, 0.15, 0.30, 0.35, 0.10], 12.0);
        let w3 = make_window(5.8, baseline, 10.0);
        let srt = compute_spectral_recovery(&baseline, &[&pre], &[&w1, &w2, &w3], 0.90, 5.0);
        assert!(srt.is_some(), "Should recover");
        assert!(srt.unwrap() > 0.0, "Recovery time should be positive");
    }

    // ═══ SCDI tests ═══

    #[test]
    fn scdi_zero_when_no_deviation() {
        let w = make_window(5.5, [0.2; 5], 10.0);
        let scdi = compute_scdi(10.0, &[&w]);
        assert!(
            (scdi - 0.0).abs() < 1e-6,
            "No deviation → SCDI=0, got {scdi}"
        );
    }

    #[test]
    fn scdi_positive_when_centroid_shifts() {
        let w1 = make_window(5.5, [0.2; 5], 15.0); // centroid shifted +5
        let w2 = make_window(6.0, [0.2; 5], 12.0); // partially recovered
        let scdi = compute_scdi(10.0, &[&w1, &w2]);
        assert!(scdi > 0.0, "Centroid shift → SCDI > 0, got {scdi}");
        assert!(
            (scdi - 3.5).abs() < 0.01,
            "SCDI should be (5+2)/2=3.5, got {scdi}"
        );
    }

    // ═══ Composite resilience tests ═══

    #[test]
    fn resilience_perfect_when_no_disturbance() {
        let r = compute_spectral_resilience(1.0, Some(0.0), Some(0.0), 0.0);
        assert!((r - 1.0).abs() < 1e-6, "Perfect → 1.0, got {r}");
    }

    #[test]
    fn resilience_zero_when_worst_case() {
        let r = compute_spectral_resilience(0.0, None, None, 10.0);
        assert!((r - 0.0).abs() < 1e-6, "Worst case → 0.0, got {r}");
    }

    #[test]
    fn resilience_fallback_to_srt50_when_90_unavailable() {
        // SRT 90% not recovered but SRT 50% is — should get partial credit
        let r_with_90 = compute_spectral_resilience(0.5, Some(500.0), Some(500.0), 1.0);
        let r_only_50 = compute_spectral_resilience(0.5, Some(500.0), None, 1.0);
        assert!(
            r_only_50 > 0.0,
            "Should get partial credit with SRT 50% fallback"
        );
        // Fallback gives norm_srt = 0.5 + 0.5*(500/10000) = 0.525
        // With 90%: norm_srt = 500/2000 = 0.25
        // So fallback scores lower (higher norm_srt → lower score)
        assert!(
            r_only_50 < r_with_90,
            "Fallback ({r_only_50:.3}) should score lower than full recovery ({r_with_90:.3})"
        );
    }

    #[test]
    fn resilience_in_unit_range() {
        for bppr in [0.0, 0.3, 0.5, 0.8, 1.0] {
            for srt90 in [None, Some(0.0), Some(500.0), Some(2000.0)] {
                for srt50 in [None, Some(0.0), Some(1000.0), Some(5000.0)] {
                    for scdi in [0.0, 1.0, 3.0, 5.0, 10.0] {
                        let r = compute_spectral_resilience(bppr, srt50, srt90, scdi);
                        assert!(r >= 0.0 && r <= 1.0,
                            "resilience {r} out of [0,1] for bppr={bppr} srt50={srt50:?} srt90={srt90:?} scdi={scdi}");
                    }
                }
            }
        }
    }

    // ═══ Band power sum test ═══

    #[test]
    fn band_powers_sum_to_one() {
        // Create a simple sine signal and verify band powers sum to ~1.0
        let sr = 1000.0;
        let n: usize = 500;
        let signal: Vec<f64> = (0..n)
            .map(|i| (2.0 * std::f64::consts::PI * 10.0 * i as f64 / sr).sin())
            .collect();
        let fft_len = n.next_power_of_two();
        let mut planner = FftPlanner::<f64>::new();
        let fft = planner.plan_fft_forward(fft_len);
        let w = analyze_window(&signal, sr, None, &fft, fft_len);
        let sum: f64 = w.band_powers.iter().sum();
        assert!(
            (sum - 1.0).abs() < 0.01,
            "Band powers should sum to ~1.0, got {sum}"
        );
    }
}
