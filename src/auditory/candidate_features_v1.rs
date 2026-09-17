//! Score-inert CandidateV2 stimulus features.
//!
//! Modulation is measured on calibrated envelopes in individual cochlear
//! channels. Absolute spectra retain level information; relative spectra
//! divide the AC envelope by its DC value and therefore describe modulation
//! depth. Ears are analysed separately and combined only after power
//! estimation, preventing anti-phase cancellation.

use crate::auditory::thalamic_gate::ArousalSource;
use rustfft::{num_complex::Complex, FftPlanner};
use serde::{Deserialize, Serialize};
use std::cmp::Ordering;
use std::f64::consts::PI;

pub const MODULATION_MIN_HZ: f64 = 0.5;
pub const MODULATION_MAX_HZ: f64 = 80.0;
pub const WELCH_MAX_SEGMENT_SAMPLES: usize = 4096;
pub const WELCH_OVERLAP_NUMERATOR: usize = 1;
pub const WELCH_OVERLAP_DENOMINATOR: usize = 2;
pub const MIN_RELIABLE_CYCLES: f64 = 4.0;
pub const MIN_RELIABLE_PROMINENCE_DB: f64 = 6.0;
pub const MAX_PEAKS: usize = 8;

const EPS: f64 = 1e-18;
const ACTIVE_CHANNEL_RELATIVE_THRESHOLD: f64 = 0.01;
const CARRIER_BOUNDS_HZ: [(f64, f64); 4] = [
    (50.0, 200.0),
    (200.0, 800.0),
    (800.0, 3000.0),
    (3000.0, 8000.0),
];

#[derive(Debug, Clone, Copy, Default, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum CandidateAuditoryFeatureRevision {
    StandardizedBandsV0,
    #[default]
    CochlearModulationV1,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct CochlearChannelInput {
    pub center_frequencies_hz: Vec<f64>,
    pub envelopes: Vec<Vec<f64>>,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct LevelFeatureView {
    pub profile_id: String,
    pub left_model_input_rms: f64,
    pub right_model_input_rms: f64,
    pub left_level_db: Option<f64>,
    pub right_level_db: Option<f64>,
}

#[derive(Debug, Clone, Copy, PartialEq, Serialize, Deserialize)]
pub struct ModulationBandPowersV1 {
    pub slow_0p5_4: f64,
    pub theta_4_8: f64,
    pub alpha_8_13: f64,
    pub beta_13_30: f64,
    pub gamma_30_50: f64,
    pub high_50_80: f64,
}

impl Default for ModulationBandPowersV1 {
    fn default() -> Self {
        Self {
            slow_0p5_4: 0.0,
            theta_4_8: 0.0,
            alpha_8_13: 0.0,
            beta_13_30: 0.0,
            gamma_30_50: 0.0,
            high_50_80: 0.0,
        }
    }
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct ModulationSpectrumPointV1 {
    pub frequency_hz: f64,
    pub absolute_power_density_model_input_sq_per_hz: f64,
    pub relative_power_density_per_hz: f64,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct ModulationSpectrumSummaryV1 {
    pub spectrum: Vec<ModulationSpectrumPointV1>,
    pub absolute_modulation_power_model_input_sq: f64,
    pub relative_modulation_power: f64,
    pub relative_modulation_rms: f64,
    pub relative_band_powers: ModulationBandPowersV1,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct CarrierGroupFeaturesV1 {
    pub min_center_frequency_hz: f64,
    pub max_center_frequency_hz: f64,
    pub active_channel_count: usize,
    pub mean_carrier_frequency_hz: Option<f64>,
    pub modulation: ModulationSpectrumSummaryV1,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct EarCochlearModulationV1 {
    pub channel_count: usize,
    pub active_channel_count: usize,
    pub carrier_groups: Vec<CarrierGroupFeaturesV1>,
    pub modulation: ModulationSpectrumSummaryV1,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum ModulationPeakStatusV1 {
    Reliable,
    TooFewCycles,
    LowProminence,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct ModulationPeakV1 {
    pub frequency_hz: f64,
    pub bandwidth_hz: f64,
    pub prominence_db: f64,
    pub observed_cycles: f64,
    pub relative_peak_power: f64,
    pub cross_channel_phase_consistency: Option<f64>,
    pub status: ModulationPeakStatusV1,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct CandidateLatentStateV1 {
    pub estimated_arousal: f64,
    pub arousal_source: ArousalSource,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct CandidateStimulusFeaturesV1 {
    pub revision: CandidateAuditoryFeatureRevision,
    pub sample_rate_hz: f64,
    pub analysis_duration_secs: f64,
    pub left: EarCochlearModulationV1,
    pub right: EarCochlearModulationV1,
    pub binaural: ModulationSpectrumSummaryV1,
    pub peaks: Vec<ModulationPeakV1>,
    pub primary_reliable_peak_index: Option<usize>,
    pub level: Option<LevelFeatureView>,
    pub latent_state: CandidateLatentStateV1,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum CandidateRhythmRouteV1 {
    SlowDeltaTheta,
    Alpha,
    Beta,
    GammaAssr,
    OutsideCorticalRange,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum CandidateRoutingStatusV1 {
    Routed,
    NoReliablePeak,
    OutsideCorticalRange,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct CandidateRoutePowerV1 {
    pub route: CandidateRhythmRouteV1,
    pub relative_peak_power: f64,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct CandidateModulationRoutingV1 {
    pub status: CandidateRoutingStatusV1,
    pub routes: Vec<CandidateRoutePowerV1>,
    pub dominant_route: Option<CandidateRhythmRouteV1>,
    pub reliable_peak_count: usize,
}

#[derive(Clone)]
struct ChannelSpectrum {
    center_hz: f64,
    relative_signal: Vec<f64>,
    absolute_psd: Vec<f64>,
    relative_psd: Vec<f64>,
}

fn carrier_group(center_hz: f64) -> usize {
    if center_hz < 200.0 {
        0
    } else if center_hz < 800.0 {
        1
    } else if center_hz < 3000.0 {
        2
    } else {
        3
    }
}

fn clean_signal(values: &[f64]) -> Option<Vec<f64>> {
    if values.len() < 8 || values.iter().any(|value| !value.is_finite()) {
        None
    } else {
        Some(values.to_vec())
    }
}

fn welch_psd(signal: &[f64], sample_rate_hz: f64) -> (Vec<f64>, Vec<f64>) {
    if signal.len() < 8 || !sample_rate_hz.is_finite() || sample_rate_hz <= 0.0 {
        return (Vec::new(), Vec::new());
    }
    let segment_len = signal.len().min(WELCH_MAX_SEGMENT_SAMPLES);
    let hop = (segment_len * (WELCH_OVERLAP_DENOMINATOR - WELCH_OVERLAP_NUMERATOR)
        / WELCH_OVERLAP_DENOMINATOR)
        .max(1);
    let mut starts: Vec<usize> = (0..=signal.len() - segment_len).step_by(hop).collect();
    let tail = signal.len() - segment_len;
    if starts.last().copied() != Some(tail) {
        starts.push(tail);
    }

    let window: Vec<f64> = (0..segment_len)
        .map(|i| 0.5 - 0.5 * (2.0 * PI * i as f64 / (segment_len - 1) as f64).cos())
        .collect();
    let window_energy = window.iter().map(|v| v * v).sum::<f64>();
    let mut planner = FftPlanner::<f64>::new();
    let fft = planner.plan_fft_forward(segment_len);
    let bins = segment_len / 2 + 1;
    let mut power = vec![0.0; bins];
    for start in &starts {
        let mut buffer: Vec<Complex<f64>> = signal[*start..*start + segment_len]
            .iter()
            .zip(&window)
            .map(|(x, w)| Complex::new(x * w, 0.0))
            .collect();
        fft.process(&mut buffer);
        for bin in 0..bins {
            let edge = bin == 0 || (segment_len % 2 == 0 && bin == segment_len / 2);
            let sided = if edge { 1.0 } else { 2.0 };
            power[bin] += sided * buffer[bin].norm_sqr() / (sample_rate_hz * window_energy);
        }
    }
    let inv = 1.0 / starts.len() as f64;
    power.iter_mut().for_each(|value| *value *= inv);
    let frequencies = (0..bins)
        .map(|bin| bin as f64 * sample_rate_hz / segment_len as f64)
        .collect();
    (frequencies, power)
}

fn active_channel_spectra(
    input: &CochlearChannelInput,
    sample_rate_hz: f64,
) -> (Vec<f64>, Vec<ChannelSpectrum>) {
    let valid: Vec<(f64, Vec<f64>, f64)> = input
        .center_frequencies_hz
        .iter()
        .copied()
        .zip(input.envelopes.iter())
        .filter_map(|(cf, values)| {
            let signal = clean_signal(values)?;
            let mean = signal.iter().sum::<f64>() / signal.len() as f64;
            (cf.is_finite() && mean.is_finite() && mean > 1e-12).then_some((cf, signal, mean))
        })
        .collect();
    let max_mean = valid
        .iter()
        .map(|(_, _, mean)| *mean)
        .fold(0.0_f64, f64::max);
    let mut frequencies = Vec::new();
    let mut channels = Vec::new();
    for (center_hz, signal, mean) in valid {
        if mean < max_mean * ACTIVE_CHANNEL_RELATIVE_THRESHOLD {
            continue;
        }
        let absolute: Vec<f64> = signal.iter().map(|value| value - mean).collect();
        let relative: Vec<f64> = absolute.iter().map(|value| value / mean).collect();
        let (freqs, absolute_psd) = welch_psd(&absolute, sample_rate_hz);
        let (_, relative_psd) = welch_psd(&relative, sample_rate_hz);
        if frequencies.is_empty() {
            frequencies = freqs;
        }
        if absolute_psd.len() == frequencies.len() && relative_psd.len() == frequencies.len() {
            channels.push(ChannelSpectrum {
                center_hz,
                relative_signal: relative,
                absolute_psd,
                relative_psd,
            });
        }
    }
    (frequencies, channels)
}

fn modulation_band_powers(freqs: &[f64], psd: &[f64]) -> ModulationBandPowersV1 {
    let mut out = ModulationBandPowersV1::default();
    let df = freqs.windows(2).next().map(|v| v[1] - v[0]).unwrap_or(0.0);
    for (&f, &p) in freqs.iter().zip(psd) {
        let power = p.max(0.0) * df;
        if f >= 0.5 - 0.5 * df && f < 4.0 {
            out.slow_0p5_4 += power;
        } else if (4.0..8.0).contains(&f) {
            out.theta_4_8 += power;
        } else if (8.0..13.0).contains(&f) {
            out.alpha_8_13 += power;
        } else if (13.0..30.0).contains(&f) {
            out.beta_13_30 += power;
        } else if (30.0..50.0).contains(&f) {
            out.gamma_30_50 += power;
        } else if (50.0..=80.0).contains(&f) {
            out.high_50_80 += power;
        }
    }
    out
}

fn summary(freqs: &[f64], channels: &[&ChannelSpectrum]) -> ModulationSpectrumSummaryV1 {
    if channels.is_empty() || freqs.is_empty() {
        return ModulationSpectrumSummaryV1 {
            spectrum: Vec::new(),
            absolute_modulation_power_model_input_sq: 0.0,
            relative_modulation_power: 0.0,
            relative_modulation_rms: 0.0,
            relative_band_powers: Default::default(),
        };
    }
    let inv = 1.0 / channels.len() as f64;
    let mut absolute = vec![0.0; freqs.len()];
    let mut relative = vec![0.0; freqs.len()];
    for channel in channels {
        for i in 0..freqs.len() {
            absolute[i] += channel.absolute_psd[i] * inv;
            relative[i] += channel.relative_psd[i] * inv;
        }
    }
    summary_from_psd(freqs, &absolute, &relative)
}

fn summary_from_psd(
    freqs: &[f64],
    absolute: &[f64],
    relative: &[f64],
) -> ModulationSpectrumSummaryV1 {
    let df = freqs.windows(2).next().map(|v| v[1] - v[0]).unwrap_or(0.0);
    let mut absolute_power = 0.0;
    let mut relative_power = 0.0;
    let mut spectrum = Vec::new();
    for i in 0..freqs.len().min(absolute.len()).min(relative.len()) {
        if freqs[i] < MODULATION_MIN_HZ - 0.5 * df || freqs[i] > MODULATION_MAX_HZ {
            continue;
        }
        let a = absolute[i].max(0.0);
        let r = relative[i].max(0.0);
        absolute_power += a * df;
        relative_power += r * df;
        spectrum.push(ModulationSpectrumPointV1 {
            frequency_hz: freqs[i],
            absolute_power_density_model_input_sq_per_hz: a,
            relative_power_density_per_hz: r,
        });
    }
    ModulationSpectrumSummaryV1 {
        spectrum,
        absolute_modulation_power_model_input_sq: absolute_power,
        relative_modulation_power: relative_power,
        relative_modulation_rms: relative_power.sqrt(),
        relative_band_powers: modulation_band_powers(freqs, relative),
    }
}

fn combine_carrier_groups(groups: &[CarrierGroupFeaturesV1]) -> ModulationSpectrumSummaryV1 {
    let active: Vec<_> = groups
        .iter()
        .filter(|group| group.active_channel_count > 0 && !group.modulation.spectrum.is_empty())
        .collect();
    if active.is_empty() {
        return ModulationSpectrumSummaryV1 {
            spectrum: Vec::new(),
            absolute_modulation_power_model_input_sq: 0.0,
            relative_modulation_power: 0.0,
            relative_modulation_rms: 0.0,
            relative_band_powers: Default::default(),
        };
    }
    let len = active
        .iter()
        .map(|group| group.modulation.spectrum.len())
        .min()
        .unwrap_or(0);
    let frequencies: Vec<f64> = active[0].modulation.spectrum[..len]
        .iter()
        .map(|point| point.frequency_hz)
        .collect();
    let mut absolute = vec![0.0; len];
    let mut relative = vec![0.0; len];
    let relative_scale = 1.0 / active.len() as f64;
    for group in active {
        for i in 0..len {
            absolute[i] +=
                group.modulation.spectrum[i].absolute_power_density_model_input_sq_per_hz;
            relative[i] +=
                group.modulation.spectrum[i].relative_power_density_per_hz * relative_scale;
        }
    }
    summary_from_psd(&frequencies, &absolute, &relative)
}

fn ear_features(
    input: &CochlearChannelInput,
    sample_rate_hz: f64,
) -> (EarCochlearModulationV1, Vec<f64>, Vec<ChannelSpectrum>) {
    let (freqs, channels) = active_channel_spectra(input, sample_rate_hz);
    let carrier_groups = CARRIER_BOUNDS_HZ
        .iter()
        .enumerate()
        .map(|(group, bounds)| {
            let refs: Vec<_> = channels
                .iter()
                .filter(|ch| carrier_group(ch.center_hz) == group)
                .collect();
            let mean_cf = (!refs.is_empty())
                .then(|| refs.iter().map(|ch| ch.center_hz).sum::<f64>() / refs.len() as f64);
            CarrierGroupFeaturesV1 {
                min_center_frequency_hz: bounds.0,
                max_center_frequency_hz: bounds.1,
                active_channel_count: refs.len(),
                mean_carrier_frequency_hz: mean_cf,
                modulation: summary(&freqs, &refs),
            }
        })
        .collect::<Vec<_>>();
    let modulation = combine_carrier_groups(&carrier_groups);
    (
        EarCochlearModulationV1 {
            channel_count: input.envelopes.len(),
            active_channel_count: channels.len(),
            carrier_groups,
            modulation,
        },
        freqs,
        channels,
    )
}

fn average_summaries(
    left: &ModulationSpectrumSummaryV1,
    right: &ModulationSpectrumSummaryV1,
) -> ModulationSpectrumSummaryV1 {
    if left.spectrum.is_empty() {
        return right.clone();
    }
    if right.spectrum.is_empty() {
        return left.clone();
    }
    let len = left.spectrum.len().min(right.spectrum.len());
    let freqs: Vec<f64> = left.spectrum[..len]
        .iter()
        .map(|point| point.frequency_hz)
        .collect();
    let absolute: Vec<f64> = (0..len)
        .map(|i| {
            0.5 * (left.spectrum[i].absolute_power_density_model_input_sq_per_hz
                + right.spectrum[i].absolute_power_density_model_input_sq_per_hz)
        })
        .collect();
    let relative: Vec<f64> = (0..len)
        .map(|i| {
            0.5 * (left.spectrum[i].relative_power_density_per_hz
                + right.spectrum[i].relative_power_density_per_hz)
        })
        .collect();
    summary_from_psd(&freqs, &absolute, &relative)
}

fn band_limits(frequency_hz: f64) -> (f64, f64) {
    if frequency_hz < 4.0 {
        (0.5, 4.0)
    } else if frequency_hz < 8.0 {
        (4.0, 8.0)
    } else if frequency_hz < 13.0 {
        (8.0, 13.0)
    } else if frequency_hz < 30.0 {
        (13.0, 30.0)
    } else if frequency_hz < 50.0 {
        (30.0, 50.0)
    } else {
        (50.0, 80.0)
    }
}

fn phase_consistency(
    channels: &[&ChannelSpectrum],
    frequency_hz: f64,
    sample_rate_hz: f64,
) -> Option<f64> {
    let mut phasors = Vec::new();
    for channel in channels {
        let mut z = Complex::new(0.0, 0.0);
        for (i, value) in channel.relative_signal.iter().enumerate() {
            let phase = -2.0 * PI * frequency_hz * i as f64 / sample_rate_hz;
            z += Complex::new(phase.cos(), phase.sin()) * *value;
        }
        if z.norm() > EPS {
            phasors.push(z / z.norm());
        }
    }
    (!phasors.is_empty())
        .then(|| phasors.iter().copied().sum::<Complex<f64>>().norm() / phasors.len() as f64)
}

fn detect_peaks(
    summary: &ModulationSpectrumSummaryV1,
    duration: f64,
    channels: &[&ChannelSpectrum],
    sample_rate_hz: f64,
) -> Vec<ModulationPeakV1> {
    let points = &summary.spectrum;
    if points.len() < 3 {
        return Vec::new();
    }
    let df = points[1].frequency_hz - points[0].frequency_hz;
    let mut candidates = Vec::new();
    for i in 0..points.len() {
        let p = points[i].relative_power_density_per_hz;
        if (i > 0 && p <= points[i - 1].relative_power_density_per_hz)
            || (i + 1 < points.len() && p < points[i + 1].relative_power_density_per_hz)
        {
            continue;
        }
        let (low, high) = band_limits(points[i].frequency_hz);
        let mut background: Vec<f64> = points
            .iter()
            .enumerate()
            .filter(|(j, _)| *j + 1 < i || *j > i + 1)
            .filter(|(_, point)| point.frequency_hz >= low && point.frequency_hz <= high)
            .map(|(_, point)| point.relative_power_density_per_hz)
            .filter(|v| v.is_finite())
            .collect();
        if background.len() < 3 {
            continue;
        }
        background.sort_by(|a, b| a.partial_cmp(b).unwrap_or(Ordering::Equal));
        let median = background[background.len() / 2].max(EPS);
        let prominence_db = 10.0 * (p.max(EPS) / median).log10();
        let cycles = points[i].frequency_hz * duration;
        let status = if cycles < MIN_RELIABLE_CYCLES {
            ModulationPeakStatusV1::TooFewCycles
        } else if prominence_db < MIN_RELIABLE_PROMINENCE_DB {
            ModulationPeakStatusV1::LowProminence
        } else {
            ModulationPeakStatusV1::Reliable
        };
        let half = p * 0.5;
        let mut left = i;
        while left > 0 && points[left - 1].relative_power_density_per_hz >= half {
            left -= 1;
        }
        let mut right = i;
        while right + 1 < points.len() && points[right + 1].relative_power_density_per_hz >= half {
            right += 1;
        }
        candidates.push(ModulationPeakV1 {
            frequency_hz: points[i].frequency_hz,
            bandwidth_hz: ((right - left + 1) as f64 * df).max(df),
            prominence_db,
            observed_cycles: cycles,
            relative_peak_power: p * df,
            cross_channel_phase_consistency: phase_consistency(
                channels,
                points[i].frequency_hz,
                sample_rate_hz,
            ),
            status,
        });
    }
    candidates.sort_by(|a, b| {
        b.relative_peak_power
            .partial_cmp(&a.relative_peak_power)
            .unwrap_or(Ordering::Equal)
            .then_with(|| {
                a.frequency_hz
                    .partial_cmp(&b.frequency_hz)
                    .unwrap_or(Ordering::Equal)
            })
    });
    let min_separation = (2.0 * df).max(0.5);
    let mut selected = Vec::new();
    for peak in candidates {
        if selected.iter().all(|other: &ModulationPeakV1| {
            (other.frequency_hz - peak.frequency_hz).abs() >= min_separation
        }) {
            selected.push(peak);
        }
        if selected.len() == MAX_PEAKS {
            break;
        }
    }
    selected
}

pub fn extract_candidate_stimulus_features_v1(
    left_input: &CochlearChannelInput,
    right_input: &CochlearChannelInput,
    sample_rate_hz: f64,
    level: Option<LevelFeatureView>,
    estimated_arousal: f64,
    arousal_source: ArousalSource,
) -> CandidateStimulusFeaturesV1 {
    let (left, left_freqs, left_channels) = ear_features(left_input, sample_rate_hz);
    let (right, right_freqs, right_channels) = ear_features(right_input, sample_rate_hz);
    let binaural = average_summaries(&left.modulation, &right.modulation);
    let duration = left_input
        .envelopes
        .iter()
        .chain(&right_input.envelopes)
        .map(Vec::len)
        .max()
        .unwrap_or(0) as f64
        / sample_rate_hz.max(EPS);
    let all_channels: Vec<_> = left_channels.iter().chain(right_channels.iter()).collect();
    let mut peaks = detect_peaks(&binaural, duration, &all_channels, sample_rate_hz);
    let primary_reliable_peak_index = peaks
        .iter()
        .enumerate()
        .filter(|(_, peak)| peak.status == ModulationPeakStatusV1::Reliable)
        .max_by(|(_, a), (_, b)| {
            a.relative_peak_power
                .partial_cmp(&b.relative_peak_power)
                .unwrap_or(Ordering::Equal)
                .then_with(|| {
                    b.frequency_hz
                        .partial_cmp(&a.frequency_hz)
                        .unwrap_or(Ordering::Equal)
                })
        })
        .map(|(index, _)| index);
    let _same_frequency_grid = left_freqs.len() == right_freqs.len();
    CandidateStimulusFeaturesV1 {
        revision: CandidateAuditoryFeatureRevision::CochlearModulationV1,
        sample_rate_hz,
        analysis_duration_secs: duration,
        left,
        right,
        binaural,
        peaks: std::mem::take(&mut peaks),
        primary_reliable_peak_index,
        level,
        latent_state: CandidateLatentStateV1 {
            estimated_arousal: estimated_arousal.clamp(0.0, 1.0),
            arousal_source,
        },
    }
}

fn route_for_frequency(frequency_hz: f64) -> CandidateRhythmRouteV1 {
    if frequency_hz < 8.0 {
        CandidateRhythmRouteV1::SlowDeltaTheta
    } else if frequency_hz < 13.0 {
        CandidateRhythmRouteV1::Alpha
    } else if frequency_hz < 30.0 {
        CandidateRhythmRouteV1::Beta
    } else if frequency_hz < 50.0 {
        CandidateRhythmRouteV1::GammaAssr
    } else {
        CandidateRhythmRouteV1::OutsideCorticalRange
    }
}

pub fn route_candidate_modulation_v1(
    features: &CandidateStimulusFeaturesV1,
) -> CandidateModulationRoutingV1 {
    let reliable: Vec<_> = features
        .peaks
        .iter()
        .filter(|peak| peak.status == ModulationPeakStatusV1::Reliable)
        .collect();
    let mut totals = [0.0_f64; 5];
    for peak in &reliable {
        let index = match route_for_frequency(peak.frequency_hz) {
            CandidateRhythmRouteV1::SlowDeltaTheta => 0,
            CandidateRhythmRouteV1::Alpha => 1,
            CandidateRhythmRouteV1::Beta => 2,
            CandidateRhythmRouteV1::GammaAssr => 3,
            CandidateRhythmRouteV1::OutsideCorticalRange => 4,
        };
        totals[index] += peak.relative_peak_power;
    }
    let route_values = [
        CandidateRhythmRouteV1::SlowDeltaTheta,
        CandidateRhythmRouteV1::Alpha,
        CandidateRhythmRouteV1::Beta,
        CandidateRhythmRouteV1::GammaAssr,
        CandidateRhythmRouteV1::OutsideCorticalRange,
    ];
    let routes: Vec<_> = route_values
        .into_iter()
        .zip(totals)
        .filter(|(_, power)| *power > 0.0)
        .map(|(route, relative_peak_power)| CandidateRoutePowerV1 {
            route,
            relative_peak_power,
        })
        .collect();
    let dominant_route = routes
        .iter()
        .max_by(|a, b| {
            a.relative_peak_power
                .partial_cmp(&b.relative_peak_power)
                .unwrap_or(Ordering::Equal)
                .then_with(|| (b.route as u8).cmp(&(a.route as u8)))
        })
        .map(|value| value.route);
    let status = if reliable.is_empty() {
        CandidateRoutingStatusV1::NoReliablePeak
    } else if routes
        .iter()
        .all(|route| route.route == CandidateRhythmRouteV1::OutsideCorticalRange)
    {
        CandidateRoutingStatusV1::OutsideCorticalRange
    } else {
        CandidateRoutingStatusV1::Routed
    };
    CandidateModulationRoutingV1 {
        status,
        routes,
        dominant_route,
        reliable_peak_count: reliable.len(),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::auditory::GammatoneFilterbank;
    use crate::level_calibration::LevelCalibrationProfile;

    fn modulated_input(
        rate: f64,
        depth: f64,
        scale: f64,
        seconds: f64,
        phase: f64,
    ) -> CochlearChannelInput {
        let n = (1000.0 * seconds) as usize;
        let signal: Vec<f64> = (0..n)
            .map(|i| scale * (1.0 + depth * (2.0 * PI * rate * i as f64 / 1000.0 + phase).sin()))
            .collect();
        CochlearChannelInput {
            center_frequencies_hz: vec![250.0, 1000.0],
            envelopes: vec![signal.clone(), signal],
        }
    }

    fn cochlear_input_from_am_carrier(
        carrier_hz: f64,
        rate_hz: f64,
        noise_like: bool,
    ) -> CochlearChannelInput {
        const AUDIO_SR: f64 = 48_000.0;
        const DECIMATION: usize = 48;
        const DURATION_SECS: f64 = 8.0;
        const WARMUP_SECS: usize = 2;
        let n = (AUDIO_SR * DURATION_SECS) as usize;
        let audio: Vec<f32> = (0..n)
            .map(|i| {
                let t = i as f64 / AUDIO_SR;
                let envelope = 1.0 + 0.8 * (2.0 * PI * rate_hz * t).sin();
                let carrier = if noise_like {
                    (-8_i32..=8)
                        .map(|partial| {
                            let frequency = carrier_hz * (1.0 + partial as f64 * 0.0125);
                            let phase = (partial * partial + 17) as f64 * 0.37;
                            (2.0 * PI * frequency * t + phase).sin()
                        })
                        .sum::<f64>()
                        / 17.0_f64.sqrt()
                } else {
                    (2.0 * PI * carrier_hz * t).sin()
                };
                (0.03 * envelope * carrier) as f32
            })
            .collect();
        let mut filterbank = GammatoneFilterbank::new(AUDIO_SR);
        let output = filterbank
            .process_to_calibrated_band_groups_with_channels(
                &audio,
                &LevelCalibrationProfile::virtual_reference_v1(),
                true,
                DECIMATION,
            )
            .unwrap();
        CochlearChannelInput {
            center_frequencies_hz: output.channel_center_frequencies_hz,
            envelopes: output
                .channel_envelopes_decimated
                .into_iter()
                .map(|values| values[WARMUP_SECS * 1000..].to_vec())
                .collect(),
        }
    }

    #[test]
    fn recovers_rate_and_relative_rms() {
        let input = modulated_input(10.0, 0.5, 2.0, 8.0, 0.0);
        let features = extract_candidate_stimulus_features_v1(
            &input,
            &input,
            1000.0,
            None,
            0.5,
            ArousalSource::Fixed,
        );
        let peak = &features.peaks[features.primary_reliable_peak_index.unwrap()];
        assert!((peak.frequency_hz - 10.0).abs() <= 0.25);
        assert!((features.binaural.relative_modulation_rms - 0.5 / 2.0_f64.sqrt()).abs() < 0.02);
    }

    #[test]
    fn gammatone_front_end_recovers_am_tones_and_a_narrowband_carrier() {
        for (carrier_hz, noise_like) in [
            (250.0, false),
            (1000.0, false),
            (4000.0, false),
            (1000.0, true),
        ] {
            let input = cochlear_input_from_am_carrier(carrier_hz, 10.0, noise_like);
            let features = extract_candidate_stimulus_features_v1(
                &input,
                &input,
                1000.0,
                None,
                0.5,
                ArousalSource::Fixed,
            );
            let peak = &features.peaks[features.primary_reliable_peak_index.unwrap_or_else(|| {
                panic!("no reliable peak for carrier {carrier_hz} Hz, noise_like={noise_like}")
            })];
            assert!(
                (peak.frequency_hz - 10.0).abs() <= 0.25,
                "carrier {carrier_hz} Hz, noise_like={noise_like}: {peak:?}"
            );
        }
    }

    #[test]
    fn relative_is_level_invariant_and_absolute_power_is_quadratic() {
        let low = modulated_input(20.0, 0.4, 1.0, 8.0, 0.0);
        let high = modulated_input(20.0, 0.4, 2.0, 8.0, 0.0);
        let a = extract_candidate_stimulus_features_v1(
            &low,
            &low,
            1000.0,
            None,
            0.5,
            ArousalSource::Fixed,
        );
        let b = extract_candidate_stimulus_features_v1(
            &high,
            &high,
            1000.0,
            None,
            0.5,
            ArousalSource::Fixed,
        );
        assert!(
            (a.binaural.relative_modulation_rms - b.binaural.relative_modulation_rms).abs() < 1e-12
        );
        assert!(
            (b.binaural.absolute_modulation_power_model_input_sq
                / a.binaural.absolute_modulation_power_model_input_sq
                - 4.0)
                .abs()
                < 1e-10
        );
    }

    #[test]
    fn anti_phase_ears_do_not_cancel() {
        let left = modulated_input(40.0, 0.8, 1.0, 8.0, 0.0);
        let right = modulated_input(40.0, 0.8, 1.0, 8.0, PI);
        let features = extract_candidate_stimulus_features_v1(
            &left,
            &right,
            1000.0,
            None,
            0.5,
            ArousalSource::Fixed,
        );
        assert!(features.binaural.relative_modulation_rms > 0.5);
        assert!(features.primary_reliable_peak_index.is_some());
    }

    #[test]
    fn four_cycle_reliability_gate_is_enforced() {
        let input = modulated_input(0.5, 0.8, 1.0, 6.0, 0.0);
        let features = extract_candidate_stimulus_features_v1(
            &input,
            &input,
            1000.0,
            None,
            0.5,
            ArousalSource::Fixed,
        );
        assert!(features
            .peaks
            .iter()
            .all(|peak| peak.status != ModulationPeakStatusV1::Reliable));
    }

    #[test]
    fn normalized_welch_obeys_parseval_for_a_sine() {
        let n = 4096;
        let signal: Vec<f64> = (0..n)
            .map(|i| (2.0 * PI * 20.0 * i as f64 / 1000.0).sin())
            .collect();
        let (frequencies, psd) = welch_psd(&signal, 1000.0);
        let df = frequencies[1] - frequencies[0];
        let integrated = psd.iter().sum::<f64>() * df;
        assert!((integrated - 0.5).abs() < 0.01, "{integrated}");
    }

    #[test]
    fn synthetic_rates_cover_boundaries_and_high_band() {
        for rate in [0.5, 1.0, 4.0, 10.0, 20.0, 40.0, 60.0] {
            let input = modulated_input(rate, 0.8, 1.0, 10.0, 0.0);
            let features = extract_candidate_stimulus_features_v1(
                &input,
                &input,
                1000.0,
                None,
                0.5,
                ArousalSource::Fixed,
            );
            let peak = &features.peaks[features
                .primary_reliable_peak_index
                .unwrap_or_else(|| panic!("no reliable peak for {rate} Hz"))];
            assert!((peak.frequency_hz - rate).abs() <= 0.25, "{rate}: {peak:?}");
            if rate == 60.0 {
                let routing = route_candidate_modulation_v1(&features);
                assert_eq!(
                    routing.status,
                    CandidateRoutingStatusV1::OutsideCorticalRange
                );
                assert_eq!(
                    routing.dominant_route,
                    Some(CandidateRhythmRouteV1::OutsideCorticalRange)
                );
            }
        }
    }

    #[test]
    fn multiple_peaks_route_without_forty_hz_bonus() {
        let n = 8000;
        let signal: Vec<f64> = (0..n)
            .map(|i| {
                let t = i as f64 / 1000.0;
                1.0 + 0.6 * (2.0 * PI * 10.0 * t).sin() + 0.4 * (2.0 * PI * 40.0 * t).sin()
            })
            .collect();
        let input = CochlearChannelInput {
            center_frequencies_hz: vec![1000.0],
            envelopes: vec![signal],
        };
        let features = extract_candidate_stimulus_features_v1(
            &input,
            &input,
            1000.0,
            None,
            0.5,
            ArousalSource::Fixed,
        );
        let routing = route_candidate_modulation_v1(&features);
        assert!(routing
            .routes
            .iter()
            .any(|route| route.route == CandidateRhythmRouteV1::Alpha));
        assert!(routing
            .routes
            .iter()
            .any(|route| route.route == CandidateRhythmRouteV1::GammaAssr));
        assert_eq!(routing.dominant_route, Some(CandidateRhythmRouteV1::Alpha));
    }

    #[test]
    fn invalid_and_short_channels_are_ignored_safely() {
        let input = CochlearChannelInput {
            center_frequencies_hz: vec![250.0, 1000.0],
            envelopes: vec![
                vec![1.0; 7],
                vec![1.0, f64::NAN, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0],
            ],
        };
        let features = extract_candidate_stimulus_features_v1(
            &input,
            &input,
            1000.0,
            None,
            0.5,
            ArousalSource::Fixed,
        );
        assert_eq!(features.left.active_channel_count, 0);
        assert!(features.peaks.is_empty());
        assert_eq!(features.binaural.relative_modulation_power, 0.0);
    }
}
