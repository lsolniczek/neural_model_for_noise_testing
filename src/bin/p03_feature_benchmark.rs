use neural_preset_optimizer::auditory::candidate_features_v1::ModulationPeakStatusV1;
use neural_preset_optimizer::auditory::{AuditoryDecimationRevision, CandidateStimulusFeaturesV1};
use neural_preset_optimizer::brain_type::BrainType;
use neural_preset_optimizer::level_calibration::LevelCalibrationProfile;
use neural_preset_optimizer::model_signature::ModelVersion;
use neural_preset_optimizer::pipeline::{
    try_extract_candidate_stimulus_features, SimulationConfig,
};
use neural_preset_optimizer::preset::{ModConfig, Preset};
use neural_preset_optimizer::reproducibility::{SeedPanel, SeedPolicy};
use serde::{Deserialize, Serialize};
use std::path::{Path, PathBuf};

const RUN_SEED: u64 = 42;
const DURATION_SECS: f32 = 10.0;
const WARMUP_SECS: f32 = 2.0;

#[derive(Deserialize)]
struct BenchmarkManifest {
    schema: String,
    frozen_before_run: bool,
    model_version: String,
    model_signature_schema_version: u32,
    feature_revision: String,
    level_profile: String,
    dsp_source_revision: String,
    run_seed: u64,
    panel: String,
    rendered_evaluations: usize,
    duration_secs: f32,
    warmup_discard_secs: f32,
    #[serde(default)]
    decimation_revision: Option<String>,
    #[serde(default)]
    result_summary_path: Option<PathBuf>,
    #[serde(default)]
    raw_results_path: Option<PathBuf>,
    thresholds: AcceptanceThresholds,
}

#[derive(Deserialize)]
struct AcceptanceThresholds {
    detection_rate_min: f64,
    rate_error_p95_hz_max: f64,
    carrier_route_invariance_rate_min: f64,
    depth_spearman_min_each_series: f64,
    relative_rms_level_variation_p95_db_max: f64,
    absolute_power_level_error_p95_db_max: f64,
    unmodulated_false_peak_rate_max: f64,
    cet_assr_invariance_rate_min: f64,
}

#[derive(Serialize)]
struct RawRow {
    case_kind: String,
    series: String,
    color: u8,
    requested_rate_hz: Option<f64>,
    modulation_depth: f64,
    master_gain: f64,
    replicate: u64,
    cet_enabled: bool,
    assr_enabled: bool,
    reliable_peak_count: usize,
    primary_rate_hz: Option<f64>,
    primary_prominence_db: Option<f64>,
    relative_modulation_rms: f64,
    absolute_modulation_power_model_input_sq: f64,
    high_50_80_relative_power: f64,
}

#[derive(Serialize)]
struct BenchmarkSummary {
    schema: &'static str,
    rendered_evaluations: usize,
    active_periodic_cases: usize,
    detection_rate: f64,
    rate_error_p95_hz: f64,
    carrier_route_invariance_rate: f64,
    minimum_depth_spearman: f64,
    relative_rms_level_variation_p95_db: f64,
    absolute_power_level_error_p95_db: f64,
    unmodulated_false_peak_rate: f64,
    cet_assr_invariance_rate: f64,
    passed: bool,
}

fn preset(color: u8, rate_hz: Option<f64>, depth: f64, master_gain: f64) -> Preset {
    let mut preset = Preset::default();
    preset.master_gain = master_gain as f32;
    preset.source_count = 2;
    preset.anchor_volume = 0.0;
    preset.objects[0].active = true;
    preset.objects[0].color = color;
    preset.objects[0].volume = 0.7;
    preset.objects[0].reverb_send = 0.0;
    preset.objects[0].x = 0.0;
    preset.objects[0].y = 0.0;
    preset.objects[0].z = 1.0;
    preset.objects[0].satellite_mod = rate_hz
        .map(|rate| ModConfig {
            kind: 4,
            param_a: rate as f32,
            param_b: depth as f32,
            param_c: 0.0,
        })
        .unwrap_or_default();
    // Modulate both DSP source branches so this benchmark represents a
    // globally amplitude-modulated carrier rather than one partial branch.
    preset.objects[0].bass_mod = preset.objects[0].satellite_mod.clone();
    preset
}

fn config(
    replicate: u64,
    cet_enabled: bool,
    assr_enabled: bool,
    decimation_revision: AuditoryDecimationRevision,
) -> SimulationConfig {
    SimulationConfig {
        duration_secs: DURATION_SECS,
        warmup_discard_secs: WARMUP_SECS,
        brain_type: BrainType::Normal,
        model_version: ModelVersion::CandidateV2,
        candidate_dynamics: None, // Frozen pre-P-04 compatibility case.
        seed_policy: SeedPolicy::domain_separated(RUN_SEED, SeedPanel::Direct, replicate),
        level_calibration_profile: Some(LevelCalibrationProfile::virtual_reference_v1()),
        cet_enabled,
        assr_enabled,
        thalamic_gate_enabled: false,
        physiological_thalamic_gate_enabled: false,
        candidate_decimation_revision: decimation_revision,
        ..SimulationConfig::default()
    }
}

fn metrics(features: &CandidateStimulusFeaturesV1) -> (usize, Option<f64>, Option<f64>) {
    let reliable = features
        .peaks
        .iter()
        .filter(|peak| peak.status == ModulationPeakStatusV1::Reliable)
        .count();
    let primary = features
        .primary_reliable_peak_index
        .and_then(|index| features.peaks.get(index));
    (
        reliable,
        primary.map(|peak| peak.frequency_hz),
        primary.map(|peak| peak.prominence_db),
    )
}

#[allow(clippy::too_many_arguments)]
fn evaluate(
    case_kind: &str,
    series: String,
    color: u8,
    rate: Option<f64>,
    depth: f64,
    gain: f64,
    replicate: u64,
    cet: bool,
    assr: bool,
    decimation_revision: AuditoryDecimationRevision,
) -> Result<(RawRow, CandidateStimulusFeaturesV1), Box<dyn std::error::Error>> {
    let features = try_extract_candidate_stimulus_features(
        &preset(color, rate, depth, gain),
        &config(replicate, cet, assr, decimation_revision),
    )?;
    let (count, primary, prominence) = metrics(&features);
    let row = RawRow {
        case_kind: case_kind.to_string(),
        series,
        color,
        requested_rate_hz: rate,
        modulation_depth: depth,
        master_gain: gain,
        replicate,
        cet_enabled: cet,
        assr_enabled: assr,
        reliable_peak_count: count,
        primary_rate_hz: primary,
        primary_prominence_db: prominence,
        relative_modulation_rms: features.binaural.relative_modulation_rms,
        absolute_modulation_power_model_input_sq: features
            .binaural
            .absolute_modulation_power_model_input_sq,
        high_50_80_relative_power: features.binaural.relative_band_powers.high_50_80,
    };
    Ok((row, features))
}

fn percentile95(mut values: Vec<f64>) -> f64 {
    if values.is_empty() {
        return 0.0;
    }
    values.sort_by(f64::total_cmp);
    values[((values.len() as f64 * 0.95).ceil() as usize)
        .saturating_sub(1)
        .min(values.len() - 1)]
}

fn ranks(values: &[f64]) -> Vec<f64> {
    let mut order: Vec<usize> = (0..values.len()).collect();
    order.sort_by(|&a, &b| values[a].total_cmp(&values[b]));
    let mut ranks = vec![0.0; values.len()];
    for (rank, index) in order.into_iter().enumerate() {
        ranks[index] = rank as f64;
    }
    ranks
}

fn spearman(x: &[f64], y: &[f64]) -> f64 {
    let (rx, ry) = (ranks(x), ranks(y));
    let mx = rx.iter().sum::<f64>() / rx.len() as f64;
    let my = ry.iter().sum::<f64>() / ry.len() as f64;
    let numerator = rx
        .iter()
        .zip(&ry)
        .map(|(a, b)| (a - mx) * (b - my))
        .sum::<f64>();
    let denominator = (rx.iter().map(|a| (a - mx).powi(2)).sum::<f64>()
        * ry.iter().map(|b| (b - my).powi(2)).sum::<f64>())
    .sqrt();
    if denominator > 0.0 {
        numerator / denominator
    } else {
        0.0
    }
}

fn write_results(
    raw_path: &Path,
    summary_path: &Path,
    rows: &[RawRow],
    summary: &BenchmarkSummary,
) -> Result<(), Box<dyn std::error::Error>> {
    if let Some(parent) = raw_path.parent() {
        std::fs::create_dir_all(parent)?;
    }
    if let Some(parent) = summary_path.parent() {
        std::fs::create_dir_all(parent)?;
    }
    let mut csv = String::from("case_kind,series,color,requested_rate_hz,modulation_depth,master_gain,replicate,cet_enabled,assr_enabled,reliable_peak_count,primary_rate_hz,primary_prominence_db,relative_modulation_rms,absolute_modulation_power_model_input_sq,high_50_80_relative_power\n");
    for row in rows {
        csv.push_str(&format!(
            "{},{},{},{},{:.6},{:.6},{},{},{},{},{},{},{:.17},{:.17},{:.17}\n",
            row.case_kind,
            row.series,
            row.color,
            row.requested_rate_hz
                .map(|v| v.to_string())
                .unwrap_or_default(),
            row.modulation_depth,
            row.master_gain,
            row.replicate,
            row.cet_enabled,
            row.assr_enabled,
            row.reliable_peak_count,
            row.primary_rate_hz
                .map(|v| v.to_string())
                .unwrap_or_default(),
            row.primary_prominence_db
                .map(|v| v.to_string())
                .unwrap_or_default(),
            row.relative_modulation_rms,
            row.absolute_modulation_power_model_input_sq,
            row.high_50_80_relative_power
        ));
    }
    std::fs::write(raw_path, csv)?;
    std::fs::write(summary_path, serde_json::to_vec_pretty(summary)?)?;
    Ok(())
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let root = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
    let mut manifest_path = PathBuf::from("benchmarks/p03/manifest.json");
    let mut args = std::env::args().skip(1);
    while let Some(arg) = args.next() {
        match arg.as_str() {
            "--manifest" => {
                manifest_path = PathBuf::from(args.next().ok_or("--manifest requires a path")?);
            }
            "--help" | "-h" => {
                println!("Usage: p03_feature_benchmark [--manifest PATH]");
                return Ok(());
            }
            _ => return Err(format!("unknown argument {arg}").into()),
        }
    }
    let manifest: BenchmarkManifest =
        serde_json::from_slice(&std::fs::read(root.join(&manifest_path))?)?;
    let decimation_revision = match manifest.decimation_revision.as_deref() {
        None | Some("block_average_v0") => AuditoryDecimationRevision::BlockAverageV0,
        Some("linear_phase_fir_v1") => AuditoryDecimationRevision::LinearPhaseFirV1,
        Some(value) => return Err(format!("unknown decimation revision {value}").into()),
    };
    let expected_schema = match decimation_revision {
        AuditoryDecimationRevision::BlockAverageV0 => 5,
        AuditoryDecimationRevision::LinearPhaseFirV1 => 6,
    };
    if !matches!(
        manifest.schema.as_str(),
        "nmm_p03_feature_benchmark_manifest_v1" | "nmm_p03_feature_benchmark_manifest_v2"
    ) || !manifest.frozen_before_run
        || manifest.model_version != "candidate_v2"
        || manifest.model_signature_schema_version != expected_schema
        || manifest.feature_revision != "cochlear_modulation_v1"
        || manifest.level_profile != "virtual-reference-v1"
        || manifest.dsp_source_revision
            != neural_preset_optimizer::model_signature::DSP_SOURCE_REVISION
        || manifest.run_seed != RUN_SEED
        || manifest.panel != "direct"
        || manifest.duration_secs != DURATION_SECS
        || manifest.warmup_discard_secs != WARMUP_SECS
    {
        return Err("P-03 benchmark manifest does not match this implementation".into());
    }
    let mut rows = Vec::with_capacity(manifest.rendered_evaluations);
    let mut active = Vec::new();
    for color in [0, 1, 2] {
        for rate in [1.0, 5.0, 20.0, 40.0] {
            for replicate in 0..4 {
                let (row, _) = evaluate(
                    "rate",
                    format!("color{color}_rate{rate}"),
                    color,
                    Some(rate),
                    1.0,
                    0.7,
                    replicate,
                    false,
                    false,
                    decimation_revision,
                )?;
                active.push((rate, row.primary_rate_hz));
                rows.push(row);
            }
        }
    }
    for depth in [0.0, 0.2, 0.5, 0.9] {
        for rate in [5.0, 20.0] {
            for color in [0, 2] {
                for replicate in 0..4 {
                    let (row, _) = evaluate(
                        "depth",
                        format!("rate{rate}_color{color}_rep{replicate}"),
                        color,
                        Some(rate),
                        depth,
                        0.7,
                        replicate,
                        false,
                        false,
                        decimation_revision,
                    )?;
                    rows.push(row);
                }
            }
        }
    }
    for gain in [0.2, 0.4, 0.8] {
        for rate in [5.0, 20.0] {
            for color in [0, 2] {
                for replicate in 0..4 {
                    let (row, _) = evaluate(
                        "level",
                        format!("rate{rate}_color{color}_rep{replicate}"),
                        color,
                        Some(rate),
                        0.7,
                        gain,
                        replicate,
                        false,
                        false,
                        decimation_revision,
                    )?;
                    rows.push(row);
                }
            }
        }
    }
    for color in [0, 1, 2] {
        for replicate in 0..16 {
            let (row, _) = evaluate(
                "unmodulated",
                format!("color{color}"),
                color,
                None,
                0.0,
                0.7,
                replicate,
                false,
                false,
                decimation_revision,
            )?;
            rows.push(row);
        }
    }
    let mut invariance_pairs = Vec::new();
    for rate in [5.0, 40.0] {
        for replicate in 0..2 {
            let (base_row, base) = evaluate(
                "invariance",
                format!("rate{rate}_rep{replicate}"),
                1,
                Some(rate),
                0.7,
                0.7,
                replicate,
                false,
                false,
                decimation_revision,
            )?;
            let (enabled_row, enabled) = evaluate(
                "invariance",
                format!("rate{rate}_rep{replicate}"),
                1,
                Some(rate),
                0.7,
                0.7,
                replicate,
                true,
                true,
                decimation_revision,
            )?;
            invariance_pairs.push(base == enabled);
            rows.extend([base_row, enabled_row]);
        }
    }
    assert_eq!(rows.len(), manifest.rendered_evaluations);

    let detected = active
        .iter()
        .filter(|(rate, found)| found.is_some_and(|value| (value - rate).abs() <= 0.5))
        .count();
    let detection_rate = detected as f64 / active.len() as f64;
    let rate_error_p95_hz = percentile95(
        active
            .iter()
            .filter_map(|(rate, found)| found.map(|value| (value - rate).abs()))
            .collect(),
    );
    let rate_rows: Vec<_> = rows.iter().filter(|row| row.case_kind == "rate").collect();
    let mut carrier_matches = 0;
    let mut carrier_total = 0;
    for rate in [1.0, 5.0, 20.0, 40.0] {
        for replicate in 0..4 {
            let values: Vec<_> = rate_rows
                .iter()
                .filter(|row| row.requested_rate_hz == Some(rate) && row.replicate == replicate)
                .filter_map(|row| row.primary_rate_hz)
                .collect();
            carrier_total += 1;
            if values.len() == 3 && values.iter().all(|value| (*value - values[0]).abs() <= 0.5) {
                carrier_matches += 1;
            }
        }
    }
    let carrier_route_invariance_rate = carrier_matches as f64 / carrier_total as f64;
    let depth_rows: Vec<_> = rows.iter().filter(|row| row.case_kind == "depth").collect();
    let mut depth_correlations = Vec::new();
    for rate in [5.0, 20.0] {
        for color in [0, 2] {
            for replicate in 0..4 {
                let series: Vec<_> = depth_rows
                    .iter()
                    .filter(|row| {
                        row.requested_rate_hz == Some(rate)
                            && row.color == color
                            && row.replicate == replicate
                    })
                    .collect();
                depth_correlations.push(spearman(
                    &series
                        .iter()
                        .map(|row| row.modulation_depth)
                        .collect::<Vec<_>>(),
                    &series
                        .iter()
                        .map(|row| row.relative_modulation_rms)
                        .collect::<Vec<_>>(),
                ));
            }
        }
    }
    let minimum_depth_spearman = depth_correlations.into_iter().fold(1.0_f64, f64::min);
    let level_rows: Vec<_> = rows.iter().filter(|row| row.case_kind == "level").collect();
    let mut relative_variations = Vec::new();
    let mut absolute_errors = Vec::new();
    for rate in [5.0, 20.0] {
        for color in [0, 2] {
            for replicate in 0..4 {
                let mut series: Vec<_> = level_rows
                    .iter()
                    .filter(|row| {
                        row.requested_rate_hz == Some(rate)
                            && row.color == color
                            && row.replicate == replicate
                    })
                    .collect();
                series.sort_by(|a, b| a.master_gain.total_cmp(&b.master_gain));
                let reference = series[0];
                for row in series.iter().skip(1) {
                    relative_variations.push(
                        (20.0
                            * (row.relative_modulation_rms / reference.relative_modulation_rms)
                                .log10())
                        .abs(),
                    );
                    let expected = (row.master_gain / reference.master_gain).powi(2);
                    absolute_errors.push(
                        (10.0
                            * ((row.absolute_modulation_power_model_input_sq
                                / reference.absolute_modulation_power_model_input_sq)
                                / expected)
                                .log10())
                        .abs(),
                    );
                }
            }
        }
    }
    let unmodulated: Vec<_> = rows
        .iter()
        .filter(|row| row.case_kind == "unmodulated")
        .collect();
    let false_peak_rate = unmodulated
        .iter()
        .filter(|row| row.reliable_peak_count > 0)
        .count() as f64
        / unmodulated.len() as f64;
    let cet_assr_invariance_rate = invariance_pairs.iter().filter(|&&same| same).count() as f64
        / invariance_pairs.len() as f64;
    let relative_rms_level_variation_p95_db = percentile95(relative_variations);
    let absolute_power_level_error_p95_db = percentile95(absolute_errors);
    let summary = BenchmarkSummary {
        schema: "nmm_p03_feature_benchmark_v1",
        rendered_evaluations: rows.len(),
        active_periodic_cases: active.len(),
        detection_rate,
        rate_error_p95_hz,
        carrier_route_invariance_rate,
        minimum_depth_spearman,
        relative_rms_level_variation_p95_db,
        absolute_power_level_error_p95_db,
        unmodulated_false_peak_rate: false_peak_rate,
        cet_assr_invariance_rate,
        passed: detection_rate >= manifest.thresholds.detection_rate_min
            && rate_error_p95_hz <= manifest.thresholds.rate_error_p95_hz_max
            && carrier_route_invariance_rate
                >= manifest.thresholds.carrier_route_invariance_rate_min
            && minimum_depth_spearman >= manifest.thresholds.depth_spearman_min_each_series
            && relative_rms_level_variation_p95_db
                <= manifest.thresholds.relative_rms_level_variation_p95_db_max
            && absolute_power_level_error_p95_db
                <= manifest.thresholds.absolute_power_level_error_p95_db_max
            && false_peak_rate <= manifest.thresholds.unmodulated_false_peak_rate_max
            && cet_assr_invariance_rate >= manifest.thresholds.cet_assr_invariance_rate_min,
    };
    let raw_path = root.join(
        manifest
            .raw_results_path
            .unwrap_or_else(|| PathBuf::from("benchmarks/p03/results/raw.csv")),
    );
    let summary_path = root.join(
        manifest
            .result_summary_path
            .unwrap_or_else(|| PathBuf::from("benchmarks/p03/results/summary.json")),
    );
    write_results(&raw_path, &summary_path, &rows, &summary)?;
    println!("{}", serde_json::to_string_pretty(&summary)?);
    if !summary.passed {
        return Err("P-03 benchmark thresholds failed".into());
    }
    Ok(())
}
