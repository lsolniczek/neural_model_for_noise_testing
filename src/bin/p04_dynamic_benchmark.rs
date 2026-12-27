//! Bounded engineering benchmark. Parameters not fitted to human EEG.
use neural_preset_optimizer::{
    auditory::assr_analysis::{
        self, AssrAnalysisConfig, AssrInput, AssrTarget, AssrTrial, ResponseSource, TargetOrigin,
    },
    brain_type::BrainType,
    neural::candidate_dynamics::{self as wc, CandidateDynamicsConfig},
};
use rand::{Rng, SeedableRng};
use rand_chacha::ChaCha12Rng;
use serde_json::{json, Value};
use std::{fs, time::Instant};
fn input(rate: f64, level: f64, n: usize, phase: f64) -> Vec<f64> {
    (0..n)
        .map(|i| {
            level * (1.0 + 0.7 * (std::f64::consts::TAU * rate * i as f64 / 1000.0 + phase).sin())
        })
        .collect()
}
fn mse(a: &[f64], b: &[f64]) -> f64 {
    a.iter().zip(b).map(|(a, b)| (a - b).powi(2)).sum::<f64>() / a.len() as f64
}
fn ac_energy(a: &[f64]) -> f64 {
    let mean = a.iter().sum::<f64>() / a.len() as f64;
    a.iter().map(|x| (x - mean).powi(2)).sum::<f64>() / a.len() as f64
}
fn rendered_controls(m: &Value) -> Vec<Value> {
    use neural_preset_optimizer::auditory::{
        AuditoryDecimationRevision, CochlearChannelInput, GammatoneFilterbank,
    };
    use neural_preset_optimizer::level_calibration::LevelCalibrationProfile;
    let cfg = CandidateDynamicsConfig {
        noise_std: 0.0,
        ..Default::default()
    };
    let p = cfg.snapshot(BrainType::Normal).parameters;
    let profile = LevelCalibrationProfile::virtual_reference_v1();
    let m = &m["rendered_controls"];
    let n = m["seconds"].as_u64().unwrap() as usize * 48000;
    let mut records = vec![];
    for carrier in m["carriers_hz"].as_array().unwrap() {
        for rate in m["rates_hz"].as_array().unwrap() {
            let carrier = carrier.as_f64().unwrap();
            let rate = rate.as_f64().unwrap();
            let render = |depth: f64| -> Vec<f32> {
                (0..n)
                    .map(|i| {
                        let t = i as f64 / 48000.0;
                        (m["level"].as_f64().unwrap()
                            * (1.0 + depth * (std::f64::consts::TAU * rate * t).cos())
                            / (1.0 + depth * depth / 2.0).sqrt()
                            * (std::f64::consts::TAU * carrier * t).sin())
                            as f32
                    })
                    .collect()
            };
            let active = render(m["depth"].as_f64().unwrap());
            let control = render(0.0);
            let rms = |x: &[f32]| {
                (x.iter().map(|v| (*v as f64).powi(2)).sum::<f64>() / x.len() as f64).sqrt()
            };
            let rms_diff = 20.0 * (rms(&active) / rms(&control)).log10();
            let measure = |audio: &[f32]| {
                let bank = GammatoneFilterbank::new(48000.0)
                    .process_to_calibrated_band_groups_with_channels_revision(
                        audio,
                        &profile,
                        true,
                        AuditoryDecimationRevision::LinearPhaseFirV1,
                    )
                    .unwrap();
                let channels = CochlearChannelInput {
                    center_frequencies_hz: bank.channel_center_frequencies_hz,
                    envelopes: bank.channel_envelopes_decimated,
                };
                let input = wc::pool_channels(&channels);
                let response = wc::simulate_ear(&input, &p, 0.5, &cfg, [0; 32]).unwrap();
                let channel = channels
                    .center_frequencies_hz
                    .iter()
                    .enumerate()
                    .min_by(|(_, a), (_, b)| (*a - carrier).abs().total_cmp(&(*b - carrier).abs()))
                    .unwrap()
                    .0;
                let targets = [AssrTarget {
                    frequency_hz: rate,
                    origin: TargetOrigin::Protocol,
                }];
                let trials = [AssrTrial {
                    id: "rendered_pair",
                    reference: &channels.envelopes[channel],
                    response: Some(&response.response),
                    valid: 3000..input.len() - 6,
                    time_origin_secs: 0.0,
                    independent: false,
                    timing_markers: None,
                }];
                assr_analysis::analyze_assr(
                    &AssrInput {
                        reference_id: "carrier_channel",
                        ear: "left",
                        carrier_hz: Some(carrier),
                        level_profile_id: Some(&profile.id),
                        sample_rate_hz: 1000.0,
                        response_source: ResponseSource::CandidateDynamic,
                        response_unit: wc::OUTPUT_UNIT,
                        targets: &targets,
                        trials: &trials,
                    },
                    &AssrAnalysisConfig::default(),
                )
                .unwrap()
            };
            let mut a = measure(&active);
            let b = measure(&control);
            assr_analysis::attach_matched_control(
                &mut a,
                &b,
                "rms_matched_unmodulated_carrier",
                rms_diff,
            )
            .unwrap();
            let passed = a.rates[0].status == assr_analysis::MeasurementStatus::Available
                && a.rates[0].control_total_power_delta.unwrap_or(0.0) > 0.0
                && rms_diff.abs() <= m["max_rms_difference_db"].as_f64().unwrap();
            records.push(json!({"carrier_hz":carrier,"rate_hz":rate,"active":a,"control":b,"rms_difference_db":rms_diff,"passed":passed}));
        }
    }
    records
}
fn independent_trial_measurements(m: &Value) -> Vec<Value> {
    use neural_preset_optimizer::reproducibility::{Hemisphere, SeedPanel, SeedTreeV1};
    let count = m["independent_model_trials"]["count"].as_u64().unwrap() as usize;
    let seed = m["independent_model_trials"]["run_seed"].as_u64().unwrap();
    let cfg = CandidateDynamicsConfig {
        noise_std: m["independent_model_trials"]["noise_std"].as_f64().unwrap(),
        ..Default::default()
    };
    let params = cfg.snapshot(BrainType::Normal).parameters;
    [5.0, 10.0, 20.0, 40.0, 80.0]
        .iter()
        .map(|rate| {
            let reference = input(*rate, 0.2, 8000, 0.17);
            let responses: Vec<_> = (0..count)
                .map(|index| {
                    let plan = SeedTreeV1::new(seed)
                        .evaluation(SeedPanel::BenchmarkConfirmation, index as u64);
                    wc::simulate_ear(
                        &reference,
                        &params,
                        0.5,
                        &cfg,
                        plan.candidate_neural_seed(Hemisphere::Left),
                    )
                    .unwrap()
                })
                .collect();
            let ids: Vec<_> = (0..count)
                .map(|index| format!("run{seed}_confirmation_neural{index}"))
                .collect();
            let trials: Vec<_> = responses
                .iter()
                .zip(&ids)
                .map(|(r, id)| AssrTrial {
                    id,
                    reference: &reference,
                    response: Some(&r.response),
                    valid: 1000..7994,
                    time_origin_secs: 0.0,
                    independent: true,
                    timing_markers: None,
                })
                .collect();
            let targets = [AssrTarget {
                frequency_hz: *rate,
                origin: TargetOrigin::Protocol,
            }];
            let config = AssrAnalysisConfig {
                family_comparisons: 5,
                ..Default::default()
            };
            let analysis = assr_analysis::analyze_assr(
                &AssrInput {
                    reference_id: "fixed_synthetic_envelope",
                    ear: "left",
                    carrier_hz: None,
                    level_profile_id: None,
                    sample_rate_hz: 1000.0,
                    response_source: ResponseSource::CandidateDynamic,
                    response_unit: wc::OUTPUT_UNIT,
                    targets: &targets,
                    trials: &trials,
                },
                &config,
            )
            .unwrap();
            let passed = analysis.rates[0].ppc.is_some()
                && analysis.rates[0].itpc.is_some()
                && analysis.rates[0].trial_lag_circular_sd_ms.is_some();
            json!({"rate_hz":rate,"analysis":analysis,"passed":passed,
            "scope":"independent_model_noise_realizations_not_human_trials"})
        })
        .collect()
}
fn main() -> Result<(), Box<dyn std::error::Error>> {
    let start = Instant::now();
    let manifest_bytes = fs::read("benchmarks/p04/manifest.json")?;
    let m: Value = serde_json::from_slice(&manifest_bytes)?;
    let cfg = CandidateDynamicsConfig {
        noise_std: 0.0,
        ..Default::default()
    };
    let mut truth_cfg = cfg.clone();
    truth_cfg.integration_substeps = 8;
    let base = cfg.snapshot(BrainType::Normal).parameters;
    let n = (m["seconds_per_condition"].as_f64().unwrap() * 1000.0) as usize;
    let valid = 1000..n - 6;
    let conditions: Vec<_> = m["training_rates_hz"]
        .as_array()
        .unwrap()
        .iter()
        .flat_map(|f| {
            m["training_levels"]
                .as_array()
                .unwrap()
                .iter()
                .map(move |l| (f.as_f64().unwrap(), l.as_f64().unwrap()))
        })
        .collect();
    let inputs: Vec<_> = conditions
        .iter()
        .map(|(f, l)| input(*f, *l, n, 0.0))
        .collect();
    let mut cases = vec![];
    let mut fit_profiles = vec![];
    let mut max_convergence = 0.0_f64;
    for case in 0..3 {
        let mut true_p = base.clone();
        true_p.tau_i_secs = m["true_tau_i_secs"][case].as_f64().unwrap();
        true_p.input_gain = m["true_gains"][case].as_f64().unwrap();
        let mut rng =
            ChaCha12Rng::seed_from_u64(m["observation_noise_seeds"][case].as_u64().unwrap());
        let sd = m["observation_noise_sd"].as_f64().unwrap();
        let mut observed = vec![];
        for x in &inputs {
            let reference = wc::simulate_ear(x, &true_p, 0.5, &truth_cfg, [0; 32])?.response;
            let coarse = wc::simulate_ear(x, &true_p, 0.5, &cfg, [0; 32])?.response;
            max_convergence = max_convergence.max(
                (mse(&coarse[valid.clone()], &reference[valid.clone()])
                    / ac_energy(&reference[valid.clone()]))
                .sqrt(),
            );
            observed.push(
                reference
                    .iter()
                    .map(|y| {
                        let u = rng.gen::<f64>().max(f64::MIN_POSITIVE);
                        let v = rng.gen::<f64>();
                        y + sd * (-2.0 * u.ln()).sqrt() * (std::f64::consts::TAU * v).cos()
                    })
                    .collect::<Vec<_>>(),
            );
        }
        let t = m["fit_tau_i_range_step_secs"].as_array().unwrap();
        let g = m["fit_gain_range_step"].as_array().unwrap();
        let (t0, t1, dt) = (
            t[0].as_f64().unwrap(),
            t[1].as_f64().unwrap(),
            t[2].as_f64().unwrap(),
        );
        let (g0, g1, dg) = (
            g[0].as_f64().unwrap(),
            g[1].as_f64().unwrap(),
            g[2].as_f64().unwrap(),
        );
        let mut best = (f64::INFINITY, base.clone());
        let mut grid = vec![];
        for ti in 0..=((t1 - t0) / dt).round() as usize {
            for gi in 0..=((g1 - g0) / dg).round() as usize {
                let mut p = base.clone();
                p.tau_i_secs = t0 + ti as f64 * dt;
                p.input_gain = g0 + gi as f64 * dg;
                let error = inputs
                    .iter()
                    .zip(&observed)
                    .map(|(x, y)| {
                        let pred = wc::simulate_ear(x, &p, 0.5, &cfg, [0; 32])
                            .unwrap()
                            .response;
                        mse(&pred[valid.clone()], &y[valid.clone()])
                    })
                    .sum::<f64>()
                    / inputs.len() as f64;
                grid.push(json!({"tau_i_secs":p.tau_i_secs,"gain":p.input_gain,"mse":error}));
                if error < best.0 {
                    best = (error, p);
                }
            }
        }
        let test = input(
            m["holdout_rate_hz"].as_f64().unwrap(),
            m["holdout_level"].as_f64().unwrap(),
            n,
            0.71,
        );
        let expected = wc::simulate_ear(&test, &true_p, 0.5, &truth_cfg, [0; 32])?.response;
        let prediction = wc::simulate_ear(&test, &best.1, 0.5, &cfg, [0; 32])?.response;
        let holdout = (mse(&expected[valid.clone()], &prediction[valid.clone()])
            / ac_energy(&expected[valid.clone()]))
        .sqrt();
        let tau_error = (best.1.tau_i_secs / true_p.tau_i_secs - 1.0).abs();
        let gain_error = (best.1.input_gain / true_p.input_gain - 1.0).abs();
        cases.push(json!({"true_parameters":true_p,"recovered_parameters":best.1,
            "tau_relative_error":tau_error,"gain_relative_error":gain_error,"holdout_relative_rms_error":holdout,
            "observed_signal_hashes":observed.iter().map(|s|assr_analysis::signal_hash(s)).collect::<Vec<_>>(),
            "passed":tau_error<=m["max_parameter_relative_error"].as_f64().unwrap()
                &&gain_error<=m["max_parameter_relative_error"].as_f64().unwrap()
                &&holdout<=m["max_holdout_relative_rms_error"].as_f64().unwrap()}));
        fit_profiles.push(grid);
    }
    // Dynamic ASSR, including explicit RMS-matched constant envelope control.
    let mut assr = vec![];
    for rate in [5.0, 10.0, 20.0, 40.0, 80.0] {
        let x = input(rate, 0.2, 8000, 0.2);
        let y = wc::simulate_ear(&x, &base, 0.5, &cfg, [0; 32])?.response;
        let targets = [AssrTarget {
            frequency_hz: rate,
            origin: TargetOrigin::Protocol,
        }];
        let analyze = |reference: &[f64], response: &[f64]| {
            let trials = [AssrTrial {
                id: "engineering_transfer",
                reference,
                response: Some(response),
                valid: 1000..7994,
                time_origin_secs: 0.0,
                independent: false,
                timing_markers: None,
            }];
            assr_analysis::analyze_assr(
                &AssrInput {
                    reference_id: "pooled_envelope",
                    ear: "left",
                    carrier_hz: None,
                    level_profile_id: None,
                    sample_rate_hz: 1000.0,
                    response_source: ResponseSource::CandidateDynamic,
                    response_unit: wc::OUTPUT_UNIT,
                    targets: &targets,
                    trials: &trials,
                },
                &AssrAnalysisConfig::default(),
            )
            .unwrap()
        };
        let rms = (x.iter().map(|x| x * x).sum::<f64>() / x.len() as f64).sqrt();
        let control = vec![rms; 8000];
        let control_y = wc::simulate_ear(&control, &base, 0.5, &cfg, [0; 32])?.response;
        // Direct powers use the modulated reference for both responses, so a
        // constant control's missing phase reference does not imply zero power.
        let active = analyze(&x, &y);
        let baseline = analyze(&x, &control_y);
        assr.push(json!({"rate_hz":rate,"active":active,"control":baseline,
            "control_envelope_rms":rms,"control_policy":"rms_matched_pooled_envelope_synthetic_not_acoustic_control"}));
    }
    let rendered = rendered_controls(&m);
    let independent = independent_trial_measurements(&m);
    let elapsed = start.elapsed().as_secs_f64();
    let passed = independent.iter().all(|c| c["passed"] == true)
        && rendered.iter().all(|c| c["passed"] == true)
        && cases.iter().all(|c| c["passed"] == true)
        && max_convergence <= m["max_integration_relative_rms_error"].as_f64().unwrap()
        && assr
            .iter()
            .all(|c| c["active"]["rates"][0]["status"] == "available")
        && elapsed <= m["max_runtime_secs"].as_f64().unwrap();
    let summary = json!({"manifest_blake3":blake3::hash(&manifest_bytes).to_hex().to_string(),
        "model_source_blake3":blake3::hash(include_bytes!("../neural/candidate_dynamics.rs")).to_hex().to_string(),
        "benchmark_source_blake3":blake3::hash(include_bytes!("p04_dynamic_benchmark.rs")).to_hex().to_string(),
        "independent_model_trials_per_rate":m["independent_model_trials"]["count"],"independent_trial_measurements_passed":independent.iter().all(|c|c["passed"]==true),"rendered_pairs":rendered.len(),"rendered_pairs_passed":rendered.iter().all(|c|c["passed"]==true),"cases":cases,"max_integration_relative_rms_error":max_convergence,"elapsed_secs":elapsed,
        "passed":passed,"scope":"conditional_two_parameter_recovery_and_synthetic_transfer_not_human_validation"});
    fs::create_dir_all("benchmarks/p04/results")?;
    fs::write(
        "benchmarks/p04/results/summary.json",
        serde_json::to_vec_pretty(&summary)?,
    )?;
    fs::write(
        "benchmarks/p04/results/raw.json",
        serde_json::to_vec_pretty(
            &json!({"fit_profiles":fit_profiles,"assr":assr,"rendered_controls":rendered,"independent_model_trials":independent}),
        )?,
    )?;
    println!("{}", serde_json::to_string_pretty(&summary)?);
    if !passed {
        return Err("P-04 verification thresholds failed".into());
    }
    Ok(())
}
