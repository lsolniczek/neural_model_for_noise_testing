use neural_preset_optimizer::{
    auditory::{CochlearChannelInput, GammatoneFilterbank},
    brain_type::BrainType,
    export::{export_preset, replay_export, PresetExport},
    input_drive::{self, InputDriveRevision},
    neural::candidate_dynamics as wc,
    pipeline::{evaluate_preset_detailed, SimulationConfig},
    reproducibility::{SeedPanel, SeedPolicy},
    scoring::{Goal, GoalKind},
};
fn channels() -> CochlearChannelInput {
    CochlearChannelInput {
        center_frequencies_hz: GammatoneFilterbank::new(48000.).center_frequencies(),
        envelopes: vec![vec![0.5; 2000]; 32],
    }
}
#[test]
fn units_pool_compress_and_observe_actual_input() {
    let contract = InputDriveRevision::FixedPressureMeanV1;
    let s = contract.snapshot();
    assert!(
        (s.envelope_reference_peak_pa / (20e-6 * 10_f64.powf(85. / 20.)) - 2_f64.sqrt()).abs()
            < 1e-15
    );
    let mut ch = channels();
    ch.envelopes[0].fill(-0.1);
    let x = 31. * 0.5 / 32.;
    let cfg = wc::CandidateDynamicsConfig {
        noise_std: 0.,
        ..Default::default()
    };
    let seed = SeedPolicy::domain_separated(42, SeedPanel::Direct, 0)
        .evaluation_plan()
        .unwrap();
    let (response, d) = input_drive::simulate(
        &ch,
        &ch,
        &cfg.snapshot(BrainType::Normal),
        0.5,
        seed,
        2.,
        1000.,
        contract,
    )
    .unwrap();
    assert_eq!(
        response,
        wc::simulate(&ch, &ch, &cfg.snapshot(BrainType::Normal), 0.5, seed, 2.)
    );
    assert_eq!(d.left.input_blake3, response.left.input_blake3);
    assert_eq!(
        d.left.window_input_blake3,
        neural_preset_optimizer::auditory::assr_analysis::signal_hash(
            &wc::pool_channels(&ch)[1000..1994]
        )
    );
    assert_eq!(d.left, d.right);
    assert_eq!(d.valid_start_sample, 1000);
    assert_eq!(d.valid_end_sample, 1994);
    assert_eq!(d.time_origin_secs, 2.);
    assert_eq!(d.left.input.peak, x);
    assert!((d.left.stimulus_increment.mean - 4. * x / (1. + x)).abs() < 1e-13);
    assert_eq!(d.left.negative_channel_samples_full, 2000);
    assert_eq!(d.left.negative_channel_samples_window, 994);
    assert_eq!(d.left.max_compression_fraction, x / (1. + x));
    assert_eq!(response.left.response, response.right.response);
}
#[test]
fn invalid_channels_and_solver_configuration_are_errors() {
    let ch = channels();
    let mut bad = ch.clone();
    bad.envelopes[0][0] = f64::NAN;
    assert!(input_drive::validate_channels(&bad, 1000.).is_err());
    bad = ch.clone();
    bad.envelopes[0].pop();
    assert!(input_drive::validate_channels(&bad, 1000.).is_err());
    bad = ch.clone();
    bad.center_frequencies_hz.swap(0, 1);
    assert!(input_drive::validate_channels(&bad, 1000.).is_err());
    bad = ch.clone();
    bad.envelopes.pop();
    assert!(input_drive::validate_channels(&bad, 1000.).is_err());
    bad = ch.clone();
    bad.envelopes[0][0] = 4.01;
    assert!(input_drive::validate_channels(&bad, 1000.).is_err());
    assert!(input_drive::validate_channels(&ch, 999.).is_err());
    let mut snapshot = wc::CandidateDynamicsConfig::default().snapshot(BrainType::Normal);
    snapshot.parameters.input_gain = f64::NAN;
    assert!(input_drive::simulate(
        &ch,
        &ch,
        &snapshot,
        0.5,
        SeedPolicy::domain_separated(1, SeedPanel::Direct, 0)
            .evaluation_plan()
            .unwrap(),
        0.,
        1000.,
        InputDriveRevision::FixedPressureMeanV1
    )
    .is_err());
}
#[test]
fn captured_schema8_replays_and_schema9_is_numerically_identical() {
    let root = std::path::Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("baselines/compatibility/p12_schema8_input_drive");
    for name in ["normal", "aging_seeded", "asymmetric_zero_noise"] {
        let file = root.join(format!("{name}.json"));
        // The pre-change fixtures were captured in release. DSP rendering has
        // tiny profile-dependent floating-point differences; do not loosen replay.
        if !cfg!(debug_assertions) {
            replay_export(&file).unwrap();
        }
        let old: PresetExport = serde_json::from_slice(&std::fs::read(&file).unwrap()).unwrap();
        let mut cfg = SimulationConfig::try_from(&old.meta.model_signature).unwrap();
        assert_eq!(cfg.model_signature(), old.meta.model_signature);
        assert!(cfg.candidate_input_drive_revision.is_none());
        let historical =
            evaluate_preset_detailed(&old.preset, &Goal::new(GoalKind::Isolation), &cfg);
        if !cfg!(debug_assertions) {
            assert_eq!(historical.summary.score, old.meta.score);
            assert_eq!(
                historical
                    .summary
                    .scientific_diagnostics
                    .as_ref()
                    .unwrap()
                    .candidate_dynamic,
                old.analysis.candidate_dynamic
            );
        }
        cfg.candidate_input_drive_revision = Some(InputDriveRevision::FixedPressureMeanV1);
        let now = evaluate_preset_detailed(&old.preset, &Goal::new(GoalKind::Isolation), &cfg);
        assert_eq!(now.summary.score, historical.summary.score);
        assert_eq!(
            now.summary.model_signature.seeds,
            old.meta.model_signature.seeds
        );
        assert_eq!(
            now.summary
                .scientific_diagnostics
                .as_ref()
                .unwrap()
                .candidate_dynamic,
            historical
                .summary
                .scientific_diagnostics
                .as_ref()
                .unwrap()
                .candidate_dynamic
        );
        let dest =
            std::env::temp_dir().join(format!("p12-contract-{}-{name}.json", std::process::id()));
        export_preset(&old.preset, &now.summary, GoalKind::Isolation, 0, 5., &dest).unwrap();
        replay_export(&dest).unwrap();
        let mut incomplete = now.summary;
        incomplete
            .scientific_diagnostics
            .as_mut()
            .unwrap()
            .candidate_input_drive = None;
        assert!(
            export_preset(&old.preset, &incomplete, GoalKind::Isolation, 0, 5., &dest).is_err()
        );
        let json: serde_json::Value =
            serde_json::from_slice(&std::fs::read(&dest).unwrap()).unwrap();
        for pointer in [
            "/meta/model_signature/candidate_input_drive",
            "/analysis/candidate_input_drive",
        ] {
            let mut tampered = json.clone();
            *tampered.pointer_mut(pointer).unwrap() = serde_json::Value::Null;
            std::fs::write(&dest, serde_json::to_vec(&tampered).unwrap()).unwrap();
            assert!(replay_export(&dest).is_err());
        }
        for pointer in [
            "/meta/model_signature/candidate_input_drive/envelope_reference_peak_pa",
            "/analysis/candidate_input_drive/left/input/peak",
        ] {
            let mut tampered = json.clone();
            *tampered.pointer_mut(pointer).unwrap() = 999.into();
            std::fs::write(&dest, serde_json::to_vec(&tampered).unwrap()).unwrap();
            assert!(replay_export(&dest).is_err());
        }
        let mut tampered = json.clone();
        tampered["meta"]["model_signature"]["candidate_input_drive"]["revision"] = "unknown".into();
        std::fs::write(&dest, serde_json::to_vec(&tampered).unwrap()).unwrap();
        assert!(replay_export(&dest).is_err());
        std::fs::remove_file(dest).unwrap();
    }
}

#[test]
fn every_brain_parameter_seed_and_noise_mode_preserves_kernel_output() {
    let mut ch = channels();
    for (ci, channel) in ch.envelopes.iter_mut().enumerate() {
        for (i, x) in channel.iter_mut().enumerate() {
            *x = (ci + 1) as f64 / 32.
                * (0.03 + 0.02 * (std::f64::consts::TAU * 40. * i as f64 / 1000.).cos());
        }
    }
    let seeds = SeedPolicy::domain_separated(2026092301, SeedPanel::Direct, 3)
        .evaluation_plan()
        .unwrap();
    for brain in BrainType::all() {
        for parameter_seed in [None, Some(19), Some(u64::MAX)] {
            for noise_std in [0., 0.015] {
                let snapshot = wc::CandidateDynamicsConfig {
                    parameter_seed,
                    noise_std,
                    ..Default::default()
                }
                .snapshot(*brain);
                let (actual, d) = input_drive::simulate(
                    &ch,
                    &ch,
                    &snapshot,
                    0.7,
                    seeds,
                    0.,
                    1000.,
                    InputDriveRevision::FixedPressureMeanV1,
                )
                .unwrap();
                assert_eq!(actual, wc::simulate(&ch, &ch, &snapshot, 0.7, seeds, 0.));
                assert_eq!(d.left.input_blake3, actual.left.input_blake3);
                if noise_std == 0. {
                    assert_eq!(actual.left.response, actual.right.response);
                } else {
                    assert_ne!(actual.left.response, actual.right.response);
                }
            }
        }
    }
}

#[test]
fn unknown_contract_fields_are_rejected_and_legacy_has_no_contract() {
    let mut value =
        serde_json::to_value(InputDriveRevision::FixedPressureMeanV1.snapshot()).unwrap();
    value["extra_gain"] = 2.into();
    assert!(serde_json::from_value::<input_drive::InputDriveSnapshot>(value).is_err());
    let cfg = SimulationConfig::default();
    assert!(cfg.model_signature().candidate_input_drive.is_none());
    let value = serde_json::to_value(cfg.model_signature()).unwrap();
    assert!(value.get("candidate_input_drive").is_none());
}
