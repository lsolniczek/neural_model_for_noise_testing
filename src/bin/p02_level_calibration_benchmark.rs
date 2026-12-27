use neural_preset_optimizer::auditory::{
    AuditoryDecimationRevision, CandidateAuditoryFeatureRevision,
};
use neural_preset_optimizer::brain_type::BrainType;
use neural_preset_optimizer::level_calibration::LevelCalibrationProfile;
use neural_preset_optimizer::model_signature::ModelVersion;
use neural_preset_optimizer::pipeline::{measure_candidate_eeg_scale, SimulationConfig};
use neural_preset_optimizer::preset::Preset;
use neural_preset_optimizer::reproducibility::{SeedPanel, SeedPolicy};
use serde::Serialize;
use std::path::{Path, PathBuf};

const PRESETS: [(&str, &str); 5] = [
    (
        "p06_noise_static",
        "benchmarks/p06/presets/p06_noise_static.json",
    ),
    (
        "p06_noise_random_pulse",
        "benchmarks/p06/presets/p06_noise_random_pulse.json",
    ),
    (
        "p06_noise_random_walk",
        "benchmarks/p06/presets/p06_noise_random_walk.json",
    ),
    (
        "p06_noise_room",
        "benchmarks/p06/presets/p06_noise_room.json",
    ),
    (
        "p06_tone_control",
        "benchmarks/p06/presets/p06_tone_control.json",
    ),
];

#[derive(Serialize)]
struct RawRow {
    preset_id: String,
    brain_profile: String,
    replicate_index: u64,
    p95_abs_eeg: f64,
    max_abs_eeg: f64,
}

#[derive(Serialize)]
struct Summary {
    schema: &'static str,
    duration_secs: f32,
    presets: usize,
    brain_profiles: usize,
    replicates: usize,
    observations: usize,
    median_p95_abs_eeg: f64,
    maximum_abs_eeg: f64,
    initial_gain: f64,
    headroom_gain: f64,
    selected_fhn_eeg_gain_v1: f64,
    selection_rule: &'static str,
    model_signature_schema_version: u32,
    decimation_revision: String,
}

fn write_results(
    output: &Path,
    rows: &[RawRow],
    summary: &Summary,
) -> Result<(), Box<dyn std::error::Error>> {
    std::fs::create_dir_all(output)?;
    let mut csv = String::from("preset_id,brain_profile,replicate_index,p95_abs_eeg,max_abs_eeg\n");
    for row in rows {
        csv.push_str(&format!(
            "{},{},{},{:.17},{:.17}\n",
            row.preset_id, row.brain_profile, row.replicate_index, row.p95_abs_eeg, row.max_abs_eeg
        ));
    }
    std::fs::write(output.join("fhn_gain_raw.csv"), csv)?;
    std::fs::write(
        output.join("fhn_gain_summary.json"),
        serde_json::to_vec_pretty(summary)?,
    )?;
    Ok(())
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let root = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
    let mut output = PathBuf::from("benchmarks/p02/results");
    let mut decimation_revision = AuditoryDecimationRevision::BlockAverageV0;
    let mut args = std::env::args().skip(1);
    while let Some(arg) = args.next() {
        match arg.as_str() {
            "--output-dir" => output = PathBuf::from(args.next().ok_or("missing output path")?),
            "--decimation-revision" => {
                decimation_revision = match args.next().as_deref() {
                    Some("block_average_v0") => AuditoryDecimationRevision::BlockAverageV0,
                    Some("linear_phase_fir_v1") => AuditoryDecimationRevision::LinearPhaseFirV1,
                    value => return Err(format!("unknown decimation revision {value:?}").into()),
                }
            }
            "--help" | "-h" => {
                println!("Usage: p02_level_calibration_benchmark [--decimation-revision REVISION] [--output-dir PATH]");
                return Ok(());
            }
            _ => return Err(format!("unknown argument {arg}").into()),
        }
    }
    let feature_revision = match decimation_revision {
        AuditoryDecimationRevision::BlockAverageV0 => {
            CandidateAuditoryFeatureRevision::StandardizedBandsV0
        }
        AuditoryDecimationRevision::LinearPhaseFirV1 => {
            CandidateAuditoryFeatureRevision::CochlearModulationV1
        }
    };
    let mut rows = Vec::with_capacity(PRESETS.len() * BrainType::all().len() * 8);
    for (preset_id, relative_path) in PRESETS {
        let preset: Preset = serde_json::from_slice(&std::fs::read(root.join(relative_path))?)?;
        for &brain_type in BrainType::all() {
            for replicate_index in 0..8_u64 {
                let config = SimulationConfig {
                    duration_secs: 3.0,
                    brain_type,
                    model_version: ModelVersion::CandidateV2,
                    candidate_dynamics: None, // Frozen pre-P-04 compatibility case.
                    seed_policy: SeedPolicy::domain_separated(
                        42,
                        SeedPanel::Direct,
                        replicate_index,
                    ),
                    level_calibration_profile: Some(LevelCalibrationProfile::virtual_reference_v1()),
                    candidate_auditory_feature_revision: feature_revision,
                    candidate_decimation_revision: decimation_revision,
                    ..SimulationConfig::default()
                };
                let measurement = measure_candidate_eeg_scale(&preset, &config)?;
                rows.push(RawRow {
                    preset_id: preset_id.to_string(),
                    brain_profile: brain_type.to_string(),
                    replicate_index,
                    p95_abs_eeg: measurement.p95_abs_eeg,
                    max_abs_eeg: measurement.max_abs_eeg,
                });
                eprintln!("measured {}/200", rows.len());
            }
        }
    }
    let mut p95: Vec<f64> = rows.iter().map(|row| row.p95_abs_eeg).collect();
    p95.sort_unstable_by(|a, b| a.total_cmp(b));
    let median = (p95[99] + p95[100]) * 0.5;
    let maximum = rows.iter().map(|row| row.max_abs_eeg).fold(0.0, f64::max);
    let initial_gain = 1.0 / median;
    let headroom_gain = 2.5 / maximum;
    let selected = initial_gain.min(headroom_gain);
    let summary = Summary {
        schema: "nmm_p02_fhn_gain_calibration_v1",
        duration_secs: 3.0,
        presets: PRESETS.len(),
        brain_profiles: BrainType::all().len(),
        replicates: 8,
        observations: rows.len(),
        median_p95_abs_eeg: median,
        maximum_abs_eeg: maximum,
        initial_gain,
        headroom_gain,
        selected_fhn_eeg_gain_v1: selected,
        selection_rule: "min(1/median(p95_abs_eeg), 2.5/max_abs_eeg)",
        model_signature_schema_version: match decimation_revision {
            AuditoryDecimationRevision::BlockAverageV0 => 4,
            AuditoryDecimationRevision::LinearPhaseFirV1 => 6,
        },
        decimation_revision: decimation_revision.as_str().to_string(),
    };
    write_results(&root.join(output), &rows, &summary)?;
    println!("{}", serde_json::to_string_pretty(&summary)?);
    Ok(())
}
