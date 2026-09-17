//! Versioned conversion between digital samples, acoustic pressure and neural drive.
//!
//! A profile is either an explicitly virtual reference used for reproducible
//! research, or a measured output chain.  The two kinds deliberately use
//! different result labels: a virtual profile never claims to estimate a real
//! device SPL.

use rustfft::{num_complex::Complex, FftPlanner};
use serde::{Deserialize, Serialize};
use std::f64::consts::{PI, SQRT_2};
use std::fmt;
use std::path::Path;

pub const LEVEL_CALIBRATION_SCHEMA_VERSION: u32 = 1;
pub const VIRTUAL_REFERENCE_PROFILE_ID: &str = "virtual-reference-v1";
pub const REFERENCE_PRESSURE_PA: f64 = 20.0e-6;
pub const MODEL_REFERENCE_LEVEL_DB_SPL: f64 = 85.0;
pub const CANDIDATE_DRIVE_ABS_LIMIT: f64 = 4.0;
pub const FHN_INPUT_ABS_LIMIT: f64 = 3.0;
/// Frozen in P-02 after measuring the unnormalised candidate JR output.
/// Kept here (rather than derived from each run) so level remains observable.
pub const FHN_EEG_GAIN_V1: f64 = 0.813_717_681_412_061_9;
/// P-15 recalibration for CandidateV2 with `linear_phase_fir_v1` decimation.
pub const FHN_EEG_GAIN_FIR_V1: f64 = 0.813_685_402_000_980_8;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum CalibrationKind {
    VirtualReference,
    MeasuredDevice,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum AcousticReferencePoint {
    VirtualModel,
    EarReferencePoint,
    DrumReferencePoint,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct ReferenceSignal {
    pub frequency_hz: f64,
    pub rms_dbfs: f64,
    pub left_level_db_spl: f64,
    pub right_level_db_spl: f64,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct FrequencyResponsePoint {
    pub frequency_hz: f64,
    /// Acoustic output relative to the reference point for the left channel.
    pub left_offset_db: f64,
    /// Acoustic output relative to the reference point for the right channel.
    pub right_offset_db: f64,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct ValidRange {
    pub min_frequency_hz: f64,
    pub max_frequency_hz: f64,
    pub min_level_db_spl: f64,
    pub max_level_db_spl: f64,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct CalibrationUncertainty {
    pub expanded_uncertainty_db: f64,
    pub coverage_factor: f64,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct MeasurementMetadata {
    pub device_id: String,
    pub output_chain_id: String,
    pub volume_setting: String,
    pub method: String,
    pub equipment: String,
    pub measured_at: String,
    pub uncertainty: CalibrationUncertainty,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct LevelCalibrationProfile {
    pub schema_version: u32,
    pub id: String,
    pub kind: CalibrationKind,
    pub sample_rate_hz: u32,
    pub reference_point: AcousticReferencePoint,
    pub reference_signal: ReferenceSignal,
    pub frequency_response: Vec<FrequencyResponsePoint>,
    pub valid_range: ValidRange,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub measurement: Option<MeasurementMetadata>,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct CalibrationError(String);

impl CalibrationError {
    pub fn new(message: impl Into<String>) -> Self {
        Self(message.into())
    }
}

impl fmt::Display for CalibrationError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(&self.0)
    }
}

impl std::error::Error for CalibrationError {}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum LevelStatus {
    Silence,
    ValidVirtualReference,
    ValidMeasuredDevice,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct StereoLevelValue {
    pub left: f64,
    pub right: f64,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct StereoBandValues {
    pub left: [f64; 4],
    pub right: [f64; 4],
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct LevelDiagnostics {
    pub profile_id: String,
    pub profile_hash: String,
    pub calibration_kind: CalibrationKind,
    pub status: LevelStatus,
    pub digital_rms_dbfs: StereoLevelValue,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub model_reference_level_db_spl_50_8k: Option<StereoLevelValue>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub estimated_device_spl_db_50_8k: Option<StereoLevelValue>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub measurement_uncertainty: Option<CalibrationUncertainty>,
    pub model_input_rms: StereoLevelValue,
    pub model_input_peak: StereoLevelValue,
    pub model_input_band_rms: StereoBandValues,
    pub renderer_clipped_samples: usize,
    pub drive_limit_exceeded: bool,
    pub fhn_limit_exceeded: bool,
}

impl LevelCalibrationProfile {
    pub fn virtual_reference_v1() -> Self {
        Self {
            schema_version: LEVEL_CALIBRATION_SCHEMA_VERSION,
            id: VIRTUAL_REFERENCE_PROFILE_ID.to_string(),
            kind: CalibrationKind::VirtualReference,
            sample_rate_hz: 48_000,
            reference_point: AcousticReferencePoint::VirtualModel,
            reference_signal: ReferenceSignal {
                frequency_hz: 1_000.0,
                rms_dbfs: -20.0,
                left_level_db_spl: 70.0,
                right_level_db_spl: 70.0,
            },
            frequency_response: vec![
                FrequencyResponsePoint {
                    frequency_hz: 50.0,
                    left_offset_db: 0.0,
                    right_offset_db: 0.0,
                },
                FrequencyResponsePoint {
                    frequency_hz: 8_000.0,
                    left_offset_db: 0.0,
                    right_offset_db: 0.0,
                },
            ],
            valid_range: ValidRange {
                min_frequency_hz: 50.0,
                max_frequency_hz: 8_000.0,
                min_level_db_spl: 0.0,
                max_level_db_spl: 90.0,
            },
            measurement: None,
        }
    }

    pub fn load(selector: &str) -> Result<Self, CalibrationError> {
        let profile = if selector == VIRTUAL_REFERENCE_PROFILE_ID
            || selector == "virtual_reference_v1"
        {
            Self::virtual_reference_v1()
        } else {
            let bytes = std::fs::read(Path::new(selector)).map_err(|error| {
                CalibrationError::new(format!("cannot read level profile '{selector}': {error}"))
            })?;
            serde_json::from_slice(&bytes).map_err(|error| {
                CalibrationError::new(format!("invalid level profile JSON '{selector}': {error}"))
            })?
        };
        profile.validate()?;
        Ok(profile)
    }

    pub fn validate(&self) -> Result<(), CalibrationError> {
        if self.schema_version != LEVEL_CALIBRATION_SCHEMA_VERSION {
            return Err(CalibrationError::new(format!(
                "unsupported level profile schema {}; expected {}",
                self.schema_version, LEVEL_CALIBRATION_SCHEMA_VERSION
            )));
        }
        if self.id.trim().is_empty() {
            return Err(CalibrationError::new("level profile id cannot be empty"));
        }
        if self.sample_rate_hz == 0 {
            return Err(CalibrationError::new(
                "level profile sample rate must be positive",
            ));
        }
        let finite = [
            self.reference_signal.frequency_hz,
            self.reference_signal.rms_dbfs,
            self.reference_signal.left_level_db_spl,
            self.reference_signal.right_level_db_spl,
            self.valid_range.min_frequency_hz,
            self.valid_range.max_frequency_hz,
            self.valid_range.min_level_db_spl,
            self.valid_range.max_level_db_spl,
        ];
        if finite.iter().any(|value| !value.is_finite()) {
            return Err(CalibrationError::new(
                "level profile contains a non-finite value",
            ));
        }
        if self.frequency_response.len() < 2 {
            return Err(CalibrationError::new(
                "frequency response requires at least two points",
            ));
        }
        let mut previous = 0.0;
        for point in &self.frequency_response {
            if !point.frequency_hz.is_finite()
                || !point.left_offset_db.is_finite()
                || !point.right_offset_db.is_finite()
                || point.frequency_hz <= previous
            {
                return Err(CalibrationError::new(
                    "frequency response frequencies must be finite and strictly increasing",
                ));
            }
            previous = point.frequency_hz;
        }
        if self.frequency_response[0].frequency_hz > 50.0
            || self.frequency_response.last().unwrap().frequency_hz < 8_000.0
            || self.valid_range.min_frequency_hz > 50.0
            || self.valid_range.max_frequency_hz < 8_000.0
        {
            return Err(CalibrationError::new(
                "level profile must cover the full 50-8000 Hz model range",
            ));
        }
        if self.valid_range.min_level_db_spl >= self.valid_range.max_level_db_spl {
            return Err(CalibrationError::new("invalid SPL validity range"));
        }
        if self.reference_signal.left_level_db_spl < self.valid_range.min_level_db_spl
            || self.reference_signal.left_level_db_spl > self.valid_range.max_level_db_spl
            || self.reference_signal.right_level_db_spl < self.valid_range.min_level_db_spl
            || self.reference_signal.right_level_db_spl > self.valid_range.max_level_db_spl
        {
            return Err(CalibrationError::new(
                "reference SPL is outside the profile validity range",
            ));
        }
        match self.kind {
            CalibrationKind::VirtualReference => {
                if self.reference_point != AcousticReferencePoint::VirtualModel
                    || self.measurement.is_some()
                {
                    return Err(CalibrationError::new(
                        "virtual profile must use virtual_model and cannot contain measurement metadata",
                    ));
                }
            }
            CalibrationKind::MeasuredDevice => {
                if self.reference_point == AcousticReferencePoint::VirtualModel {
                    return Err(CalibrationError::new(
                        "measured profile requires a physical reference point",
                    ));
                }
                let measurement = self.measurement.as_ref().ok_or_else(|| {
                    CalibrationError::new("measured profile requires complete measurement metadata")
                })?;
                if [
                    &measurement.device_id,
                    &measurement.output_chain_id,
                    &measurement.volume_setting,
                    &measurement.method,
                    &measurement.equipment,
                    &measurement.measured_at,
                ]
                .iter()
                .any(|value| value.trim().is_empty())
                    || !measurement.uncertainty.expanded_uncertainty_db.is_finite()
                    || measurement.uncertainty.expanded_uncertainty_db < 0.0
                    || !measurement.uncertainty.coverage_factor.is_finite()
                    || measurement.uncertainty.coverage_factor <= 0.0
                {
                    return Err(CalibrationError::new(
                        "measured profile metadata is incomplete or invalid",
                    ));
                }
            }
        }
        Ok(())
    }

    pub fn hash(&self) -> Result<String, CalibrationError> {
        self.validate()?;
        let canonical = serde_json::to_vec(self).map_err(|error| {
            CalibrationError::new(format!("cannot serialize level profile: {error}"))
        })?;
        Ok(blake3::hash(&canonical).to_hex().to_string())
    }

    pub fn response_offset_db(
        &self,
        frequency_hz: f64,
        left: bool,
    ) -> Result<f64, CalibrationError> {
        if !frequency_hz.is_finite()
            || frequency_hz < self.valid_range.min_frequency_hz
            || frequency_hz > self.valid_range.max_frequency_hz
        {
            return Err(CalibrationError::new(format!(
                "frequency {frequency_hz:.3} Hz is outside the calibrated range"
            )));
        }
        let points = &self.frequency_response;
        for pair in points.windows(2) {
            if frequency_hz >= pair[0].frequency_hz && frequency_hz <= pair[1].frequency_hz {
                let x = frequency_hz.ln();
                let x0 = pair[0].frequency_hz.ln();
                let x1 = pair[1].frequency_hz.ln();
                let t = (x - x0) / (x1 - x0);
                let y0 = if left {
                    pair[0].left_offset_db
                } else {
                    pair[0].right_offset_db
                };
                let y1 = if left {
                    pair[1].left_offset_db
                } else {
                    pair[1].right_offset_db
                };
                return Ok(y0 + t * (y1 - y0));
            }
        }
        Err(CalibrationError::new(
            "frequency response does not cover requested frequency",
        ))
    }

    pub fn pascals_per_full_scale(&self, left: bool) -> f64 {
        let spl = if left {
            self.reference_signal.left_level_db_spl
        } else {
            self.reference_signal.right_level_db_spl
        };
        db_spl_to_rms_pa(spl) / dbfs_to_amplitude(self.reference_signal.rms_dbfs)
    }

    pub fn model_drive_gain(&self, frequency_hz: f64, left: bool) -> Result<f64, CalibrationError> {
        let response = dbfs_to_amplitude(self.response_offset_db(frequency_hz, left)?);
        Ok(self.pascals_per_full_scale(left) * response
            / db_spl_to_peak_pa(MODEL_REFERENCE_LEVEL_DB_SPL))
    }

    pub fn level_from_rms(&self, rms: f64, left: bool) -> Option<f64> {
        if rms <= 0.0 {
            return None;
        }
        let reference = if left {
            self.reference_signal.left_level_db_spl
        } else {
            self.reference_signal.right_level_db_spl
        };
        Some(reference + amplitude_to_dbfs(rms) - self.reference_signal.rms_dbfs)
    }
}

pub fn dbfs_to_amplitude(dbfs: f64) -> f64 {
    10.0_f64.powf(dbfs / 20.0)
}

pub fn amplitude_to_dbfs(amplitude: f64) -> f64 {
    if amplitude > 0.0 {
        20.0 * amplitude.log10()
    } else {
        -300.0
    }
}

pub fn db_spl_to_rms_pa(db_spl: f64) -> f64 {
    REFERENCE_PRESSURE_PA * 10.0_f64.powf(db_spl / 20.0)
}

pub fn db_spl_to_peak_pa(db_spl: f64) -> f64 {
    db_spl_to_rms_pa(db_spl) * SQRT_2
}

pub fn rms_pa_to_db_spl(pa: f64) -> f64 {
    if pa > 0.0 {
        20.0 * (pa / REFERENCE_PRESSURE_PA).log10()
    } else {
        f64::NEG_INFINITY
    }
}

pub fn rms(signal: &[f32]) -> f64 {
    if signal.is_empty() {
        return 0.0;
    }
    (signal
        .iter()
        .map(|&x| f64::from(x) * f64::from(x))
        .sum::<f64>()
        / signal.len() as f64)
        .sqrt()
}

/// Welch estimate of response-corrected RMS in the model's 50–8000 Hz range.
pub fn calibrated_band_rms(
    signal: &[f32],
    sample_rate_hz: u32,
    profile: &LevelCalibrationProfile,
    left: bool,
) -> Result<f64, CalibrationError> {
    if signal.is_empty() {
        return Ok(0.0);
    }
    if sample_rate_hz != profile.sample_rate_hz {
        return Err(CalibrationError::new(format!(
            "audio sample rate {sample_rate_hz} does not match level profile {}",
            profile.sample_rate_hz
        )));
    }
    let fft_len = 8192.min(signal.len().next_power_of_two()).max(2);
    let hop = (fft_len / 2).max(1);
    let starts: Vec<usize> = if signal.len() <= fft_len {
        vec![0]
    } else {
        (0..=signal.len() - fft_len).step_by(hop).collect()
    };
    let mut planner = FftPlanner::<f64>::new();
    let fft = planner.plan_fft_forward(fft_len);
    let window_power: f64 = (0..fft_len)
        .map(|i| {
            let w = 0.5 * (1.0 - (2.0 * PI * i as f64 / (fft_len - 1) as f64).cos());
            w * w
        })
        .sum();
    let mut mean_square = 0.0;
    for start in &starts {
        let mut buffer = vec![Complex::new(0.0, 0.0); fft_len];
        for i in 0..fft_len {
            let sample = signal.get(start + i).copied().unwrap_or(0.0) as f64;
            let window = 0.5 * (1.0 - (2.0 * PI * i as f64 / (fft_len - 1) as f64).cos());
            buffer[i] = Complex::new(sample * window, 0.0);
        }
        fft.process(&mut buffer);
        for (bin, value) in buffer.iter().enumerate().take(fft_len / 2 + 1) {
            let frequency = bin as f64 * sample_rate_hz as f64 / fft_len as f64;
            if !(50.0..=8_000.0).contains(&frequency) {
                continue;
            }
            let one_sided = if bin == 0 || bin == fft_len / 2 {
                1.0
            } else {
                2.0
            };
            let response =
                dbfs_to_amplitude(profile.response_offset_db(frequency.max(50.0), left)?);
            mean_square += one_sided * value.norm_sqr() * response * response
                / (fft_len as f64 * window_power);
        }
    }
    Ok((mean_square / starts.len() as f64).sqrt())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn reference_conversion_and_pressure_round_trip() {
        let profile = LevelCalibrationProfile::virtual_reference_v1();
        assert_eq!(profile.level_from_rms(0.1, true), Some(70.0));
        let pa = db_spl_to_rms_pa(73.25);
        assert!((rms_pa_to_db_spl(pa) - 73.25).abs() < 1e-9);
        assert!((rms_pa_to_db_spl(REFERENCE_PRESSURE_PA)).abs() < 1e-12);
    }

    #[test]
    fn doubling_is_six_db() {
        let profile = LevelCalibrationProfile::virtual_reference_v1();
        let difference =
            profile.level_from_rms(0.2, true).unwrap() - profile.level_from_rms(0.1, true).unwrap();
        assert!((difference - 6.020_599_913).abs() < 1e-9);
    }

    #[test]
    fn profile_hash_and_log_interpolation_are_stable() {
        let mut profile = LevelCalibrationProfile::virtual_reference_v1();
        let first = profile.hash().unwrap();
        profile.frequency_response[1].left_offset_db = 6.0;
        assert_ne!(first, profile.hash().unwrap());
        let geometric_mid = (50.0_f64 * 8_000.0).sqrt();
        assert!((profile.response_offset_db(geometric_mid, true).unwrap() - 3.0).abs() < 1e-12);
    }

    #[test]
    fn channel_asymmetry_changes_only_declared_channel() {
        let mut profile = LevelCalibrationProfile::virtual_reference_v1();
        let base_left = profile.model_drive_gain(1_000.0, true).unwrap();
        let base_right = profile.model_drive_gain(1_000.0, false).unwrap();
        profile.reference_signal.left_level_db_spl += 6.0;
        let changed_left = profile.model_drive_gain(1_000.0, true).unwrap();
        let changed_right = profile.model_drive_gain(1_000.0, false).unwrap();
        assert!((20.0 * (changed_left / base_left).log10() - 6.0).abs() < 1e-12);
        assert_eq!(base_right.to_bits(), changed_right.to_bits());
    }

    #[test]
    fn invalid_or_incomplete_profiles_are_rejected() {
        let mut profile = LevelCalibrationProfile::virtual_reference_v1();
        profile.frequency_response[1].frequency_hz = 40.0;
        assert!(profile.validate().is_err());
        let mut measured = LevelCalibrationProfile::virtual_reference_v1();
        measured.kind = CalibrationKind::MeasuredDevice;
        measured.reference_point = AcousticReferencePoint::EarReferencePoint;
        assert!(measured.validate().is_err());
    }

    #[test]
    fn complete_measured_profile_is_accepted_and_metadata_is_hashed() {
        let mut measured = LevelCalibrationProfile::virtual_reference_v1();
        measured.id = "measured-fixture-v1".to_string();
        measured.kind = CalibrationKind::MeasuredDevice;
        measured.reference_point = AcousticReferencePoint::EarReferencePoint;
        measured.measurement = Some(MeasurementMetadata {
            device_id: "fixture-headphones".to_string(),
            output_chain_id: "fixture-dac".to_string(),
            volume_setting: "42/100".to_string(),
            method: "1 kHz coupler reference plus swept response".to_string(),
            equipment: "fixture artificial ear".to_string(),
            measured_at: "2026-09-17".to_string(),
            uncertainty: CalibrationUncertainty {
                expanded_uncertainty_db: 1.2,
                coverage_factor: 2.0,
            },
        });

        measured.validate().unwrap();
        let first_hash = measured.hash().unwrap();
        measured.measurement.as_mut().unwrap().volume_setting = "43/100".to_string();
        assert_ne!(first_hash, measured.hash().unwrap());
    }

    #[test]
    fn welch_flat_profile_recovers_sine_rms() {
        let profile = LevelCalibrationProfile::virtual_reference_v1();
        let signal: Vec<f32> = (0..48_000)
            .map(|i| (0.2 * (2.0 * PI * 1_000.0 * i as f64 / 48_000.0).sin()) as f32)
            .collect();
        let estimated = calibrated_band_rms(&signal, 48_000, &profile, true).unwrap();
        assert!((estimated - 0.2 / SQRT_2).abs() < 2e-4, "{estimated}");
    }
}
