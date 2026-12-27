//! P-05A: response measurements, never a biological transfer or score input.
//! Hann complex demodulation retains the measured reference phase. Independent
//! trials, time windows and cochlear channels are deliberately distinct axes.
use rand::{Rng, SeedableRng};
use rand_chacha::ChaCha12Rng;
use rustfft::num_complex::Complex;
use serde::{Deserialize, Serialize};
use std::{collections::HashSet, f64::consts::PI, ops::Range};

pub const REVISION: &str = "rendered_assr_v1";
const EPS: f64 = 1e-18;

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct AssrAnalysisConfig {
    pub revision: String,
    pub estimator: String,
    pub cycles_per_window: f64,
    pub minimum_window_secs: f64,
    pub minimum_windows: usize,
    pub minimum_snr_db: f64,
    pub minimum_independent_trials: usize,
    pub surrogate_count: usize,
    pub surrogate_seed: u64,
    pub family_alpha: f64,
    /// Includes all reference/target comparisons in the experiment.
    pub family_comparisons: usize,
    pub pipeline_start_guard_secs: f64,
    pub pipeline_end_guard_secs: f64,
}

impl Default for AssrAnalysisConfig {
    fn default() -> Self {
        Self {
            revision: REVISION.into(),
            estimator: "hann_complex_demodulation_nonoverlapping_v1".into(),
            cycles_per_window: 4.0,
            minimum_window_secs: 0.5,
            minimum_windows: 2,
            minimum_snr_db: 6.0,
            minimum_independent_trials: 8,
            surrogate_count: 999,
            surrogate_seed: 505,
            family_alpha: 0.05,
            family_comparisons: 1,
            pipeline_start_guard_secs: 1.0,
            pipeline_end_guard_secs: 0.006,
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum TargetOrigin {
    AudioPeak,
    Protocol,
}

#[derive(Debug, Clone, Copy, PartialEq, Serialize, Deserialize)]
pub struct AssrTarget {
    pub frequency_hz: f64,
    pub origin: TargetOrigin,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum ResponseSource {
    Synthetic,
    LegacyModel,
    CandidateDynamic,
    ObservedEeg,
}

/// Valid range is the intersection after startup/filter-edge rejection. The
/// caller supplies aligned signals; no inferred or optimized lag is applied.
pub struct AssrTrial<'a> {
    pub id: &'a str,
    pub reference: &'a [f64],
    pub response: Option<&'a [f64]>,
    pub valid: Range<usize>,
    pub time_origin_secs: f64,
    pub independent: bool,
    /// Explicit paired stimulus/response event times in seconds on the common clock.
    pub timing_markers: Option<&'a [(f64, f64)]>,
}

pub struct AssrInput<'a> {
    pub reference_id: &'a str,
    pub ear: &'a str,
    pub carrier_hz: Option<f64>,
    pub level_profile_id: Option<&'a str>,
    pub sample_rate_hz: f64,
    pub response_source: ResponseSource,
    pub response_unit: &'a str,
    pub targets: &'a [AssrTarget],
    pub trials: &'a [AssrTrial<'a>],
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum MeasurementStatus {
    Available,
    NoResponse,
    TooShort,
    UnresolvedFrequencies,
    NoReference,
    LowSnr,
    InsufficientIndependentTrials,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct AssrRateMeasurement {
    pub target: AssrTarget,
    pub status: MeasurementStatus,
    pub independent_trial_status: MeasurementStatus,
    pub analyzed_trials: usize,
    pub independent_trials: usize,
    pub valid_windows: usize,
    pub duration_secs: f64,
    pub rayleigh_resolution_hz: f64,
    pub window_secs: f64,
    pub reference_peak_amplitude: Option<f64>,
    pub response_peak_amplitude: Option<f64>,
    /// Mean squared peak amplitude / 2, in response_unit squared.
    pub total_power: Option<f64>,
    pub evoked_power: Option<f64>,
    pub reference_snr_db: Option<f64>,
    pub response_snr_db: Option<f64>,
    /// Descriptive consistency across nonoverlapping demodulation windows.
    pub time_plv: Option<f64>,
    pub mean_phase_rad: Option<f64>,
    /// Circular lag in [0, period); NOT absolute neural latency.
    pub lag_modulo_period_ms: Option<f64>,
    pub itpc: Option<f64>,
    pub ppc: Option<f64>,
    pub ppc_jackknife_standard_error: Option<f64>,
    pub phase_randomization_p: Option<f64>,
    pub synchronized_after_family_correction: Option<bool>,
    /// Measured circular dispersion of trial phase lags, not cycle jitter.
    pub trial_lag_circular_sd_ms: Option<f64>,
    pub absolute_latency_ms: Option<f64>,
    pub cycle_jitter_ms: Option<f64>,
    pub latency_status: String,
    pub control_total_power_delta: Option<f64>,
    pub control_status: String,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct AssrTrialProvenance {
    pub id: String,
    pub time_origin_secs: f64,
    pub valid_start: usize,
    pub valid_end: usize,
    pub independent: bool,
    pub reference_blake3: String,
    pub response_blake3: Option<String>,
    pub timing_markers: Vec<(f64, f64)>,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct AssrAnalysis {
    pub config: AssrAnalysisConfig,
    pub reference_id: String,
    pub ear: String,
    pub carrier_hz: Option<f64>,
    pub level_profile_id: Option<String>,
    pub sample_rate_hz: f64,
    pub response_source: ResponseSource,
    pub response_unit: String,
    pub trials: Vec<AssrTrialProvenance>,
    pub rates: Vec<AssrRateMeasurement>,
    pub scope: String,
    pub stimulus_status: String,
}

pub fn signal_hash(x: &[f64]) -> String {
    let mut h = blake3::Hasher::new();
    for v in x {
        h.update(&v.to_le_bytes());
    }
    h.finalize().to_hex().to_string()
}

fn coefficient(x: &[f64], fs: f64, f: f64) -> Complex<f64> {
    let mean = x.iter().sum::<f64>() / x.len() as f64;
    let mut z = Complex::new(0.0, 0.0);
    let mut sum_w = 0.0;
    // Periodic Hann: coherent peak amplitude for bin-centred sinusoids.
    for (i, &v) in x.iter().enumerate() {
        let w = 0.5 - 0.5 * (2.0 * PI * i as f64 / x.len() as f64).cos();
        z += Complex::from_polar((v - mean) * w, -2.0 * PI * f * i as f64 / fs);
        sum_w += w;
    }
    z * (2.0 / sum_w)
}

fn snr(x: &[f64], fs: f64, f: f64, targets: &[AssrTarget]) -> Option<f64> {
    let df = fs / x.len() as f64;
    let mut noise = Vec::new();
    for k in [-6.0, -5.0, -4.0, -3.0, 3.0, 4.0, 5.0, 6.0] {
        let side = f + k * df;
        if side < 0.5 || side > 80.0 {
            continue;
        }
        if targets.iter().any(|t| {
            (1..=(80.0 / t.frequency_hz) as usize)
                .any(|h| (side - h as f64 * t.frequency_hz).abs() < 2.0 * df)
        }) {
            continue;
        }
        noise.push(coefficient(x, fs, side).norm_sqr());
    }
    if noise.len() < 3 {
        return None;
    }
    let p = coefficient(x, fs, f).norm_sqr();
    if p <= EPS {
        return None;
    }
    // Finite numerical ceiling; this does not represent a noise-free EEG.
    Some(
        (10.0 * (p / (noise.iter().sum::<f64>() / noise.len() as f64).max(EPS)).log10()).min(180.0),
    )
}

fn avg(xs: &[f64]) -> Option<f64> {
    (!xs.is_empty()).then(|| xs.iter().sum::<f64>() / xs.len() as f64)
}

fn empty(target: AssrTarget, duration: f64, window: f64) -> AssrRateMeasurement {
    AssrRateMeasurement {
        target,
        status: MeasurementStatus::TooShort,
        independent_trial_status: MeasurementStatus::InsufficientIndependentTrials,
        analyzed_trials: 0,
        independent_trials: 0,
        valid_windows: 0,
        duration_secs: duration,
        rayleigh_resolution_hz: if duration > 0.0 { 1.0 / duration } else { 0.0 },
        window_secs: window,
        reference_peak_amplitude: None,
        response_peak_amplitude: None,
        total_power: None,
        evoked_power: None,
        reference_snr_db: None,
        response_snr_db: None,
        time_plv: None,
        mean_phase_rad: None,
        lag_modulo_period_ms: None,
        itpc: None,
        ppc: None,
        ppc_jackknife_standard_error: None,
        phase_randomization_p: None,
        synchronized_after_family_correction: None,
        trial_lag_circular_sd_ms: None,
        absolute_latency_ms: None,
        cycle_jitter_ms: None,
        latency_status: "phase_modulo_period_only_no_cycle_markers".into(),
        control_total_power_delta: None,
        control_status: "missing_matched_control".into(),
    }
}

/// Phase randomization is conditional on explicitly independent trials. It is
/// not a significance test of the time-window PLV or of biological efficacy.
fn phase_p(phases: &[Complex<f64>], config: &AssrAnalysisConfig) -> f64 {
    let actual = phases.iter().sum::<Complex<f64>>().norm();
    let mut rng = ChaCha12Rng::seed_from_u64(config.surrogate_seed);
    let mut greater = 0;
    for _ in 0..config.surrogate_count {
        let z: Complex<f64> = phases
            .iter()
            .map(|_| Complex::from_polar(1.0, rng.gen::<f64>() * 2.0 * PI))
            .sum();
        if z.norm() >= actual {
            greater += 1;
        }
    }
    (greater + 1) as f64 / (config.surrogate_count + 1) as f64
}

pub fn analyze_assr(
    input: &AssrInput<'_>,
    config: &AssrAnalysisConfig,
) -> Result<AssrAnalysis, String> {
    let defaults = AssrAnalysisConfig::default();
    if config.revision != REVISION
        || config.estimator != defaults.estimator
        || !config.cycles_per_window.is_finite()
        || config.cycles_per_window < 4.0
        || !config.minimum_window_secs.is_finite()
        || config.minimum_window_secs <= 0.0
        || config.minimum_windows < 2
        || !config.minimum_snr_db.is_finite()
        || config.minimum_independent_trials < 2
        || config.surrogate_count < 99
        || config.surrogate_count > 100_000
        || !config.family_alpha.is_finite()
        || config.family_alpha <= 0.0
        || config.family_alpha >= 1.0
        || !config.pipeline_start_guard_secs.is_finite()
        || config.pipeline_start_guard_secs < 0.0
        || !config.pipeline_end_guard_secs.is_finite()
        || config.pipeline_end_guard_secs < 0.0
        || config.family_comparisons < input.targets.len().max(1)
    {
        return Err("invalid ASSR analysis configuration".into());
    }
    if !input.sample_rate_hz.is_finite()
        || input.sample_rate_hz <= 160.0
        || input.reference_id.is_empty()
        || input.response_unit.is_empty()
        || !matches!(input.ear, "left" | "right" | "protocol")
        || input.carrier_hz.is_some_and(|v| !v.is_finite() || v <= 0.0)
    {
        return Err("invalid ASSR signal metadata".into());
    }
    if input
        .targets
        .iter()
        .any(|t| !t.frequency_hz.is_finite() || !(0.5..=80.0).contains(&t.frequency_hz))
    {
        return Err("ASSR targets must be finite and within 0.5..80 Hz".into());
    }
    let mut ids = HashSet::new();
    let mut independent_responses = HashSet::new();
    let mut provenance = Vec::new();
    for t in input.trials {
        if t.id.is_empty()
            || !ids.insert(t.id)
            || !t.time_origin_secs.is_finite()
            || t.valid.start > t.valid.end
            || t.valid.end > t.reference.len()
            || t.reference.iter().any(|x| !x.is_finite())
            || t.response
                .is_some_and(|y| y.len() != t.reference.len() || y.iter().any(|v| !v.is_finite()))
        {
            return Err("invalid, unaligned or duplicated ASSR trial".into());
        }
        if let Some(markers) = t.timing_markers {
            let lo = t.time_origin_secs + t.valid.start as f64 / input.sample_rate_hz;
            let hi = t.time_origin_secs + t.valid.end as f64 / input.sample_rate_hz;
            if input.targets.len() != 1
                || t.response.is_none()
                || markers.iter().any(|&(a, b)| {
                    !a.is_finite()
                        || !b.is_finite()
                        || a < lo
                        || b < lo
                        || a >= hi
                        || b >= hi
                        || b < a
                })
                || markers
                    .windows(2)
                    .any(|w| w[1].0 <= w[0].0 || w[1].1 <= w[0].1)
            {
                return Err(
                    "invalid paired timing markers (requires one target and a response)".into(),
                );
            }
        }
        let response_hash = t.response.map(|x| signal_hash(&x[t.valid.clone()]));
        if t.independent
            && response_hash
                .as_ref()
                .is_some_and(|h| !independent_responses.insert(h.clone()))
        {
            return Err("identical response samples cannot be independent trials".into());
        }
        provenance.push(AssrTrialProvenance {
            id: t.id.into(),
            time_origin_secs: t.time_origin_secs,
            valid_start: t.valid.start,
            valid_end: t.valid.end,
            independent: t.independent,
            reference_blake3: signal_hash(&t.reference[t.valid.clone()]),
            response_blake3: response_hash,
            timing_markers: t.timing_markers.unwrap_or(&[]).to_vec(),
        });
    }
    let duration = input
        .trials
        .iter()
        .map(|t| (t.valid.end - t.valid.start) as f64 / input.sample_rate_hz)
        .reduce(f64::min)
        .unwrap_or(0.0);
    let mut rates = Vec::new();
    for &target in input.targets {
        let f = target.frequency_hz;
        let window_samples = ((config.cycles_per_window / f).max(config.minimum_window_secs)
            * input.sample_rate_hz)
            .ceil() as usize;
        let window_secs = window_samples as f64 / input.sample_rate_hz;
        let mut row = empty(target, duration, window_secs);
        if duration < window_secs * config.minimum_windows as f64 {
            rates.push(row);
            continue;
        }
        if input
            .targets
            .iter()
            .filter(|t| (t.frequency_hz - f).abs() < 2.0 / window_secs)
            .count()
            > 1
        {
            row.status = MeasurementStatus::UnresolvedFrequencies;
            rates.push(row);
            continue;
        }
        let mut refs = Vec::new();
        let mut amps = Vec::new();
        let mut powers = Vec::new();
        let mut ref_snr = Vec::new();
        let mut resp_snr = Vec::new();
        let mut phase_windows = Vec::new();
        let mut aligned = Vec::new();
        let mut independent_phases = Vec::new();
        let mut independent_aligned = Vec::new();
        let mut within_trial_plvs = Vec::new();
        for trial in input.trials {
            let x = &trial.reference[trial.valid.clone()];
            let a = coefficient(x, input.sample_rate_hz, f);
            refs.push(a.norm());
            let sx = snr(x, input.sample_rate_hz, f, input.targets);
            if let Some(s) = sx {
                ref_snr.push(s);
            }
            let Some(y) = trial.response.map(|y| &y[trial.valid.clone()]) else {
                continue;
            };
            let b = coefficient(y, input.sample_rate_hz, f);
            amps.push(b.norm());
            powers.push(b.norm_sqr() / 2.0);
            let sy = snr(y, input.sample_rate_hz, f, input.targets);
            if let Some(s) = sy {
                resp_snr.push(s);
            }
            if a.norm_sqr() <= EPS
                || b.norm_sqr() <= EPS
                || sx.is_none_or(|s| s < config.minimum_snr_db)
                || sy.is_none_or(|s| s < config.minimum_snr_db)
            {
                continue;
            }
            let z = b * a.conj() / a.norm();
            aligned.push(z);
            if trial.independent {
                independent_phases.push(z / z.norm());
                independent_aligned.push(z);
            }
            let window_start = phase_windows.len();
            for (xc, yc) in x
                .chunks_exact(window_samples)
                .zip(y.chunks_exact(window_samples))
            {
                let aw = coefficient(xc, input.sample_rate_hz, f);
                let bw = coefficient(yc, input.sample_rate_hz, f);
                if aw.norm_sqr() > EPS && bw.norm_sqr() > EPS {
                    phase_windows.push(bw * aw.conj() / (bw.norm() * aw.norm()));
                }
            }
            let ws = &phase_windows[window_start..];
            if ws.len() >= config.minimum_windows {
                within_trial_plvs.push(
                    (ws.iter().sum::<Complex<f64>>() / ws.len() as f64)
                        .norm()
                        .min(1.0),
                );
            }
        }
        row.analyzed_trials = powers.len();
        row.independent_trials = independent_phases.len();
        row.reference_peak_amplitude = avg(&refs);
        row.response_peak_amplitude = avg(&amps);
        row.total_power = avg(&powers);
        row.reference_snr_db = avg(&ref_snr);
        row.response_snr_db = avg(&resp_snr);
        row.valid_windows = phase_windows.len();
        row.status = if input.trials.iter().all(|t| t.response.is_none()) {
            MeasurementStatus::NoResponse
        } else if row.reference_peak_amplitude.is_none_or(|v| v * v <= EPS) {
            MeasurementStatus::NoReference
        } else if aligned.len() != input.trials.len()
            || phase_windows.len() < config.minimum_windows
        {
            MeasurementStatus::LowSnr
        } else {
            MeasurementStatus::Available
        };
        // Do not select only high-SNR trials and then report a biased ITPC.
        if row.status == MeasurementStatus::Available {
            let z = phase_windows.iter().sum::<Complex<f64>>() / phase_windows.len() as f64;
            row.time_plv = avg(&within_trial_plvs);
            if z.norm() > 1e-12 {
                row.mean_phase_rad = Some(z.arg());
                row.lag_modulo_period_ms =
                    Some((-z.arg() / (2.0 * PI * f)).rem_euclid(1.0 / f) * 1000.0);
            }
            // Cross-trial evoked power is defined only for independent trials.
            if independent_phases.len() >= config.minimum_independent_trials {
                let k = independent_phases.len() as f64;
                let r = (independent_phases.iter().sum::<Complex<f64>>() / k)
                    .norm()
                    .min(1.0);
                row.independent_trial_status = MeasurementStatus::Available;
                row.itpc = Some(r);
                row.ppc = Some((k * r * r - 1.0) / (k - 1.0));
                if k > 2.0 {
                    let sum = independent_phases.iter().sum::<Complex<f64>>();
                    let jack: Vec<f64> = independent_phases
                        .iter()
                        .map(|z| {
                            let rk = ((sum - *z) / (k - 1.0)).norm();
                            ((k - 1.0) * rk * rk - 1.0) / (k - 2.0)
                        })
                        .collect();
                    let m = avg(&jack).unwrap();
                    row.ppc_jackknife_standard_error = Some(
                        ((k - 1.0) / k * jack.iter().map(|x| (x - m).powi(2)).sum::<f64>()).sqrt(),
                    );
                }
                row.evoked_power =
                    Some((independent_aligned.iter().sum::<Complex<f64>>() / k).norm_sqr() / 2.0);
                let p = phase_p(&independent_phases, config);
                row.phase_randomization_p = Some(p);
                row.synchronized_after_family_correction =
                    Some(p <= config.family_alpha / config.family_comparisons as f64);
                if r > 1e-12 {
                    row.trial_lag_circular_sd_ms =
                        Some((-2.0 * r.ln()).max(0.0).sqrt() / (2.0 * PI * f) * 1000.0);
                }
            }
        } else {
            row.independent_trial_status = row.status;
        }
        if row.status == MeasurementStatus::Available {
            let delays: Vec<f64> = input
                .trials
                .iter()
                .flat_map(|t| t.timing_markers.unwrap_or(&[]))
                .map(|&(a, b)| (b - a) * 1000.0)
                .collect();
            if delays.len() >= 2 {
                let m = avg(&delays).unwrap();
                row.absolute_latency_ms = Some(m);
                row.cycle_jitter_ms = Some(
                    (delays.iter().map(|d| (d - m).powi(2)).sum::<f64>()
                        / (delays.len() - 1) as f64)
                        .sqrt(),
                );
                row.latency_status = "measured_from_explicit_paired_event_markers".into();
            }
        }
        rates.push(row);
    }
    Ok(AssrAnalysis {
        config: config.clone(),
        reference_id: input.reference_id.into(),
        ear: input.ear.into(),
        carrier_hz: input.carrier_hz,
        level_profile_id: input.level_profile_id.map(str::to_string),
        sample_rate_hz: input.sample_rate_hz,
        response_source: input.response_source,
        response_unit: input.response_unit.into(),
        trials: provenance,
        rates,
        scope: "monaural_envelopes_only_central_binaural_beats_not_modeled".into(),
        stimulus_status: if input.targets.is_empty() {
            "no_reliable_audio_peak_or_protocol_target"
        } else {
            "targets_supplied"
        }
        .into(),
    })
}

/// A matching protocol identity is supplied by the benchmark, never inferred by
/// silently deleting modulators. Actual level matching is checked separately.
pub fn attach_matched_control(
    target: &mut AssrAnalysis,
    control: &AssrAnalysis,
    pair_id: &str,
    rms_difference_db: f64,
) -> Result<(), String> {
    if pair_id.is_empty()
        || !rms_difference_db.is_finite()
        || rms_difference_db.abs() > 0.1
        || target.sample_rate_hz != control.sample_rate_hz
        || target.config != control.config
        || target.ear != control.ear
        || target.carrier_hz != control.carrier_hz
        || target.level_profile_id != control.level_profile_id
        || target.response_unit != control.response_unit
        || target.response_source != control.response_source
        || target.rates.len() != control.rates.len()
        || target.trials.len() != control.trials.len()
        || target.trials.iter().zip(&control.trials).any(|(a, b)| {
            a.valid_start != b.valid_start
                || a.valid_end != b.valid_end
                || a.time_origin_secs != b.time_origin_secs
        })
        || target
            .rates
            .iter()
            .zip(&control.rates)
            .any(|(a, b)| a.target != b.target || a.duration_secs != b.duration_secs)
    {
        return Err("unmatched ASSR control protocol or level".into());
    }
    for (a, b) in target.rates.iter_mut().zip(&control.rates) {
        a.control_total_power_delta = a.total_power.zip(b.total_power).map(|(x, y)| x - y);
        a.control_status = if a.control_total_power_delta.is_some() {
            format!("matched:{pair_id}:rms_delta_db={rms_difference_db:.9}")
        } else {
            "control_response_unavailable".into()
        };
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    fn tone(f: f64, phase: f64, amp: f64) -> Vec<f64> {
        (0..4000)
            .map(|i| amp * (2.0 * PI * f * i as f64 / 1000.0 + phase).cos())
            .collect()
    }
    fn measure(x: &[f64], y: Option<&[f64]>, frequencies: &[f64]) -> AssrAnalysis {
        let targets: Vec<_> = frequencies
            .iter()
            .map(|&frequency_hz| AssrTarget {
                frequency_hz,
                origin: TargetOrigin::Protocol,
            })
            .collect();
        let trials = [AssrTrial {
            id: "test",
            reference: x,
            response: y,
            valid: 0..x.len(),
            time_origin_secs: 0.0,
            independent: false,
            timing_markers: None,
        }];
        analyze_assr(
            &AssrInput {
                reference_id: "fixture",
                ear: "protocol",
                carrier_hz: Some(1000.0),
                level_profile_id: None,
                sample_rate_hz: 1000.0,
                response_source: ResponseSource::Synthetic,
                response_unit: "fixture",
                targets: &targets,
                trials: &trials,
            },
            &AssrAnalysisConfig {
                family_comparisons: frequencies.len().max(1),
                ..Default::default()
            },
        )
        .unwrap()
    }
    #[test]
    fn known_gain_phase_and_no_fabricated_latency() {
        let x = tone(20.0, 0.7, 1.0);
        let y = tone(20.0, 0.7 - 2.0 * PI * 20.0 * 0.003, 0.7);
        let result = measure(&x, Some(&y), &[20.0]);
        let r = &result.rates[0];
        assert_eq!(r.status, MeasurementStatus::Available);
        assert!((r.response_peak_amplitude.unwrap() - 0.7).abs() < 1e-10);
        assert!((r.total_power.unwrap() - 0.245).abs() < 1e-10);
        assert!((r.lag_modulo_period_ms.unwrap() - 3.0).abs() < 1e-10);
        assert!(r.time_plv.unwrap() > 0.9999);
        assert_eq!(r.itpc, None);
        assert_eq!(r.evoked_power, None);
        assert_eq!(r.absolute_latency_ms, None);
        assert_eq!(r.cycle_jitter_ms, None);
    }
    #[test]
    fn trial_phase_randomization_does_not_change_within_trial_plv_or_power() {
        let x = tone(40.0, 0.0, 1.0);
        let ys: Vec<_> = (0..16)
            .map(|k| tone(40.0, 2.0 * PI * k as f64 / 16.0, 0.7))
            .collect();
        let ids: Vec<_> = (0..16).map(|k| format!("trial{k}")).collect();
        let trials: Vec<_> = ys
            .iter()
            .zip(&ids)
            .map(|(y, id)| AssrTrial {
                id,
                reference: &x,
                response: Some(y),
                valid: 0..x.len(),
                time_origin_secs: 0.0,
                independent: true,
                timing_markers: None,
            })
            .collect();
        let targets = [AssrTarget {
            frequency_hz: 40.0,
            origin: TargetOrigin::Protocol,
        }];
        let result = analyze_assr(
            &AssrInput {
                reference_id: "test",
                ear: "protocol",
                carrier_hz: None,
                level_profile_id: None,
                sample_rate_hz: 1000.0,
                response_source: ResponseSource::Synthetic,
                response_unit: "test",
                targets: &targets,
                trials: &trials,
            },
            &Default::default(),
        )
        .unwrap();
        let r = &result.rates[0];
        assert!(r.time_plv.unwrap() > 0.999);
        assert!(r.itpc.unwrap() < 1e-10);
        assert!(r.ppc.unwrap() < 0.0);
        assert!((r.total_power.unwrap() - 0.245).abs() < 1e-10);
        assert!(r.evoked_power.unwrap() < 1e-20);
        assert_eq!(r.synchronized_after_family_correction, Some(false));
    }
    #[test]
    fn explicit_markers_measure_delay_and_jitter() {
        let x = tone(40.0, 0.0, 1.0);
        let y = tone(40.0, -0.5, 1.0);
        let markers = [(1.0, 1.003), (1.025, 1.030), (1.050, 1.057)];
        let trials = [AssrTrial {
            id: "trial",
            reference: &x,
            response: Some(&y),
            valid: 0..x.len(),
            time_origin_secs: 0.0,
            independent: false,
            timing_markers: Some(&markers),
        }];
        let targets = [AssrTarget {
            frequency_hz: 40.0,
            origin: TargetOrigin::Protocol,
        }];
        let input = AssrInput {
            reference_id: "x",
            ear: "protocol",
            carrier_hz: None,
            level_profile_id: None,
            sample_rate_hz: 1000.0,
            response_source: ResponseSource::Synthetic,
            response_unit: "x",
            targets: &targets,
            trials: &trials,
        };
        let result = analyze_assr(&input, &Default::default()).unwrap();
        assert!((result.rates[0].absolute_latency_ms.unwrap() - 5.0).abs() < 1e-10);
        assert!((result.rates[0].cycle_jitter_ms.unwrap() - 2.0).abs() < 1e-10);
    }
    #[test]
    fn silence_absent_response_short_and_close_rates_have_distinct_statuses() {
        let x = tone(40.0, 0.0, 1.0);
        let zero = vec![0.0; 4000];
        assert_eq!(
            measure(&zero, Some(&x), &[40.0]).rates[0].status,
            MeasurementStatus::NoReference
        );
        let r = measure(&x, Some(&zero), &[40.0]);
        assert_eq!(r.rates[0].status, MeasurementStatus::LowSnr);
        assert_eq!(r.rates[0].time_plv, None);
        assert_eq!(
            measure(&x, None, &[40.0]).rates[0].status,
            MeasurementStatus::NoResponse
        );
        assert_eq!(
            measure(&x[..100], Some(&x[..100]), &[40.0]).rates[0].status,
            MeasurementStatus::TooShort
        );
        assert_eq!(
            measure(&x, Some(&x), &[40.0, 41.0]).rates[0].status,
            MeasurementStatus::UnresolvedFrequencies
        );
    }
    #[test]
    fn two_rates_keep_independent_amplitude_and_phase() {
        let mut x = tone(20.0, 0.0, 1.0);
        let mut y = tone(20.0, -0.2, 0.5);
        for (v, a) in x.iter_mut().zip(tone(40.0, 0.0, 0.5)) {
            *v += a;
        }
        for (v, a) in y.iter_mut().zip(tone(40.0, 0.8, 0.2)) {
            *v += a;
        }
        let r = measure(&x, Some(&y), &[20.0, 40.0]);
        assert_eq!(r.rates.len(), 2);
        assert!((r.rates[0].response_peak_amplitude.unwrap() - 0.5).abs() < 1e-10);
        assert!((r.rates[1].response_peak_amplitude.unwrap() - 0.2).abs() < 1e-10);
        assert!((r.rates[0].mean_phase_rad.unwrap() + 0.2).abs() < 1e-10);
        assert!((r.rates[1].mean_phase_rad.unwrap() - 0.8).abs() < 1e-10);
    }
    #[test]
    fn input_phase_is_measured_not_replaced_with_a_sinusoid() {
        let x: Vec<_> = (0..4000)
            .map(|i| {
                (2.0 * PI * 20.0 * i as f64 / 1000.0 + if i < 2000 { 0.0 } else { PI / 2.0 }).cos()
            })
            .collect();
        let r = measure(&x, Some(&x), &[20.0]);
        assert!(r.rates[0].time_plv.unwrap() > 0.999);
    }
    #[test]
    fn malformed_signals_and_duplicate_independent_trials_are_rejected() {
        let x = tone(40.0, 0.0, 1.0);
        let y = tone(40.0, 0.4, 1.0);
        let targets = [AssrTarget {
            frequency_hz: 40.0,
            origin: TargetOrigin::Protocol,
        }];
        let trials: Vec<_> = ["a", "b"]
            .into_iter()
            .map(|id| AssrTrial {
                id,
                reference: &x,
                response: Some(&y),
                valid: 0..x.len(),
                time_origin_secs: 0.0,
                independent: true,
                timing_markers: None,
            })
            .collect();
        let input = AssrInput {
            reference_id: "x",
            ear: "protocol",
            carrier_hz: None,
            level_profile_id: None,
            sample_rate_hz: 1000.0,
            response_source: ResponseSource::Synthetic,
            response_unit: "x",
            targets: &targets,
            trials: &trials,
        };
        assert!(analyze_assr(&input, &Default::default())
            .unwrap_err()
            .contains("identical response"));
        let trials = [AssrTrial {
            id: "a",
            reference: &x,
            response: Some(&y[..500]),
            valid: 0..x.len(),
            time_origin_secs: 0.0,
            independent: false,
            timing_markers: None,
        }];
        assert!(analyze_assr(
            &AssrInput {
                trials: &trials,
                ..input
            },
            &Default::default()
        )
        .is_err());
    }
    #[test]
    fn matched_control_is_explicit_and_rejects_level_mismatch() {
        let x = tone(40.0, 0.0, 1.0);
        let y = tone(40.0, 0.2, 0.7);
        let zero = vec![0.0; 4000];
        let mut a = measure(&x, Some(&y), &[40.0]);
        let b = measure(&zero, Some(&zero), &[40.0]);
        assert_eq!(a.rates[0].control_total_power_delta, None);
        assert!(attach_matched_control(&mut a, &b, "pair", 1.0).is_err());
        attach_matched_control(&mut a, &b, "pair", 0.0).unwrap();
        assert!((a.rates[0].control_total_power_delta.unwrap() - 0.245).abs() < 1e-10);
    }
    #[test]
    fn valid_range_excludes_transients_without_shifting_relative_phase() {
        let mut x = tone(20.0, 0.4, 1.0);
        let mut y = tone(20.0, 0.1, 0.7);
        x[..1000].fill(1000.0);
        y[3000..].fill(-1000.0);
        let targets = [AssrTarget {
            frequency_hz: 20.0,
            origin: TargetOrigin::Protocol,
        }];
        let trials = [AssrTrial {
            id: "edge",
            reference: &x,
            response: Some(&y),
            valid: 1000..3000,
            time_origin_secs: 2.0,
            independent: false,
            timing_markers: None,
        }];
        let r = analyze_assr(
            &AssrInput {
                reference_id: "x",
                ear: "protocol",
                carrier_hz: None,
                level_profile_id: None,
                sample_rate_hz: 1000.0,
                response_source: ResponseSource::Synthetic,
                response_unit: "x",
                targets: &targets,
                trials: &trials,
            },
            &Default::default(),
        )
        .unwrap();
        assert!((r.rates[0].mean_phase_rad.unwrap() + 0.3).abs() < 1e-10);
        assert_eq!(r.trials[0].time_origin_secs, 2.0);
    }
    #[test]
    fn central_binaural_beats_are_not_created_by_summing_ears() {
        use crate::auditory::{AuditoryDecimationRevision, GammatoneFilterbank};
        use crate::level_calibration::LevelCalibrationProfile;
        let audio = |mixed: bool, f: f64| -> Vec<f32> {
            (0..240_000)
                .map(|i| {
                    let t = i as f64 / 48_000.0;
                    (0.02
                        * ((2.0 * PI * f * t).sin()
                            + if mixed {
                                (2.0 * PI * 540.0 * t).sin()
                            } else {
                                0.0
                            })) as f32
                })
                .collect()
        };
        let capture = |audio: &[f32]| {
            GammatoneFilterbank::new(48_000.0)
                .process_to_calibrated_band_groups_with_channels_revision(
                    audio,
                    &LevelCalibrationProfile::virtual_reference_v1(),
                    true,
                    AuditoryDecimationRevision::LinearPhaseFirV1,
                )
                .unwrap()
        };
        let left = capture(&audio(false, 500.0));
        let right = capture(&audio(false, 540.0));
        let mono = capture(&audio(true, 500.0));
        let channel = left
            .channel_center_frequencies_hz
            .iter()
            .enumerate()
            .min_by(|(_, a), (_, b)| (*a - 520.0).abs().total_cmp(&(*b - 520.0).abs()))
            .unwrap()
            .0;
        for output in [&left, &right] {
            let x = &output.channel_envelopes_decimated[channel][2000..4994];
            let a = measure(x, Some(x), &[40.0]);
            assert_ne!(a.rates[0].status, MeasurementStatus::Available);
        }
        let x = &mono.channel_envelopes_decimated[channel][2000..4994];
        let a = measure(x, Some(x), &[40.0]);
        assert_eq!(a.rates[0].status, MeasurementStatus::Available);
    }
    #[test]
    fn independent_noise_has_no_trustworthy_phase_at_a_protocol_rate() {
        let mut rng = ChaCha12Rng::seed_from_u64(77219);
        let x: Vec<_> = (0..4000).map(|_| rng.gen::<f64>() - 0.5).collect();
        let y: Vec<_> = (0..4000).map(|_| rng.gen::<f64>() - 0.5).collect();
        let a = measure(&x, Some(&y), &[40.0]);
        assert_eq!(a.rates[0].status, MeasurementStatus::LowSnr);
        assert_eq!(a.rates[0].time_plv, None);
    }
}
