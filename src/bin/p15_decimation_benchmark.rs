use neural_preset_optimizer::auditory::decimation::{
    linear_phase_fir_decimate, DECIMATION_FACTOR, FIR_ALIGNMENT, FIR_COEFFICIENT_BLAKE3,
    FIR_EDGE_POLICY, FIR_GROUP_DELAY_INPUT_SAMPLES, FIR_GROUP_DELAY_OUTPUT_SAMPLES, FIR_TAP_COUNT,
    INPUT_SAMPLE_RATE_HZ, LINEAR_PHASE_FIR_V1_TAPS, OUTPUT_SAMPLE_RATE_HZ,
};
use neural_preset_optimizer::auditory::{AuditoryDecimationRevision, FirDecimator48};
use neural_preset_optimizer::brain_type::BrainType;
use neural_preset_optimizer::level_calibration::LevelCalibrationProfile;
use neural_preset_optimizer::model_signature::ModelVersion;
use neural_preset_optimizer::pipeline::{evaluate_preset_detailed, SimulationConfig};
use neural_preset_optimizer::preset::Preset;
use neural_preset_optimizer::reproducibility::{SeedPanel, SeedPolicy};
use neural_preset_optimizer::scoring::{Goal, GoalKind};
use serde::{Deserialize, Serialize};
use std::f64::consts::PI;
use std::path::PathBuf;
use std::time::Instant;

#[derive(Deserialize)]
struct Manifest {
    schema: String,
    frozen_before_run: bool,
    model_signature_schema_version: u32,
    decimation_revision: String,
    coefficient_blake3: String,
    input_sample_rate_hz: u32,
    output_sample_rate_hz: u32,
    decimation_factor: usize,
    tap_count: usize,
    group_delay_input_samples: usize,
    group_delay_output_samples: usize,
    alignment: String,
    edge_policy: String,
    dsp_source_revision: String,
    frequency_grid_step_hz: f64,
    runtime_repetitions: usize,
    runtime_duration_secs: f32,
    thresholds: Thresholds,
    result_summary_path: PathBuf,
}

#[derive(Deserialize)]
struct Thresholds {
    passband_ripple_db_max: f64,
    stopband_attenuation_db_min: f64,
    passband_amplitude_error_db_max: f64,
    passband_phase_error_degrees_max: f64,
    time_domain_alias_attenuation_db_min: f64,
    runtime_overhead_fraction_max: f64,
}

#[derive(Serialize)]
struct ToneMeasurement {
    input_frequency_hz: f64,
    output_alias_frequency_hz: f64,
    amplitude_db: f64,
}

#[derive(Serialize)]
struct Summary {
    schema: &'static str,
    coefficient_blake3: &'static str,
    tap_count: usize,
    decimation_factor: usize,
    group_delay_input_samples: usize,
    group_delay_output_samples: usize,
    output_length_contract_passed: bool,
    impulse_alignment_passed: bool,
    dc_gain_error: f64,
    symmetry_max_error: f64,
    measured_passband_ripple_db: f64,
    measured_stopband_attenuation_db: f64,
    passband_amplitude_error_db_max: f64,
    passband_phase_error_degrees_max: f64,
    alias_tones: Vec<ToneMeasurement>,
    time_domain_alias_attenuation_db_min: f64,
    legacy_runtime_seconds_median: f64,
    fir_runtime_seconds_median: f64,
    runtime_overhead_fraction: f64,
    fir_state_bytes_per_channel: usize,
    fir_state_bytes_stereo_32_channels: usize,
    decimated_band_bytes_for_runtime_fixture: usize,
    passed: bool,
}

fn response(frequency_hz: f64) -> f64 {
    let omega = 2.0 * PI * frequency_hz / INPUT_SAMPLE_RATE_HZ as f64;
    let (mut re, mut im) = (0.0, 0.0);
    for (index, &tap) in LINEAR_PHASE_FIR_V1_TAPS.iter().enumerate() {
        re += tap * (omega * index as f64).cos();
        im -= tap * (omega * index as f64).sin();
    }
    re.hypot(im)
}

fn sine(frequency_hz: f64, phase: f64, seconds: usize) -> Vec<f64> {
    (0..INPUT_SAMPLE_RATE_HZ as usize * seconds)
        .map(|index| {
            (2.0 * PI * frequency_hz * index as f64 / INPUT_SAMPLE_RATE_HZ as f64 + phase).sin()
        })
        .collect()
}

fn folded_frequency(frequency_hz: f64) -> f64 {
    let wrapped = frequency_hz.rem_euclid(OUTPUT_SAMPLE_RATE_HZ as f64);
    wrapped.min(OUTPUT_SAMPLE_RATE_HZ as f64 - wrapped)
}

fn phasor(signal: &[f64], frequency_hz: f64, start: usize, end: usize) -> (f64, f64) {
    let mut sine_sum = 0.0;
    let mut cosine_sum = 0.0;
    for (index, &value) in signal.iter().enumerate().take(end).skip(start) {
        let angle = 2.0 * PI * frequency_hz * index as f64 / OUTPUT_SAMPLE_RATE_HZ as f64;
        sine_sum += value * angle.sin();
        cosine_sum += value * angle.cos();
    }
    let scale = 2.0 / (end - start) as f64;
    (sine_sum * scale, cosine_sum * scale)
}

fn wrap_phase(value: f64) -> f64 {
    (value + PI).rem_euclid(2.0 * PI) - PI
}

fn median(values: &mut [f64]) -> f64 {
    values.sort_by(f64::total_cmp);
    values[values.len() / 2]
}

fn benchmark_runtime(repetitions: usize, duration_secs: f32) -> (f64, f64) {
    let preset: Preset =
        serde_json::from_str(include_str!("../../presets/isolation_normal_clean.json")).unwrap();
    let goal = Goal::new(GoalKind::Isolation);
    let base = SimulationConfig {
        duration_secs,
        warmup_discard_secs: 2.0,
        brain_type: BrainType::Normal,
        model_version: ModelVersion::CandidateV2,
        candidate_dynamics: None, // Frozen pre-P-04 compatibility case.
        seed_policy: SeedPolicy::domain_separated(42, SeedPanel::Direct, 0),
        level_calibration_profile: Some(LevelCalibrationProfile::virtual_reference_v1()),
        assr_enabled: false,
        cet_enabled: false,
        thalamic_gate_enabled: false,
        ..SimulationConfig::default()
    };
    for revision in [
        AuditoryDecimationRevision::BlockAverageV0,
        AuditoryDecimationRevision::LinearPhaseFirV1,
    ] {
        let mut config = base.clone();
        config.candidate_decimation_revision = revision;
        std::hint::black_box(evaluate_preset_detailed(&preset, &goal, &config));
    }
    let mut legacy = Vec::with_capacity(repetitions);
    let mut fir = Vec::with_capacity(repetitions);
    for iteration in 0..repetitions {
        let order = if iteration % 2 == 0 {
            [
                AuditoryDecimationRevision::BlockAverageV0,
                AuditoryDecimationRevision::LinearPhaseFirV1,
            ]
        } else {
            [
                AuditoryDecimationRevision::LinearPhaseFirV1,
                AuditoryDecimationRevision::BlockAverageV0,
            ]
        };
        for revision in order {
            let mut config = base.clone();
            config.candidate_decimation_revision = revision;
            let start = Instant::now();
            std::hint::black_box(evaluate_preset_detailed(&preset, &goal, &config));
            let elapsed = start.elapsed().as_secs_f64();
            match revision {
                AuditoryDecimationRevision::BlockAverageV0 => legacy.push(elapsed),
                AuditoryDecimationRevision::LinearPhaseFirV1 => fir.push(elapsed),
            }
        }
    }
    (median(&mut legacy), median(&mut fir))
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let root = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
    let manifest: Manifest =
        serde_json::from_slice(&std::fs::read(root.join("benchmarks/p15/manifest.json"))?)?;
    if manifest.schema != "nmm_p15_decimation_benchmark_manifest_v1"
        || !manifest.frozen_before_run
        || manifest.model_signature_schema_version != 6
        || manifest.decimation_revision != "linear_phase_fir_v1"
        || manifest.coefficient_blake3 != FIR_COEFFICIENT_BLAKE3
        || manifest.input_sample_rate_hz != INPUT_SAMPLE_RATE_HZ
        || manifest.output_sample_rate_hz != OUTPUT_SAMPLE_RATE_HZ
        || manifest.decimation_factor != DECIMATION_FACTOR
        || manifest.tap_count != FIR_TAP_COUNT
        || manifest.group_delay_input_samples != FIR_GROUP_DELAY_INPUT_SAMPLES
        || manifest.group_delay_output_samples != FIR_GROUP_DELAY_OUTPUT_SAMPLES
        || manifest.alignment != FIR_ALIGNMENT
        || manifest.edge_policy != FIR_EDGE_POLICY
        || manifest.dsp_source_revision
            != neural_preset_optimizer::model_signature::DSP_SOURCE_REVISION
        || manifest.frequency_grid_step_hz <= 0.0
        || manifest.runtime_repetitions < 3
    {
        return Err("P-15 benchmark manifest does not match this implementation".into());
    }

    let dc_gain_error = (LINEAR_PHASE_FIR_V1_TAPS.iter().sum::<f64>() - 1.0).abs();
    let symmetry_max_error = (0..FIR_TAP_COUNT)
        .map(|index| {
            (LINEAR_PHASE_FIR_V1_TAPS[index] - LINEAR_PHASE_FIR_V1_TAPS[FIR_TAP_COUNT - 1 - index])
                .abs()
        })
        .fold(0.0_f64, f64::max);
    let mut measured_passband_ripple_db = 0.0_f64;
    let mut worst_stop_magnitude = 0.0_f64;
    let steps = (INPUT_SAMPLE_RATE_HZ as f64 * 0.5 / manifest.frequency_grid_step_hz) as usize;
    for step in 0..=steps {
        let frequency = step as f64 * manifest.frequency_grid_step_hz;
        let magnitude = response(frequency);
        if frequency <= 80.0 {
            measured_passband_ripple_db =
                measured_passband_ripple_db.max((20.0 * magnitude.log10()).abs());
        }
        if frequency >= 500.0 {
            worst_stop_magnitude = worst_stop_magnitude.max(magnitude);
        }
    }
    let measured_stopband_attenuation_db = -20.0 * worst_stop_magnitude.log10();

    let mut passband_amplitude_error_db_max = 0.0_f64;
    let mut passband_phase_error_degrees_max = 0.0_f64;
    for frequency in [0.5, 4.0, 10.0, 40.0, 60.0, 80.0] {
        let phase = 0.37;
        let output = linear_phase_fir_decimate(&sine(frequency, phase, 4));
        let expected = (0..output.len())
            .map(|index| {
                (2.0 * PI * frequency * index as f64 / OUTPUT_SAMPLE_RATE_HZ as f64 + phase).sin()
            })
            .collect::<Vec<_>>();
        let start = 20;
        let end = output.len() - 20;
        let actual_phasor = phasor(&output, frequency, start, end);
        let expected_phasor = phasor(&expected, frequency, start, end);
        let actual_amplitude = actual_phasor.0.hypot(actual_phasor.1);
        let expected_amplitude = expected_phasor.0.hypot(expected_phasor.1);
        passband_amplitude_error_db_max = passband_amplitude_error_db_max
            .max((20.0 * (actual_amplitude / expected_amplitude).log10()).abs());
        let actual_phase = actual_phasor.1.atan2(actual_phasor.0);
        let expected_phase = expected_phasor.1.atan2(expected_phasor.0);
        passband_phase_error_degrees_max = passband_phase_error_degrees_max
            .max(wrap_phase(actual_phase - expected_phase).abs().to_degrees());
    }

    let mut alias_tones = Vec::new();
    for frequency in [920.0, 940.0, 960.0, 990.0, 1_010.0, 1_040.0, 1_080.0] {
        let alias = folded_frequency(frequency);
        let output = linear_phase_fir_decimate(&sine(frequency, 0.37, 4));
        let ph = phasor(&output, alias, 20, output.len() - 20);
        let amplitude = ph.0.hypot(ph.1);
        alias_tones.push(ToneMeasurement {
            input_frequency_hz: frequency,
            output_alias_frequency_hz: alias,
            amplitude_db: 20.0 * amplitude.max(f64::MIN_POSITIVE).log10(),
        });
    }
    let time_domain_alias_attenuation_db_min = alias_tones
        .iter()
        .map(|tone| -tone.amplitude_db)
        .fold(f64::INFINITY, f64::min);

    let arbitrary = vec![0.25; INPUT_SAMPLE_RATE_HZ as usize + 17];
    let output_length_contract_passed =
        linear_phase_fir_decimate(&arbitrary).len() == arbitrary.len() / DECIMATION_FACTOR;
    let mut impulse = vec![0.0; DECIMATION_FACTOR * 40];
    impulse[DECIMATION_FACTOR * 20] = 1.0;
    let impulse_output = linear_phase_fir_decimate(&impulse);
    let peak = impulse_output
        .iter()
        .enumerate()
        .max_by(|a, b| a.1.abs().total_cmp(&b.1.abs()))
        .map(|(index, _)| index);
    let impulse_alignment_passed = peak == Some(20);

    let (legacy_runtime_seconds_median, fir_runtime_seconds_median) =
        benchmark_runtime(manifest.runtime_repetitions, manifest.runtime_duration_secs);
    let runtime_overhead_fraction =
        fir_runtime_seconds_median / legacy_runtime_seconds_median - 1.0;
    let fir_state_bytes_per_channel = std::mem::size_of::<FirDecimator48>();
    let fir_state_bytes_stereo_32_channels = fir_state_bytes_per_channel * 64;
    let decimated_band_bytes_for_runtime_fixture = 2
        * 4
        * (manifest.runtime_duration_secs * OUTPUT_SAMPLE_RATE_HZ as f32) as usize
        * std::mem::size_of::<f64>();
    let passed = output_length_contract_passed
        && impulse_alignment_passed
        && dc_gain_error <= 1e-14
        && symmetry_max_error == 0.0
        && measured_passband_ripple_db <= manifest.thresholds.passband_ripple_db_max
        && measured_stopband_attenuation_db >= manifest.thresholds.stopband_attenuation_db_min
        && passband_amplitude_error_db_max <= manifest.thresholds.passband_amplitude_error_db_max
        && passband_phase_error_degrees_max <= manifest.thresholds.passband_phase_error_degrees_max
        && time_domain_alias_attenuation_db_min
            >= manifest.thresholds.time_domain_alias_attenuation_db_min
        && runtime_overhead_fraction <= manifest.thresholds.runtime_overhead_fraction_max;
    let summary = Summary {
        schema: "nmm_p15_decimation_benchmark_result_v1",
        coefficient_blake3: FIR_COEFFICIENT_BLAKE3,
        tap_count: FIR_TAP_COUNT,
        decimation_factor: DECIMATION_FACTOR,
        group_delay_input_samples: FIR_GROUP_DELAY_INPUT_SAMPLES,
        group_delay_output_samples: FIR_GROUP_DELAY_OUTPUT_SAMPLES,
        output_length_contract_passed,
        impulse_alignment_passed,
        dc_gain_error,
        symmetry_max_error,
        measured_passband_ripple_db,
        measured_stopband_attenuation_db,
        passband_amplitude_error_db_max,
        passband_phase_error_degrees_max,
        alias_tones,
        time_domain_alias_attenuation_db_min,
        legacy_runtime_seconds_median,
        fir_runtime_seconds_median,
        runtime_overhead_fraction,
        fir_state_bytes_per_channel,
        fir_state_bytes_stereo_32_channels,
        decimated_band_bytes_for_runtime_fixture,
        passed,
    };
    let result_path = root.join(&manifest.result_summary_path);
    if let Some(parent) = result_path.parent() {
        std::fs::create_dir_all(parent)?;
    }
    std::fs::write(&result_path, serde_json::to_string_pretty(&summary)? + "\n")?;
    println!("{}", serde_json::to_string_pretty(&summary)?);
    if !passed {
        return Err("P-15 benchmark thresholds failed".into());
    }
    Ok(())
}
