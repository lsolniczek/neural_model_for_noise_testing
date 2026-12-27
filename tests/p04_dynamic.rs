use neural_preset_optimizer::{
    auditory::assr_analysis::{signal_hash, ResponseSource},
    export::{export_preset, replay_export},
    level_calibration::LevelCalibrationProfile,
    model_signature::ModelVersion,
    neural::candidate_dynamics,
    pipeline::{evaluate_preset_detailed, try_evaluate_preset_detailed, SimulationConfig},
    preset::Preset,
    reproducibility::{SeedPanel, SeedPolicy},
    scoring::{Goal, GoalKind},
};
fn config() -> SimulationConfig {
    SimulationConfig {
        duration_secs: 5.0,
        model_version: ModelVersion::CandidateV2,
        seed_policy: SeedPolicy::domain_separated(42, SeedPanel::Direct, 0),
        level_calibration_profile: Some(LevelCalibrationProfile::virtual_reference_v1()),
        ..Default::default()
    }
}
fn preset() -> Preset {
    serde_json::from_str(include_str!("../presets/isolation_normal_clean.json")).unwrap()
}
#[test]
fn candidate_owns_response_score_assr_and_effective_signature() {
    let cfg = config();
    let p = preset();
    let goal = Goal::new(GoalKind::Isolation);
    let result = evaluate_preset_detailed(&p, &goal, &cfg);
    assert_eq!(result.summary.model_signature.schema_version, 9);
    assert!(!result.summary.model_signature.auditory_flags.assr_enabled);
    let d = result.summary.scientific_diagnostics.as_ref().unwrap();
    let dynamic = d.candidate_dynamic.as_ref().unwrap();
    assert!(d.candidate_cortical_response.is_none());
    assert_eq!(
        dynamic.combined_response_blake3,
        signal_hash(&result.bilateral.combined.eeg)
    );
    let bp = candidate_dynamics::spectrum(
        &result.bilateral.combined.eeg[dynamic.valid_start_sample..dynamic.valid_end_sample],
    )
    .0
    .normalized();
    assert_eq!(result.summary.alpha_power, bp.alpha);
    assert_eq!(
        result.summary.multi_score.candidate_dynamic,
        Some(result.summary.score)
    );
    assert!(result.summary.multi_score.legacy_v1_neural.is_none());
    for a in d.rendered_assr_v1.as_ref().unwrap() {
        assert_eq!(a.response_source, ResponseSource::CandidateDynamic);
        let expected = if a.ear == "left" {
            &dynamic.left
        } else {
            &dynamic.right
        };
        // Analyzer provenance hashes only the common valid interval.
        assert_eq!(
            a.trials[0].response_blake3.as_ref().unwrap(),
            &signal_hash(&expected.response[a.trials[0].valid_start..a.trials[0].valid_end])
        );
        assert!(a.rates.iter().all(|r| r.itpc.is_none()));
    }
    let mut bypass = cfg.clone();
    bypass.assr_enabled = false;
    bypass.cet_enabled = false;
    bypass.thalamic_gate_enabled = false;
    bypass.physiological_thalamic_gate_enabled = true;
    bypass.jr_stochastic_sigma = 999.0;
    bypass.cet_b_slow_gain = 200.0;
    let b = evaluate_preset_detailed(&p, &goal, &bypass);
    assert_eq!(result.bilateral.combined.eeg, b.bilateral.combined.eeg);
    assert_eq!(result.summary.score, b.summary.score);
    assert_eq!(result.summary.model_signature, b.summary.model_signature);
    let mut historical = cfg.clone();
    historical.candidate_dynamics = None;
    let old = evaluate_preset_detailed(&p, &goal, &historical);
    assert_eq!(old.summary.model_signature.schema_version, 6);
    assert_ne!(old.bilateral.combined.eeg, result.bilateral.combined.eeg);
    assert_ne!(old.summary.score, result.summary.score);
}
#[test]
fn dynamic_export_replays_and_rejects_missing_or_tampered_data() {
    let mut cfg = config();
    cfg.brain_type = neural_preset_optimizer::brain_type::BrainType::Aging;
    cfg.fixed_arousal = Some(0.7);
    cfg.candidate_dynamics.as_mut().unwrap().parameter_seed = Some(19);
    let p = preset();
    let goal = Goal::new(GoalKind::Isolation);
    let result = evaluate_preset_detailed(&p, &goal, &cfg);
    let path = std::env::temp_dir().join(format!("p04-{}.json", std::process::id()));
    export_preset(
        &p,
        &result.summary,
        GoalKind::Isolation,
        0,
        cfg.duration_secs,
        &path,
    )
    .unwrap();
    replay_export(&path).unwrap();
    let original: serde_json::Value =
        serde_json::from_slice(&std::fs::read(&path).unwrap()).unwrap();
    for pointer in [
        "/analysis/candidate_dynamic/left/response/1500",
        "/meta/model_signature/candidate_dynamics/parameters/tau_i_secs",
    ] {
        let mut json = original.clone();
        *json.pointer_mut(pointer).unwrap() = 123.0.into();
        std::fs::write(&path, serde_json::to_vec(&json).unwrap()).unwrap();
        assert!(replay_export(&path).is_err());
    }
    for field in ["candidate_dynamic", "rendered_assr_v1"] {
        let mut json = original.clone();
        json["analysis"].as_object_mut().unwrap().remove(field);
        std::fs::write(&path, serde_json::to_vec(&json).unwrap()).unwrap();
        assert!(replay_export(&path).is_err());
    }
    std::fs::remove_file(path).unwrap();
}
#[test]
fn invalid_dynamic_config_fails_before_rendering() {
    let mut cfg = config();
    cfg.candidate_dynamics.as_mut().unwrap().noise_std = f64::NAN;
    let goal = Goal::new(GoalKind::Focus);
    assert!(try_evaluate_preset_detailed(&Preset::default(), &goal, &cfg).is_err());
    cfg = config();
    cfg.duration_secs = 3.0;
    assert!(try_evaluate_preset_detailed(&Preset::default(), &goal, &cfg).is_err());
    cfg = config();
    cfg.fixed_arousal = Some(2.0);
    assert!(try_evaluate_preset_detailed(&Preset::default(), &goal, &cfg).is_err());
}
#[test]
fn signature_float_roundtrip() {
    for brain in neural_preset_optimizer::brain_type::BrainType::all() {
        for seed in [None, Some(17), Some(u64::MAX)] {
            let mut cfg = config();
            cfg.brain_type = *brain;
            cfg.candidate_dynamics.as_mut().unwrap().parameter_seed = seed;
            let original = cfg.model_signature();
            let text = serde_json::to_string(&original).unwrap();
            let decoded = serde_json::from_str(&text).unwrap();
            assert_eq!(original, decoded);
            assert_eq!(
                SimulationConfig::try_from(&decoded)
                    .unwrap()
                    .model_signature(),
                original
            );
        }
    }
}
