use neural_preset_optimizer::{
    auditory::assr_analysis::ResponseSource,
    export::{export_preset, replay_export},
    level_calibration::LevelCalibrationProfile,
    model_signature::ModelVersion,
    pipeline::{evaluate_preset_detailed, try_evaluate_preset_detailed, SimulationConfig},
    preset::Preset,
    reproducibility::{SeedPanel, SeedPolicy},
    scoring::{Goal, GoalKind},
};
fn config() -> SimulationConfig {
    SimulationConfig {
        duration_secs: 5.0,
        model_version: ModelVersion::CandidateV2,
        candidate_dynamics: None, // Frozen pre-P-04 compatibility case.
        seed_policy: SeedPolicy::domain_separated(42, SeedPanel::Direct, 0),
        level_calibration_profile: Some(LevelCalibrationProfile::virtual_reference_v1()),
        assr_analysis_enabled: true,
        ..Default::default()
    }
}
#[test]
fn diagnostic_is_score_inert_and_replay_checks_payload_and_signature() {
    let preset: Preset =
        serde_json::from_str(include_str!("../presets/isolation_normal_clean.json")).unwrap();
    let goal = Goal::new(GoalKind::Isolation);
    let cfg = config();
    let mut old = cfg.clone();
    old.assr_analysis_enabled = false;
    let old_result = evaluate_preset_detailed(&preset, &goal, &old);
    let result = evaluate_preset_detailed(&preset, &goal, &cfg);
    assert_eq!(old_result.summary.score, result.summary.score);
    assert_eq!(
        old_result.bilateral.combined.eeg,
        result.bilateral.combined.eeg
    );
    assert_eq!(result.summary.model_signature.schema_version, 7);
    let analyses = result
        .summary
        .scientific_diagnostics
        .as_ref()
        .unwrap()
        .rendered_assr_v1
        .as_ref()
        .unwrap();
    assert_eq!(analyses.len(), 64);
    assert!(analyses
        .iter()
        .all(|a| a.response_source == ResponseSource::LegacyModel));
    assert!(analyses
        .iter()
        .flat_map(|a| &a.rates)
        .all(|r| r.itpc.is_none()));
    let replay_cfg = SimulationConfig::try_from(&result.summary.model_signature).unwrap();
    assert!(replay_cfg.assr_analysis_enabled);
    assert!(
        !SimulationConfig::try_from(&old_result.summary.model_signature)
            .unwrap()
            .assr_analysis_enabled
    );
    let path = std::env::temp_dir().join(format!("p05-replay-{}.json", std::process::id()));
    export_preset(
        &preset,
        &result.summary,
        GoalKind::Isolation,
        0,
        cfg.duration_secs,
        &path,
    )
    .unwrap();
    replay_export(&path).unwrap();
    let original = std::fs::read(&path).unwrap();
    let mut json: serde_json::Value = serde_json::from_slice(&original).unwrap();
    json["analysis"]["rendered_assr_v1"][0]["trials"][0]["reference_blake3"] = "tampered".into();
    std::fs::write(&path, serde_json::to_vec(&json).unwrap()).unwrap();
    assert!(replay_export(&path)
        .unwrap_err()
        .to_string()
        .contains("reference_blake3"));
    let mut json: serde_json::Value = serde_json::from_slice(&original).unwrap();
    json["analysis"]
        .as_object_mut()
        .unwrap()
        .remove("rendered_assr_v1");
    std::fs::write(&path, serde_json::to_vec(&json).unwrap()).unwrap();
    assert!(replay_export(&path).is_err());
    let mut json: serde_json::Value = serde_json::from_slice(&original).unwrap();
    json["meta"]["model_signature"]["assr_analysis"]["minimum_snr_db"] = 0.0.into();
    std::fs::write(&path, serde_json::to_vec(&json).unwrap()).unwrap();
    assert!(replay_export(&path).is_err());
    std::fs::remove_file(path).unwrap();
}
#[test]
fn incompatible_frontends_are_rejected() {
    let mut cfg = config();
    cfg.model_version = ModelVersion::LegacyV1;
    assert!(
        try_evaluate_preset_detailed(&Preset::default(), &Goal::new(GoalKind::Focus), &cfg)
            .is_err()
    );
    cfg.model_version = ModelVersion::CandidateV2;
    cfg.candidate_decimation_revision =
        neural_preset_optimizer::auditory::AuditoryDecimationRevision::BlockAverageV0;
    assert!(
        try_evaluate_preset_detailed(&Preset::default(), &Goal::new(GoalKind::Focus), &cfg)
            .is_err()
    );
}
