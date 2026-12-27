use crate::model_signature::INPUT_DRIVE_MODEL_SIGNATURE_SCHEMA_VERSION;
use crate::model_signature::DYNAMIC_CANDIDATE_MODEL_SIGNATURE_SCHEMA_VERSION;
use crate::model_signature::ASSR_ANALYSIS_MODEL_SIGNATURE_SCHEMA_VERSION;
use crate::model_signature::{
    ModelSignature, ANTIALIAS_DECIMATION_MODEL_SIGNATURE_SCHEMA_VERSION,
    COCHLEAR_MODULATION_MODEL_SIGNATURE_SCHEMA_VERSION,
};
/// JSON export of optimised presets.
///
/// Outputs a JSON file that maps directly to the NoiseEngine API,
/// making it trivial to load in iOS/WASM apps.
use crate::pipeline::{
    try_evaluate_preset, try_evaluate_preset_detailed, SignatureReplayError, SimulationConfig,
    SimulationResult,
};
use crate::preset::Preset;
use crate::replicated::{evaluate_preset_replicated, ReplicatedEvaluation};
use crate::scoring::{Goal, GoalKind, GoalSemantics};
use chrono::Utc;
use serde::{Deserialize, Serialize};
use std::fmt;
use std::path::Path;

const REPLAY_TOLERANCE: f64 = 1e-12;

fn requires_candidate_feature_payload(schema_version: u32) -> bool {
    matches!(
        schema_version,
        COCHLEAR_MODULATION_MODEL_SIGNATURE_SCHEMA_VERSION
            | ANTIALIAS_DECIMATION_MODEL_SIGNATURE_SCHEMA_VERSION
            | ASSR_ANALYSIS_MODEL_SIGNATURE_SCHEMA_VERSION
            | DYNAMIC_CANDIDATE_MODEL_SIGNATURE_SCHEMA_VERSION | INPUT_DRIVE_MODEL_SIGNATURE_SCHEMA_VERSION
    )
}

#[derive(Debug, Serialize, Deserialize)]
pub struct PresetExport {
    pub meta: ExportMeta,
    pub preset: Preset,
    pub analysis: ExportAnalysis,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub replicated_analysis: Option<ReplicatedEvaluation>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub optimizer_provenance: Option<OptimizerProvenance>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct OptimizerProvenance {
    pub schema: String,
    pub genome_schema: String,
    pub environment_render_revision: String,
    pub seed: u64,
    pub population: usize,
    pub generations: usize,
    pub de_f: f64,
    pub de_cr: f64,
    pub boundary_policy: String,
    pub search_replicates: usize,
    pub finalist_count: usize,
    pub finalist_replicates: usize,
    pub duration_secs: f32,
    pub constrained: bool,
    pub crowding: bool,
    pub stagnation_window: usize,
    pub stagnation_fraction: f64,
    pub frozen_context_hash: String,
    pub generated_trials: usize,
    pub duplicate_trials: usize,
    pub dead_only_trials: usize,
    pub shade_memory: usize,
    pub population_min: usize,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub search_population_had_strict_feasible: Option<bool>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub final_comfort_violation: Option<f64>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub final_strict_feasible: Option<bool>,
}

#[derive(Debug, Serialize, Deserialize)]
pub struct ExportMeta {
    pub goal: String,
    pub goal_semantics: GoalSemantics,
    pub score: f64,
    /// Stage 0 compact serialized config object for exact model provenance.
    pub model_signature: ModelSignature,
    pub generated_at: String,
    pub optimizer_generations: usize,
    pub audio_duration_secs: f32,
}

#[derive(Debug, Serialize, Deserialize)]
pub struct ExportAnalysis {
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub candidate_input_drive: Option<crate::input_drive::InputDriveDiagnostics>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub candidate_dynamic: Option<crate::neural::candidate_dynamics::CandidateDynamicResponse>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub rendered_assr_v1: Option<Vec<crate::auditory::assr_analysis::AssrAnalysis>>,
    pub fhn_firing_rate: f64,
    pub fhn_isi_cv: f64,
    pub dominant_freq_hz: f64,
    pub band_powers: ExportBandPowers,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub level: Option<crate::level_calibration::LevelDiagnostics>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub candidate_stimulus_features_v1: Option<crate::auditory::CandidateStimulusFeaturesV1>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub candidate_modulation_routing_v1: Option<crate::auditory::CandidateModulationRoutingV1>,
}

#[derive(Debug, Serialize, Deserialize)]
pub struct ExportBandPowers {
    pub delta: f64,
    pub theta: f64,
    pub alpha: f64,
    pub beta: f64,
    pub gamma: f64,
}

pub fn export_preset(
    preset: &Preset,
    result: &SimulationResult,
    goal: GoalKind,
    generations: usize,
    duration_secs: f32,
    output_path: &Path,
) -> std::io::Result<()> {
    let candidate_v1 = result
        .scientific_diagnostics
        .as_ref()
        .and_then(|diagnostics| diagnostics.candidate_stimulus_features_v1.clone());
    let routing_v1 = result
        .scientific_diagnostics
        .as_ref()
        .and_then(|diagnostics| diagnostics.candidate_modulation_routing_v1.clone());
    if requires_candidate_feature_payload(result.model_signature.schema_version)
        && (candidate_v1.is_none() || routing_v1.is_none())
    {
        return Err(std::io::Error::new(
            std::io::ErrorKind::InvalidInput,
            "candidate cochlear export requires a detailed evaluation with P-03 features",
        ));
    }
    let rendered_assr_v1 = result.scientific_diagnostics.as_ref()
        .and_then(|d| d.rendered_assr_v1.clone());
    if result.model_signature.assr_analysis.is_some() && rendered_assr_v1.is_none() {
        return Err(std::io::Error::new(
            std::io::ErrorKind::InvalidInput,
            "schema 7 requires detailed P-05A diagnostics",
        ));
    }
    let candidate_dynamic = result.scientific_diagnostics.as_ref().and_then(|d| d.candidate_dynamic.clone());
    if result.model_signature.candidate_dynamics.is_some() && candidate_dynamic.is_none() {
        return Err(std::io::Error::new(std::io::ErrorKind::InvalidInput, "schemas 8 and 9 require detailed dynamic response"));
    }
    let candidate_input_drive = result.scientific_diagnostics.as_ref().and_then(|d| d.candidate_input_drive.clone());
    if result.model_signature.schema_version == INPUT_DRIVE_MODEL_SIGNATURE_SCHEMA_VERSION {
        SimulationConfig::try_from(&result.model_signature).map_err(std::io::Error::other)?;
        if candidate_input_drive.is_none() {
            return Err(std::io::Error::new(std::io::ErrorKind::InvalidInput, "schema 9 requires input drive diagnostics"));
        }
    }
    let export = PresetExport {
        meta: ExportMeta {
            goal: goal.to_string(),
            goal_semantics: goal.semantics(),
            score: result.score,
            model_signature: result.model_signature.clone(),
            generated_at: Utc::now().to_rfc3339(),
            optimizer_generations: generations,
            audio_duration_secs: duration_secs,
        },
        preset: preset.clone(),
        analysis: ExportAnalysis {
            candidate_input_drive,
            candidate_dynamic,
            rendered_assr_v1,
            fhn_firing_rate: result.fhn_firing_rate,
            fhn_isi_cv: if result.fhn_isi_cv.is_nan() {
                -1.0
            } else {
                result.fhn_isi_cv
            },
            dominant_freq_hz: result.dominant_freq,
            band_powers: ExportBandPowers {
                delta: result.delta_power,
                theta: result.theta_power,
                alpha: result.alpha_power,
                beta: result.beta_power,
                gamma: result.gamma_power,
            },
            level: result.level_diagnostics.clone(),
            candidate_stimulus_features_v1: candidate_v1,
            candidate_modulation_routing_v1: routing_v1,
        },
        replicated_analysis: None,
        optimizer_provenance: None,
    };

    let json = serde_json::to_string_pretty(&export)?;
    std::fs::write(output_path, json)?;
    Ok(())
}

pub fn attach_optimizer_provenance(
    output_path: &Path,
    provenance: &OptimizerProvenance,
) -> std::io::Result<()> {
    let json = std::fs::read_to_string(output_path)?;
    let mut export: PresetExport = serde_json::from_str(&json)
        .map_err(|error| std::io::Error::new(std::io::ErrorKind::InvalidData, error))?;
    export.optimizer_provenance = Some(provenance.clone());
    std::fs::write(
        output_path,
        serde_json::to_string_pretty(&export)
            .map_err(|error| std::io::Error::new(std::io::ErrorKind::InvalidData, error))?,
    )
}

pub fn attach_replicated_analysis(
    output_path: &Path,
    replicated: &ReplicatedEvaluation,
) -> std::io::Result<()> {
    let bytes = std::fs::read(output_path)?;
    let mut export: PresetExport = serde_json::from_slice(&bytes).map_err(std::io::Error::other)?;
    export.replicated_analysis = Some(replicated.clone());
    let json = serde_json::to_string_pretty(&export).map_err(std::io::Error::other)?;
    std::fs::write(output_path, json)
}

#[derive(Debug, Clone, PartialEq)]
pub struct ReplayReport {
    pub goal: GoalKind,
    pub score: f64,
    pub checked_numeric_fields: usize,
}

#[derive(Debug)]
pub enum ReplayExportError {
    Input(String),
    UnsupportedSignature(SignatureReplayError),
    NumericalMismatch(Vec<String>),
}

impl ReplayExportError {
    pub fn exit_code(&self) -> i32 {
        match self {
            Self::Input(_) => 1,
            Self::UnsupportedSignature(_) | Self::NumericalMismatch(_) => 2,
        }
    }
}

impl fmt::Display for ReplayExportError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Input(message) => f.write_str(message),
            Self::UnsupportedSignature(error) => write!(f, "unsupported signature: {error}"),
            Self::NumericalMismatch(differences) => {
                writeln!(f, "replay differs from the exported result:")?;
                for difference in differences {
                    writeln!(f, "  - {difference}")?;
                }
                Ok(())
            }
        }
    }
}

impl std::error::Error for ReplayExportError {}

fn compare_replay_field(differences: &mut Vec<String>, field: &str, expected: f64, actual: f64) {
    if !expected.is_finite() || !actual.is_finite() || (expected - actual).abs() > REPLAY_TOLERANCE
    {
        differences.push(format!(
            "{field}: expected {expected:.15}, got {actual:.15}"
        ));
    }
}

fn compare_optional_replay_field(
    differences: &mut Vec<String>,
    field: &str,
    expected: Option<f64>,
    actual: Option<f64>,
) {
    match (expected, actual) {
        (Some(expected), Some(actual)) => {
            compare_replay_field(differences, field, expected, actual)
        }
        (None, None) => {}
        _ => differences.push(format!("{field}: optional value presence differs")),
    }
}

fn compare_level_diagnostics(
    differences: &mut Vec<String>,
    expected: Option<&crate::level_calibration::LevelDiagnostics>,
    actual: Option<&crate::level_calibration::LevelDiagnostics>,
) {
    let (Some(expected), Some(actual)) = (expected, actual) else {
        if expected.is_some() != actual.is_some() {
            differences.push("analysis.level: optional value presence differs".to_string());
        }
        return;
    };
    if expected.profile_id != actual.profile_id
        || expected.profile_hash != actual.profile_hash
        || expected.calibration_kind != actual.calibration_kind
        || expected.status != actual.status
        || expected.measurement_uncertainty != actual.measurement_uncertainty
        || expected.renderer_clipped_samples != actual.renderer_clipped_samples
        || expected.drive_limit_exceeded != actual.drive_limit_exceeded
        || expected.fhn_limit_exceeded != actual.fhn_limit_exceeded
    {
        differences.push("analysis.level: identity, status, or limiter fields differ".to_string());
    }
    fn stereo(
        differences: &mut Vec<String>,
        field: &str,
        expected: &crate::level_calibration::StereoLevelValue,
        actual: &crate::level_calibration::StereoLevelValue,
    ) {
        compare_replay_field(
            differences,
            &format!("{field}.left"),
            expected.left,
            actual.left,
        );
        compare_replay_field(
            differences,
            &format!("{field}.right"),
            expected.right,
            actual.right,
        );
    }
    stereo(
        differences,
        "analysis.level.digital_rms_dbfs",
        &expected.digital_rms_dbfs,
        &actual.digital_rms_dbfs,
    );
    match (
        &expected.model_reference_level_db_spl_50_8k,
        &actual.model_reference_level_db_spl_50_8k,
    ) {
        (Some(a), Some(b)) => stereo(
            differences,
            "analysis.level.model_reference_level_db_spl_50_8k",
            a,
            b,
        ),
        (None, None) => {}
        _ => differences
            .push("analysis.level.model_reference_level_db_spl_50_8k presence differs".to_string()),
    }
    match (
        &expected.estimated_device_spl_db_50_8k,
        &actual.estimated_device_spl_db_50_8k,
    ) {
        (Some(a), Some(b)) => stereo(
            differences,
            "analysis.level.estimated_device_spl_db_50_8k",
            a,
            b,
        ),
        (None, None) => {}
        _ => differences
            .push("analysis.level.estimated_device_spl_db_50_8k presence differs".to_string()),
    }
    stereo(
        differences,
        "analysis.level.model_input_rms",
        &expected.model_input_rms,
        &actual.model_input_rms,
    );
    stereo(
        differences,
        "analysis.level.model_input_peak",
        &expected.model_input_peak,
        &actual.model_input_peak,
    );
    for band in 0..4 {
        compare_replay_field(
            differences,
            &format!("analysis.level.model_input_band_rms.left[{band}]"),
            expected.model_input_band_rms.left[band],
            actual.model_input_band_rms.left[band],
        );
        compare_replay_field(
            differences,
            &format!("analysis.level.model_input_band_rms.right[{band}]"),
            expected.model_input_band_rms.right[band],
            actual.model_input_band_rms.right[band],
        );
    }
}

fn compare_summary(
    differences: &mut Vec<String>,
    field: &str,
    expected: &crate::replicated::ScalarSummary,
    actual: &crate::replicated::ScalarSummary,
) {
    if expected.n != actual.n {
        differences.push(format!(
            "{field}.n: expected {}, got {}",
            expected.n, actual.n
        ));
    }
    compare_replay_field(
        differences,
        &format!("{field}.mean"),
        expected.mean,
        actual.mean,
    );
    compare_optional_replay_field(
        differences,
        &format!("{field}.sample_std"),
        expected.sample_std,
        actual.sample_std,
    );
    compare_optional_replay_field(
        differences,
        &format!("{field}.standard_error"),
        expected.standard_error,
        actual.standard_error,
    );
    match (
        expected.confidence_interval_95.as_ref(),
        actual.confidence_interval_95.as_ref(),
    ) {
        (Some(expected), Some(actual)) => {
            compare_replay_field(
                differences,
                &format!("{field}.confidence_interval_95.lower"),
                expected.lower,
                actual.lower,
            );
            compare_replay_field(
                differences,
                &format!("{field}.confidence_interval_95.upper"),
                expected.upper,
                actual.upper,
            );
        }
        (None, None) => {}
        _ => differences.push(format!(
            "{field}.confidence_interval_95: optional value presence differs"
        )),
    }
    compare_replay_field(
        differences,
        &format!("{field}.min"),
        expected.min,
        actual.min,
    );
    compare_replay_field(
        differences,
        &format!("{field}.max"),
        expected.max,
        actual.max,
    );
}

fn compare_serialized_diagnostic<T: Serialize>(
    differences: &mut Vec<String>,
    field: &str,
    expected: Option<&T>,
    actual: Option<&T>,
) {
    let (Some(expected), Some(actual)) = (expected, actual) else {
        if expected.is_some() != actual.is_some() {
            differences.push(format!("{field}: optional value presence differs"));
        }
        return;
    };
    let expected = serde_json::to_value(expected).expect("serializable diagnostic");
    let actual = serde_json::to_value(actual).expect("serializable diagnostic");
    compare_json_value(differences, field, &expected, &actual);
}

fn serialized_numeric_count<T: Serialize>(value: Option<&T>) -> usize {
    fn count(value: &serde_json::Value) -> usize {
        match value {
            serde_json::Value::Number(_) => 1,
            serde_json::Value::Array(values) => values.iter().map(count).sum(),
            serde_json::Value::Object(values) => values.values().map(count).sum(),
            _ => 0,
        }
    }
    value
        .and_then(|value| serde_json::to_value(value).ok())
        .as_ref()
        .map(count)
        .unwrap_or(0)
}

fn compare_json_value(
    differences: &mut Vec<String>,
    path: &str,
    expected: &serde_json::Value,
    actual: &serde_json::Value,
) {
    match (expected, actual) {
        (serde_json::Value::Number(a), serde_json::Value::Number(b)) => {
            if let (Some(a), Some(b)) = (a.as_f64(), b.as_f64()) {
                compare_replay_field(differences, path, a, b);
            } else if a != b {
                differences.push(format!("{path}: expected {a}, got {b}"));
            }
        }
        (serde_json::Value::Array(a), serde_json::Value::Array(b)) => {
            if a.len() != b.len() {
                differences.push(format!(
                    "{path}: expected {} entries, got {}",
                    a.len(),
                    b.len()
                ));
                return;
            }
            for (index, (a, b)) in a.iter().zip(b).enumerate() {
                compare_json_value(differences, &format!("{path}[{index}]"), a, b);
            }
        }
        (serde_json::Value::Object(a), serde_json::Value::Object(b)) => {
            if a.len() != b.len() || a.keys().any(|key| !b.contains_key(key)) {
                differences.push(format!("{path}: object fields differ"));
                return;
            }
            for (key, a) in a {
                compare_json_value(differences, &format!("{path}.{key}"), a, &b[key]);
            }
        }
        _ if expected == actual => {}
        _ => differences.push(format!("{path}: expected {expected}, got {actual}")),
    }
}

/// Re-evaluate an exported preset with the exact configuration recorded in its
/// model signature and compare every exported numerical result.
pub fn replay_export(path: &Path) -> Result<ReplayReport, ReplayExportError> {
    let bytes = std::fs::read(path).map_err(|error| {
        ReplayExportError::Input(format!("cannot read '{}': {error}", path.display()))
    })?;
    let export: PresetExport = serde_json::from_slice(&bytes).map_err(|error| {
        ReplayExportError::Input(format!("invalid export JSON '{}': {error}", path.display()))
    })?;
    let goal_kind = GoalKind::from_str(&export.meta.goal).ok_or_else(|| {
        ReplayExportError::Input(format!("unknown goal '{}' in export", export.meta.goal))
    })?;
    if export.meta.goal_semantics.goal != goal_kind {
        return Err(ReplayExportError::Input(format!(
            "goal '{}' disagrees with goal_semantics '{}'; export is inconsistent",
            export.meta.goal, export.meta.goal_semantics.goal
        )));
    }

    let config = SimulationConfig::try_from(&export.meta.model_signature)
        .map_err(ReplayExportError::UnsupportedSignature)?;
    let goal = Goal::new(goal_kind);
    let result = if requires_candidate_feature_payload(export.meta.model_signature.schema_version) {
        try_evaluate_preset_detailed(&export.preset, &goal, &config)
            .map_err(|error| ReplayExportError::Input(error.to_string()))?
            .summary
    } else {
        try_evaluate_preset(&export.preset, &goal, &config)
            .map_err(|error| ReplayExportError::Input(error.to_string()))?
    };
    let replay_isi_cv = if result.fhn_isi_cv.is_nan() {
        -1.0
    } else {
        result.fhn_isi_cv
    };

    let mut differences = Vec::new();
    compare_replay_field(
        &mut differences,
        "meta.audio_duration_secs",
        f64::from(export.meta.audio_duration_secs),
        f64::from(config.duration_secs),
    );
    compare_replay_field(
        &mut differences,
        "meta.score",
        export.meta.score,
        result.score,
    );
    compare_replay_field(
        &mut differences,
        "analysis.fhn_firing_rate",
        export.analysis.fhn_firing_rate,
        result.fhn_firing_rate,
    );
    compare_replay_field(
        &mut differences,
        "analysis.fhn_isi_cv",
        export.analysis.fhn_isi_cv,
        replay_isi_cv,
    );
    compare_replay_field(
        &mut differences,
        "analysis.dominant_freq_hz",
        export.analysis.dominant_freq_hz,
        result.dominant_freq,
    );
    compare_replay_field(
        &mut differences,
        "analysis.band_powers.delta",
        export.analysis.band_powers.delta,
        result.delta_power,
    );
    compare_replay_field(
        &mut differences,
        "analysis.band_powers.theta",
        export.analysis.band_powers.theta,
        result.theta_power,
    );
    compare_replay_field(
        &mut differences,
        "analysis.band_powers.alpha",
        export.analysis.band_powers.alpha,
        result.alpha_power,
    );
    compare_replay_field(
        &mut differences,
        "analysis.band_powers.beta",
        export.analysis.band_powers.beta,
        result.beta_power,
    );
    compare_replay_field(
        &mut differences,
        "analysis.band_powers.gamma",
        export.analysis.band_powers.gamma,
        result.gamma_power,
    );

    compare_level_diagnostics(
        &mut differences,
        export.analysis.level.as_ref(),
        result.level_diagnostics.as_ref(),
    );

    if requires_candidate_feature_payload(export.meta.model_signature.schema_version) {
        let actual = result.scientific_diagnostics.as_ref();
        compare_serialized_diagnostic(
            &mut differences,
            "analysis.candidate_stimulus_features_v1",
            export.analysis.candidate_stimulus_features_v1.as_ref(),
            actual.and_then(|value| value.candidate_stimulus_features_v1.as_ref()),
        );
        compare_serialized_diagnostic(
            &mut differences,
            "analysis.candidate_modulation_routing_v1",
            export.analysis.candidate_modulation_routing_v1.as_ref(),
            actual.and_then(|value| value.candidate_modulation_routing_v1.as_ref()),
        );
    }

    compare_serialized_diagnostic(
        &mut differences, "analysis.rendered_assr_v1",
        export.analysis.rendered_assr_v1.as_ref(),
        result.scientific_diagnostics.as_ref().and_then(|d| d.rendered_assr_v1.as_ref()),
    );
    compare_serialized_diagnostic(
        &mut differences, "analysis.candidate_dynamic", export.analysis.candidate_dynamic.as_ref(),
        result.scientific_diagnostics.as_ref().and_then(|d| d.candidate_dynamic.as_ref()),
    );
    compare_serialized_diagnostic(
        &mut differences, "analysis.candidate_input_drive", export.analysis.candidate_input_drive.as_ref(),
        result.scientific_diagnostics.as_ref().and_then(|d| d.candidate_input_drive.as_ref()),
    );
    let mut checked_numeric_fields = 10 + serialized_numeric_count(export.analysis.candidate_input_drive.as_ref()) + serialized_numeric_count(export.analysis.rendered_assr_v1.as_ref())
        + serialized_numeric_count(export.analysis.candidate_dynamic.as_ref());
    if requires_candidate_feature_payload(export.meta.model_signature.schema_version) {
        checked_numeric_fields +=
            serialized_numeric_count(export.analysis.candidate_stimulus_features_v1.as_ref());
        checked_numeric_fields +=
            serialized_numeric_count(export.analysis.candidate_modulation_routing_v1.as_ref());
    }
    if let Some(expected_aggregate) = export.replicated_analysis.as_ref() {
        let first = expected_aggregate.replicates.first().ok_or_else(|| {
            ReplayExportError::Input("replicated_analysis has no realizations".to_string())
        })?;
        let replay_aggregate = evaluate_preset_replicated(
            &export.preset,
            &goal,
            &config,
            first.identity.run_seed,
            first.identity.panel,
            expected_aggregate.replicates.len(),
        )
        .map_err(|error| ReplayExportError::Input(error.to_string()))?;
        if expected_aggregate.replicates.len() != replay_aggregate.replicates.len() {
            differences.push(format!(
                "replicated_analysis.replicates: expected {}, got {}",
                expected_aggregate.replicates.len(),
                replay_aggregate.replicates.len()
            ));
        }
        for (index, (expected, actual)) in expected_aggregate
            .replicates
            .iter()
            .zip(replay_aggregate.replicates.iter())
            .enumerate()
        {
            if expected.identity != actual.identity {
                differences.push(format!(
                    "replicated_analysis.replicates[{index}].identity differs"
                ));
            }
            macro_rules! compare_observation {
                ($field:ident) => {
                    compare_replay_field(
                        &mut differences,
                        &format!(
                            "replicated_analysis.replicates[{index}].{}",
                            stringify!($field)
                        ),
                        expected.$field,
                        actual.$field,
                    )
                };
            }
            compare_observation!(score);
            compare_observation!(fhn_firing_rate);
            compare_observation!(dominant_freq);
            compare_observation!(delta_power);
            compare_observation!(theta_power);
            compare_observation!(alpha_power);
            compare_observation!(beta_power);
            compare_observation!(gamma_power);
            compare_observation!(brightness);
        }
        compare_summary(
            &mut differences,
            "replicated_analysis.score",
            &expected_aggregate.score,
            &replay_aggregate.score,
        );
        compare_summary(
            &mut differences,
            "replicated_analysis.fhn_firing_rate",
            &expected_aggregate.fhn_firing_rate,
            &replay_aggregate.fhn_firing_rate,
        );
        compare_summary(
            &mut differences,
            "replicated_analysis.dominant_freq",
            &expected_aggregate.dominant_freq,
            &replay_aggregate.dominant_freq,
        );
        compare_summary(
            &mut differences,
            "replicated_analysis.delta_power",
            &expected_aggregate.delta_power,
            &replay_aggregate.delta_power,
        );
        compare_summary(
            &mut differences,
            "replicated_analysis.theta_power",
            &expected_aggregate.theta_power,
            &replay_aggregate.theta_power,
        );
        compare_summary(
            &mut differences,
            "replicated_analysis.alpha_power",
            &expected_aggregate.alpha_power,
            &replay_aggregate.alpha_power,
        );
        compare_summary(
            &mut differences,
            "replicated_analysis.beta_power",
            &expected_aggregate.beta_power,
            &replay_aggregate.beta_power,
        );
        compare_summary(
            &mut differences,
            "replicated_analysis.gamma_power",
            &expected_aggregate.gamma_power,
            &replay_aggregate.gamma_power,
        );
        compare_summary(
            &mut differences,
            "replicated_analysis.brightness",
            &expected_aggregate.brightness,
            &replay_aggregate.brightness,
        );
        checked_numeric_fields += expected_aggregate.replicates.len() * 10 + 9 * 7;
    }

    if !differences.is_empty() {
        return Err(ReplayExportError::NumericalMismatch(differences));
    }
    Ok(ReplayReport {
        goal: goal_kind,
        score: result.score,
        checked_numeric_fields,
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::brain_type::BrainType;
    use crate::level_calibration::LevelCalibrationProfile;
    use crate::model_signature::{
        RendererRevision, LEGACY_MODEL_SIGNATURE_SCHEMA_VERSION, MODEL_SIGNATURE_SCHEMA_VERSION,
    };
    use crate::pipeline::{evaluate_preset, evaluate_preset_detailed};
    use crate::reproducibility::{SeedPanel, SeedPolicy};

    fn temp_export_path(name: &str) -> std::path::PathBuf {
        std::env::temp_dir().join(format!(
            "nmm_{name}_{}_{}.json",
            std::process::id(),
            std::thread::current().name().unwrap_or("test")
        ))
    }

    #[test]
    fn replay_export_round_trip_matches_current_renderer() {
        let path = temp_export_path("replay_round_trip");
        let preset = Preset::default();
        let goal_kind = GoalKind::Focus;
        let goal = Goal::new(goal_kind);
        let config = SimulationConfig {
            duration_secs: 3.0,
            brain_type: BrainType::Normal,
            ..SimulationConfig::default()
        };
        let result = evaluate_preset(&preset, &goal, &config);
        export_preset(&preset, &result, goal_kind, 3, config.duration_secs, &path).unwrap();

        let replay = replay_export(&path).expect("current export should replay exactly");
        assert_eq!(replay.goal, goal_kind);
        assert_eq!(replay.score.to_bits(), result.score.to_bits());
        assert_eq!(replay.checked_numeric_fields, 10);

        let mut json: serde_json::Value =
            serde_json::from_slice(&std::fs::read(&path).unwrap()).unwrap();
        json["meta"]["score"] = serde_json::json!(result.score + 0.01);
        std::fs::write(&path, serde_json::to_vec_pretty(&json).unwrap()).unwrap();
        let error = replay_export(&path).unwrap_err();
        assert_eq!(error.exit_code(), 2);
        assert!(error.to_string().contains("meta.score"));
        let _ = std::fs::remove_file(path);
    }

    #[test]
    fn calibrated_candidate_export_embeds_profile_and_rejects_hash_tampering() {
        let path = temp_export_path("candidate_level_replay");
        let preset: Preset =
            serde_json::from_str(include_str!("../presets/isolation_normal_clean.json")).unwrap();
        let goal_kind = GoalKind::Isolation;
        let goal = Goal::new(goal_kind);
        let config = SimulationConfig {
            duration_secs: 2.1,
            model_version: crate::model_signature::ModelVersion::CandidateV2,
            candidate_dynamics: None, // Frozen pre-P-04 compatibility case.
            seed_policy: SeedPolicy::domain_separated(42, SeedPanel::Direct, 0),
            level_calibration_profile: Some(LevelCalibrationProfile::virtual_reference_v1()),
            assr_enabled: false,
            thalamic_gate_enabled: false,
            cet_enabled: false,
            candidate_auditory_feature_revision:
                crate::auditory::CandidateAuditoryFeatureRevision::StandardizedBandsV0,
            candidate_decimation_revision:
                crate::auditory::AuditoryDecimationRevision::BlockAverageV0,
            ..SimulationConfig::default()
        };
        let result = evaluate_preset(&preset, &goal, &config);
        export_preset(&preset, &result, goal_kind, 0, config.duration_secs, &path).unwrap();
        replay_export(&path).expect("candidate schema 4 export should replay");

        let mut json: serde_json::Value =
            serde_json::from_slice(&std::fs::read(&path).unwrap()).unwrap();
        json["meta"]["model_signature"]["level_calibration_profile"]["reference_signal"]
            ["left_level_db_spl"] = serde_json::json!(71.0);
        std::fs::write(&path, serde_json::to_vec_pretty(&json).unwrap()).unwrap();
        let error = replay_export(&path).unwrap_err();
        assert!(
            error.to_string().contains("profile hash mismatch"),
            "{error}"
        );
        let _ = std::fs::remove_file(path);
    }

    #[test]
    fn schema_six_replays_features_and_rejects_feature_or_filter_tampering() {
        let path = temp_export_path("candidate_feature_replay");
        let preset: Preset =
            serde_json::from_str(include_str!("../presets/isolation_normal_clean.json")).unwrap();
        let goal_kind = GoalKind::Isolation;
        let goal = Goal::new(goal_kind);
        let config = SimulationConfig {
            duration_secs: 3.0,
            model_version: crate::model_signature::ModelVersion::CandidateV2,
            candidate_dynamics: None, // Frozen pre-P-04 compatibility case.
            seed_policy: SeedPolicy::domain_separated(42, SeedPanel::Direct, 0),
            level_calibration_profile: Some(LevelCalibrationProfile::virtual_reference_v1()),
            assr_enabled: false,
            thalamic_gate_enabled: false,
            cet_enabled: false,
            ..SimulationConfig::default()
        };
        let result = evaluate_preset_detailed(&preset, &goal, &config).summary;
        export_preset(&preset, &result, goal_kind, 0, config.duration_secs, &path).unwrap();
        let replay = replay_export(&path).expect("schema 6 export should replay");
        assert!(replay.checked_numeric_fields > 100);

        let original = std::fs::read(&path).unwrap();
        let mut json: serde_json::Value = serde_json::from_slice(&original).unwrap();
        json["meta"]["model_signature"]["candidate_feature_analysis"]["welch_overlap_numerator"] =
            serde_json::json!(0);
        std::fs::write(&path, serde_json::to_vec_pretty(&json).unwrap()).unwrap();
        let error = replay_export(&path).unwrap_err();
        assert!(error.to_string().contains(
            "signature contains derived rates, flags, or numeric parameters that do not match this binary"
        ));

        let mut json: serde_json::Value = serde_json::from_slice(&original).unwrap();
        json["meta"]["model_signature"]["auditory_decimation"]["coefficient_blake3"] =
            serde_json::json!("00");
        std::fs::write(&path, serde_json::to_vec_pretty(&json).unwrap()).unwrap();
        let error = replay_export(&path).unwrap_err();
        assert!(error.to_string().contains(
            "signature contains derived rates, flags, or numeric parameters that do not match this binary"
        ));

        let mut json: serde_json::Value = serde_json::from_slice(&original).unwrap();
        let rms = json["analysis"]["candidate_stimulus_features_v1"]["binaural"]
            ["relative_modulation_rms"]
            .as_f64()
            .unwrap();
        json["analysis"]["candidate_stimulus_features_v1"]["binaural"]["relative_modulation_rms"] =
            serde_json::json!(rms + 0.01);
        std::fs::write(&path, serde_json::to_vec_pretty(&json).unwrap()).unwrap();
        let error = replay_export(&path).unwrap_err();
        assert!(error
            .to_string()
            .contains("candidate_stimulus_features_v1.binaural.relative_modulation_rms"));
        let _ = std::fs::remove_file(path);
    }

    #[test]
    fn checked_in_schema_five_block_average_fixture_still_replays() {
        let path = Path::new(env!("CARGO_MANIFEST_DIR"))
            .join("baselines/compatibility/p15_schema5_block_average/schema5_export.json");
        let replay = replay_export(&path).expect("frozen schema 5 fixture should replay exactly");
        assert_eq!(replay.goal, GoalKind::Isolation);
        assert!(replay.checked_numeric_fields > 100);
    }

    #[test]
    fn replay_export_checks_every_seeded_replicate_and_aggregate() {
        let path = temp_export_path("replicated_replay_round_trip");
        let preset = Preset::default();
        let goal_kind = GoalKind::Focus;
        let goal = Goal::new(goal_kind);
        let config = SimulationConfig {
            duration_secs: 2.1,
            seed_policy: SeedPolicy::domain_separated(42, SeedPanel::Finalist, 0),
            ..SimulationConfig::default()
        };
        let result = evaluate_preset(&preset, &goal, &config);
        let aggregate =
            evaluate_preset_replicated(&preset, &goal, &config, 42, SeedPanel::Finalist, 2)
                .unwrap();
        export_preset(&preset, &result, goal_kind, 3, config.duration_secs, &path).unwrap();
        attach_replicated_analysis(&path, &aggregate).unwrap();

        let decoded: PresetExport = serde_json::from_slice(&std::fs::read(&path).unwrap()).unwrap();
        assert_eq!(
            serde_json::to_value(&decoded.preset).unwrap(),
            serde_json::to_value(&preset).unwrap(),
            "exported preset must round-trip exactly"
        );

        let replay = replay_export(&path).expect("replicated export should replay exactly");
        assert!(replay.checked_numeric_fields > 10);

        let mut json: serde_json::Value =
            serde_json::from_slice(&std::fs::read(&path).unwrap()).unwrap();
        let score = json["replicated_analysis"]["replicates"][1]["score"]
            .as_f64()
            .unwrap();
        json["replicated_analysis"]["replicates"][1]["score"] = serde_json::json!(score + 0.01);
        std::fs::write(&path, serde_json::to_vec_pretty(&json).unwrap()).unwrap();
        let error = replay_export(&path).unwrap_err();
        assert!(error.to_string().contains("replicated_analysis"));
        let _ = std::fs::remove_file(path);
    }

    #[test]
    fn old_unversioned_signature_is_readable_but_not_replayable() {
        let mut signature = SimulationConfig::default().model_signature();
        signature.schema_version = 1;
        signature.renderer_revision = RendererRevision::LegacyUnversioned;
        signature.renderer_source_revision = None;
        let json = serde_json::to_value(&signature).unwrap();
        let mut object = json.as_object().unwrap().clone();
        object.remove("schema_version");
        object.remove("renderer_revision");
        object.remove("renderer_source_revision");
        let decoded: crate::model_signature::ModelSignature =
            serde_json::from_value(serde_json::Value::Object(object)).unwrap();
        assert_eq!(decoded.schema_version, 1);
        assert_eq!(
            decoded.renderer_revision,
            RendererRevision::LegacyUnversioned
        );
        assert!(SimulationConfig::try_from(&decoded).is_err());
    }

    #[test]
    fn malformed_export_is_an_input_error() {
        let path = temp_export_path("malformed");
        std::fs::write(&path, b"not-json").unwrap();
        let error = replay_export(&path).unwrap_err();
        assert_eq!(error.exit_code(), 1);
        let _ = std::fs::remove_file(path);
    }

    #[test]
    fn signature_schema_and_renderer_match_the_linked_dsp() {
        let legacy = SimulationConfig::default().model_signature();
        assert_eq!(legacy.schema_version, LEGACY_MODEL_SIGNATURE_SCHEMA_VERSION);
        assert_eq!(
            legacy.renderer_revision,
            RendererRevision::DspBrownHfV2BinauralBeatV1
        );
        assert_eq!(
            legacy.renderer_revision.as_str(),
            noise_generator_core::RENDERER_REVISION
        );
        let seeded = SimulationConfig {
            seed_policy: SeedPolicy::domain_separated(42, SeedPanel::Direct, 0),
            ..SimulationConfig::default()
        }
        .model_signature();
        assert_eq!(seeded.schema_version, MODEL_SIGNATURE_SCHEMA_VERSION);
        assert_eq!(
            seeded.renderer_revision,
            RendererRevision::DspBrownHfV2BinauralBeatV1SeededV1
        );
        assert_eq!(
            seeded.renderer_revision.as_str(),
            noise_generator_core::SEEDED_RENDERER_REVISION
        );
        let lockfile = include_str!("../Cargo.lock");
        assert!(
            lockfile.contains(crate::model_signature::DSP_SOURCE_REVISION),
            "Cargo.lock must pin the DSP revision exported in ModelSignature"
        );
        let manifest = include_str!("../Cargo.toml");
        assert!(
            manifest.contains(crate::model_signature::DSP_SOURCE_REVISION),
            "Cargo.toml must pin the DSP revision exported in ModelSignature"
        );
    }
}
