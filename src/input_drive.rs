//! Explicit engineering contract for the existing Candidate input mapping.
//! The frozen WC kernel owns all mathematics and random-number consumption.
use crate::{
    auditory::{assr_analysis::signal_hash, CochlearChannelInput, GammatoneFilterbank},
    brain_type::BrainType,
    level_calibration::{
        CANDIDATE_DRIVE_ABS_LIMIT, MODEL_REFERENCE_LEVEL_DB_SPL, REFERENCE_PRESSURE_PA,
    },
    neural::candidate_dynamics::{self as wc, CandidateDynamicResponse, CandidateDynamicsSnapshot},
    reproducibility::EvaluationSeedPlan,
};
use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum InputDriveRevision {
    FixedPressureMeanV1,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct InputDriveSnapshot {
    pub revision: InputDriveRevision,
    pub evidence: String,
    pub pressure_reference_rms_pa: f64,
    pub envelope_reference_level_db: f64,
    pub envelope_reference_peak_pa: f64,
    pub channel_center_frequencies_hz: Vec<f64>,
    pub sample_rate_hz: f64,
    pub envelope_unit: String,
    pub neural_drive_unit: String,
    pub pooling: String,
    pub compression: String,
    pub input_gain_source: String,
    pub noise_std_source: String,
    pub noise_tau_source: String,
}
impl InputDriveRevision {
    pub fn snapshot(self) -> InputDriveSnapshot {
        InputDriveSnapshot {
            revision: self,
            evidence: "engineering_prior_unvalidated".into(),
            pressure_reference_rms_pa: REFERENCE_PRESSURE_PA,
            envelope_reference_level_db: MODEL_REFERENCE_LEVEL_DB_SPL,
            envelope_reference_peak_pa: REFERENCE_PRESSURE_PA
                * 10_f64.powf(MODEL_REFERENCE_LEVEL_DB_SPL / 20.)
                * 2_f64.sqrt(),
            channel_center_frequencies_hz: GammatoneFilterbank::new(48000.).center_frequencies(),
            sample_rate_hz: 1000.,
            envelope_unit: "dimensionless_pressure_amplitude_ratio_to_reference_sine_peak".into(),
            neural_drive_unit: "dimensionless_sigmoid_argument_not_spikes_per_second".into(),
            pooling: "clip_each_channel_at_zero_then_equal_mean_32_channels_per_ear".into(),
            compression:
                "x/(1+x); stimulus_increment=input_gain*x/(1+x); no_stimulus_normalization".into(),
            input_gain_source: "candidate_dynamics.parameters.input_gain".into(),
            noise_std_source: "candidate_dynamics.config.noise_std".into(),
            noise_tau_source: "candidate_dynamics.noise_tau_secs".into(),
        }
    }
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct DriveStatistics {
    pub mean: f64,
    pub peak: f64,
    pub ac_rms: f64,
}
fn statistics(x: &[f64]) -> DriveStatistics {
    let mean = x.iter().sum::<f64>() / x.len() as f64;
    DriveStatistics {
        mean,
        peak: x.iter().copied().fold(0., f64::max),
        ac_rms: (x.iter().map(|v| (v - mean).powi(2)).sum::<f64>() / x.len() as f64).sqrt(),
    }
}
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct EarInputDriveDiagnostics {
    /// Hash of every pooled sample passed to the solver, including guards.
    pub input_blake3: String,
    pub window_input_blake3: String,
    pub input: DriveStatistics,
    /// Excludes baseline, arousal offset and OU noise; same evaluation order as WC.
    pub stimulus_increment: DriveStatistics,
    pub max_compression_fraction: f64,
    pub mean_compression_loss: f64,
    pub negative_channel_samples_full: usize,
    pub negative_channel_samples_window: usize,
}
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct InputDriveDiagnostics {
    pub revision: InputDriveRevision,
    pub sample_rate_hz: f64,
    pub time_origin_secs: f64,
    pub sample_count: usize,
    /// Half-open interval, relative to time_origin_secs, matching cortical guards.
    pub valid_start_sample: usize,
    pub valid_end_sample: usize,
    pub left: EarInputDriveDiagnostics,
    pub right: EarInputDriveDiagnostics,
}

pub fn validate_channels(
    channels: &CochlearChannelInput,
    sample_rate_hz: f64,
) -> Result<(), String> {
    let expected = InputDriveRevision::FixedPressureMeanV1.snapshot();
    if sample_rate_hz != expected.sample_rate_hz
        || channels.center_frequencies_hz != expected.channel_center_frequencies_hz
        || channels.envelopes.len() != 32
    {
        return Err(
            "input drive requires the complete ordered 32-channel FIR front-end at 1 kHz".into(),
        );
    }
    let n = channels.envelopes[0].len();
    if n <= 1006
        || channels.envelopes.iter().any(|c| {
            c.len() != n
                || c.iter()
                    .any(|x| !x.is_finite() || x.abs() > CANDIDATE_DRIVE_ABS_LIMIT)
        })
    {
        return Err(
            "input drive channels must have equal guarded lengths and finite in-range values"
                .into(),
        );
    }
    Ok(())
}
fn ear_diagnostics(
    channels: &CochlearChannelInput,
    input: &[f64],
    gain: f64,
    start: usize,
    end: usize,
) -> EarInputDriveDiagnostics {
    let window = &input[start..end];
    let increment: Vec<_> = window.iter().map(|x| gain * x / (1. + x)).collect();
    EarInputDriveDiagnostics {
        input_blake3: signal_hash(input),
        window_input_blake3: signal_hash(window),
        input: statistics(window),
        stimulus_increment: statistics(&increment),
        max_compression_fraction: window.iter().map(|x| x / (1. + x)).fold(0., f64::max),
        mean_compression_loss: window.iter().map(|x| x - x / (1. + x)).sum::<f64>()
            / window.len() as f64,
        negative_channel_samples_full: channels
            .envelopes
            .iter()
            .flatten()
            .filter(|x| **x < 0.)
            .count(),
        negative_channel_samples_window: channels
            .envelopes
            .iter()
            .map(|c| c[start..end].iter().filter(|x| **x < 0.).count())
            .sum(),
    }
}
/// Validate and observe the existing solver without changing its inputs or RNG.
#[allow(clippy::too_many_arguments)]
pub fn simulate(
    left: &CochlearChannelInput,
    right: &CochlearChannelInput,
    snapshot: &CandidateDynamicsSnapshot,
    arousal: f64,
    seeds: EvaluationSeedPlan,
    time_origin_secs: f64,
    sample_rate_hz: f64,
    revision: InputDriveRevision,
) -> Result<(CandidateDynamicResponse, InputDriveDiagnostics), String> {
    validate_channels(left, sample_rate_hz)?;
    validate_channels(right, sample_rate_hz)?;
    snapshot.config.validate()?;
    if left.envelopes[0].len() != right.envelopes[0].len()
        || !time_origin_secs.is_finite()
        || time_origin_secs < 0.
        || !arousal.is_finite()
        || !(0.0..=1.0).contains(&arousal)
        || !BrainType::all()
            .iter()
            .any(|b| snapshot.config.snapshot(*b) == *snapshot)
    {
        return Err("invalid input timing, bilateral lengths, arousal or dynamics snapshot".into());
    }
    let response = wc::simulate(left, right, snapshot, arousal, seeds, time_origin_secs);
    let l = wc::pool_channels(left);
    let r = wc::pool_channels(right);
    let start = response.valid_start_sample;
    let end = response.valid_end_sample;
    let diagnostics = InputDriveDiagnostics {
        revision,
        sample_rate_hz,
        time_origin_secs,
        sample_count: l.len(),
        valid_start_sample: start,
        valid_end_sample: end,
        left: ear_diagnostics(left, &l, snapshot.parameters.input_gain, start, end),
        right: ear_diagnostics(right, &r, snapshot.parameters.input_gain, start, end),
    };
    if diagnostics.left.input_blake3 != response.left.input_blake3
        || diagnostics.right.input_blake3 != response.right.input_blake3
    {
        return Err("diagnostics do not describe the actual solver input".into());
    }
    Ok((response, diagnostics))
}
