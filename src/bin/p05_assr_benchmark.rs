//! Frozen, bounded P-05A engineering acceptance. No neuronal efficacy claims.
use neural_preset_optimizer::auditory::{
    assr_analysis::*, AuditoryDecimationRevision, GammatoneFilterbank,
};
use neural_preset_optimizer::level_calibration::LevelCalibrationProfile;
use rand::{Rng, SeedableRng};
use rand_chacha::ChaCha12Rng;
use rand_distr::{Distribution, Normal};
use serde::{Deserialize, Serialize};
use std::{f64::consts::PI, time::Instant};
#[derive(Deserialize)]
struct Manifest {
    schema: String,
    frozen_before_run: bool,
    analysis_revision: String,
    sample_rate_hz: usize,
    duration_secs: usize,
    independent_trials: usize,
    null_experiments: usize,
    null_trials: usize,
    null_duration_secs: usize,
    rendered: Rendered,
    held_out_seed_start: u64,
    rates_hz: Vec<f64>,
    gain: f64,
    delay_ms: f64,
    jitter_ms: f64,
    thresholds: Thresholds,
}
#[derive(Deserialize)]
struct Rendered {
    carriers_hz: Vec<f64>,
    rates_hz: Vec<f64>,
    depths: Vec<f64>,
    levels: Vec<f64>,
    duration_secs: usize,
    warmup_secs: usize,
    end_guard_samples: usize,
}
#[derive(Deserialize)]
struct Thresholds {
    amplitude_error_max: f64,
    phase_error_rad_max: f64,
    jitter_error_ms_max: f64,
    null_false_positive_fraction_max: f64,
    random_phase_ppc_abs_max: f64,
    rms_match_db_max: f64,
    runtime_seconds_max: f64,
}
#[derive(Serialize)]
struct Record {
    name: String,
    analysis: AssrAnalysis,
}
fn trials_analysis(
    m: &Manifest,
    f: f64,
    seed: u64,
    jitter: bool,
    null: bool,
) -> (AssrAnalysis, f64) {
    let mut rng = ChaCha12Rng::seed_from_u64(seed);
    let n = m.sample_rate_hz
        * if null {
            m.null_duration_secs
        } else {
            m.duration_secs
        };
    let x: Vec<_> = (0..n)
        .map(|i| 1.0 + (2.0 * PI * f * i as f64 / m.sample_rate_hz as f64).cos())
        .collect();
    let normal = Normal::new(0.0, m.jitter_ms).unwrap();
    let mut delays = Vec::new();
    let mut responses = Vec::new();
    let count = if null {
        m.null_trials
    } else {
        m.independent_trials
    };
    for _ in 0..count {
        let delay = m.delay_ms + if jitter { normal.sample(&mut rng) } else { 0.0 };
        delays.push(delay);
        let phase = if null {
            rng.gen::<f64>() * 2.0 * PI
        } else {
            -2.0 * PI * f * delay / 1000.0
        };
        responses.push(
            (0..n)
                .map(|i| {
                    m.gain * (2.0 * PI * f * i as f64 / m.sample_rate_hz as f64 + phase).cos()
                        + 0.02 * (rng.gen::<f64>() - 0.5)
                })
                .collect::<Vec<_>>(),
        );
    }
    let ids: Vec<_> = (0..count)
        .map(|k| format!("seed{seed}_neural{k}"))
        .collect();
    let trials: Vec<_> = responses
        .iter()
        .zip(&ids)
        .map(|(y, id)| AssrTrial {
            id,
            reference: &x,
            response: Some(y),
            valid: 0..n,
            time_origin_secs: 0.0,
            independent: true,
            timing_markers: None,
        })
        .collect();
    let targets = [AssrTarget {
        frequency_hz: f,
        origin: TargetOrigin::Protocol,
    }];
    let a = analyze_assr(
        &AssrInput {
            reference_id: "analytic_carrier",
            ear: "protocol",
            carrier_hz: Some(1000.0),
            level_profile_id: None,
            sample_rate_hz: m.sample_rate_hz as f64,
            response_source: ResponseSource::Synthetic,
            response_unit: "fixture_amplitude",
            targets: &targets,
            trials: &trials,
        },
        &AssrAnalysisConfig::default(),
    )
    .unwrap();
    let mean = delays.iter().sum::<f64>() / count as f64;
    let sd = (delays.iter().map(|d| (d - mean).powi(2)).sum::<f64>() / count as f64).sqrt();
    (a, sd)
}
fn rendered_pair(
    manifest: &Manifest,
    carrier: f64,
    rate: f64,
    depth: f64,
    level: f64,
) -> (AssrAnalysis, AssrAnalysis, f64) {
    let profile = LevelCalibrationProfile::virtual_reference_v1();
    let total_samples = manifest.rendered.duration_secs * 1000;
    let valid_start = manifest.rendered.warmup_secs * 1000;
    let valid_end = total_samples - manifest.rendered.end_guard_samples;
    let audio = |d: f64| -> Vec<f32> {
        (0..total_samples * 48)
            .map(|i| {
                let t = i as f64 / 48_000.0;
                (level * (1.0 + d * (2.0 * PI * rate * t).cos()) / (1.0 + d * d / 2.0).sqrt()
                    * (2.0 * PI * carrier * t).sin()) as f32
            })
            .collect()
    };
    let a = audio(depth);
    let b = audio(0.0);
    let rms =
        |x: &[f32]| (x.iter().map(|v| (*v as f64).powi(2)).sum::<f64>() / x.len() as f64).sqrt();
    let difference = 20.0 * (rms(&a) / rms(&b)).log10();
    let capture = |audio: &[f32]| {
        GammatoneFilterbank::new(48_000.0)
            .process_to_calibrated_band_groups_with_channels_revision(
                audio,
                &profile,
                true,
                AuditoryDecimationRevision::LinearPhaseFirV1,
            )
            .unwrap()
    };
    let a = capture(&a);
    let b = capture(&b);
    // Carrier selection uses the input centre frequency, never the response.
    let channel = a
        .channel_center_frequencies_hz
        .iter()
        .enumerate()
        .min_by(|(_, x), (_, y)| (*x - carrier).abs().total_cmp(&(*y - carrier).abs()))
        .unwrap()
        .0;
    let targets = [AssrTarget {
        frequency_hz: rate,
        origin: TargetOrigin::Protocol,
    }];
    let measure = |x: &[f64]| {
        let dc = x[valid_start..valid_end].iter().sum::<f64>() / (valid_end - valid_start) as f64;
        let y: Vec<_> = (0..x.len())
            .map(|i| 0.7 * (x[i.saturating_sub(3)] - dc))
            .collect();
        let trials = [AssrTrial {
            id: "rendered",
            reference: x,
            response: Some(&y),
            valid: valid_start..valid_end,
            time_origin_secs: 0.0,
            independent: false,
            timing_markers: None,
        }];
        analyze_assr(
            &AssrInput {
                reference_id: "rendered_carrier_channel",
                ear: "left",
                carrier_hz: Some(carrier),
                level_profile_id: Some(&profile.id),
                sample_rate_hz: 1000.0,
                response_source: ResponseSource::Synthetic,
                response_unit: "linear_fixture",
                targets: &targets,
                trials: &trials,
            },
            &Default::default(),
        )
        .unwrap()
    };
    let mut target = measure(&a.channel_envelopes_decimated[channel]);
    let control = measure(&b.channel_envelopes_decimated[channel]);
    attach_matched_control(
        &mut target,
        &control,
        "rms_matched_unmodulated_carrier",
        difference,
    )
    .unwrap();
    (target, control, difference)
}
fn main() {
    let started = Instant::now();
    let bytes = std::fs::read("benchmarks/p05/manifest.json").unwrap();
    let m: Manifest = serde_json::from_slice(&bytes).unwrap();
    assert_eq!(m.schema, "nmm_p05a_benchmark_v1");
    assert!(m.frozen_before_run);
    assert_eq!(m.analysis_revision, REVISION);
    let mut records = Vec::new();
    let mut amp_error = 0.0_f64;
    let mut phase_error = 0.0_f64;
    let mut jitter_error = 0.0_f64;
    for (i, &f) in m.rates_hz.iter().enumerate() {
        let (a, _) = trials_analysis(&m, f, m.held_out_seed_start + i as u64, false, false);
        let r = &a.rates[0];
        assert_eq!(r.status, MeasurementStatus::Available);
        amp_error = amp_error.max((r.response_peak_amplitude.unwrap() - m.gain).abs());
        phase_error =
            phase_error.max((r.mean_phase_rad.unwrap() + 2.0 * PI * f * m.delay_ms / 1000.0).abs());
        records.push(Record {
            name: format!("known_gain_delay_{f}"),
            analysis: a,
        });
        let (a, sd) = trials_analysis(&m, f, m.held_out_seed_start + 100 + i as u64, true, false);
        jitter_error = jitter_error.max((a.rates[0].trial_lag_circular_sd_ms.unwrap() - sd).abs());
        records.push(Record {
            name: format!("trial_jitter_{f}"),
            analysis: a,
        });
    }
    let mut false_positives = 0;
    let mut ppcs = Vec::new();
    for i in 0..m.null_experiments {
        let (a, _) = trials_analysis(
            &m,
            40.0,
            m.held_out_seed_start + 1000 + i as u64,
            false,
            true,
        );
        false_positives +=
            usize::from(a.rates[0].synchronized_after_family_correction == Some(true));
        ppcs.push(a.rates[0].ppc.unwrap());
        records.push(Record {
            name: format!("held_out_random_phase_{i}"),
            analysis: a,
        });
    }
    let mut max_rms_difference = 0.0_f64;
    let mut rendered_pass = true;
    let mut pairs = 0;
    for &carrier in &m.rendered.carriers_hz {
        for &rate in &m.rendered.rates_hz {
            for &depth in &m.rendered.depths {
                for &level in &m.rendered.levels {
                    let (a, b, d) = rendered_pair(&m, carrier, rate, depth, level);
                    max_rms_difference = max_rms_difference.max(d.abs());
                    rendered_pass &= a.rates[0].status == MeasurementStatus::Available
                        && a.rates[0]
                            .control_total_power_delta
                            .is_some_and(|v| v > 0.0)
                        && b.rates[0].time_plv.is_none();
                    records.push(Record {
                        name: format!("rendered_{carrier}_{rate}_{depth}_{level}"),
                        analysis: a,
                    });
                    records.push(Record {
                        name: format!("control_{carrier}_{rate}_{depth}_{level}"),
                        analysis: b,
                    });
                    pairs += 1;
                }
            }
        }
    }
    let fp = false_positives as f64 / m.null_experiments as f64;
    let ppc_mean = ppcs.iter().sum::<f64>() / ppcs.len() as f64;
    let runtime = started.elapsed().as_secs_f64();
    let n = m.null_experiments as f64;
    let z = 1.96_f64;
    let center = (fp + z * z / (2.0 * n)) / (1.0 + z * z / n);
    let half = z * (fp * (1.0 - fp) / n + z * z / (4.0 * n * n)).sqrt() / (1.0 + z * z / n);
    let t = &m.thresholds;
    let passed = amp_error <= t.amplitude_error_max
        && phase_error <= t.phase_error_rad_max
        && jitter_error <= t.jitter_error_ms_max
        && fp <= t.null_false_positive_fraction_max
        && ppc_mean.abs() <= t.random_phase_ppc_abs_max
        && max_rms_difference <= t.rms_match_db_max
        && runtime <= t.runtime_seconds_max
        && rendered_pass;
    let summary = serde_json::json!({"schema":"nmm_p05a_summary_v1","manifest_blake3":blake3::hash(&bytes).to_hex().to_string(),"analysis_config":AssrAnalysisConfig::default(),
        "analyzer_source_blake3":blake3::hash(include_bytes!("../auditory/assr_analysis.rs")).to_hex().to_string(),
        "benchmark_source_blake3":blake3::hash(include_bytes!("p05_assr_benchmark.rs")).to_hex().to_string(),
        "amplitude_error_max":amp_error,"phase_error_rad_max":phase_error,"trial_lag_dispersion_error_ms_max":jitter_error,"null_experiments":m.null_experiments,
        "false_positive_wilson_95_interval":[center-half,center+half],"false_positive_count":false_positives,"false_positive_fraction":fp,"null_ppc_mean":ppc_mean,"rendered_control_pairs":pairs,"rendered_controls_passed":rendered_pass,
        "rms_match_error_db_max":max_rms_difference,"runtime_seconds":runtime,"passed":passed,"evidence_category":"engineering_synthetic_response_only"});
    std::fs::create_dir_all("benchmarks/p05/results").unwrap();
    std::fs::write(
        "benchmarks/p05/results/raw.json",
        serde_json::to_vec_pretty(&records).unwrap(),
    )
    .unwrap();
    std::fs::write(
        "benchmarks/p05/results/summary.json",
        serde_json::to_vec_pretty(&summary).unwrap(),
    )
    .unwrap();
    println!("{}", serde_json::to_string_pretty(&summary).unwrap());
    if !passed {
        std::process::exit(1);
    }
}
