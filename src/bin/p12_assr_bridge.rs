//! P-12 reconstructed stimulus bridge; never calls the historical rate-only proxy.
use clap::Parser;
use neural_preset_optimizer::{
    auditory::{
        assr_analysis::{
            self, AssrAnalysisConfig, AssrInput, AssrTarget, AssrTrial, ResponseSource,
            TargetOrigin,
        },
        AuditoryDecimationRevision, CochlearChannelInput, GammatoneFilterbank,
    },
    brain_type::BrainType,
    level_calibration::LevelCalibrationProfile,
    neural::candidate_dynamics::{self as wc, CandidateDynamicsConfig},
    reproducibility::{Hemisphere, SeedPanel, SeedTreeV1},
};
use serde_json::{json, Value};
use std::{fs, path::PathBuf};

#[derive(Parser)]
struct Args {
    #[arg(long)]
    protocol: PathBuf,
    #[arg(long)]
    output: PathBuf,
}

fn number(p: &Value, name: &str) -> f64 {
    p[name].as_f64().expect("missing protocol number")
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args = Args::parse();
    let bytes = fs::read(args.protocol)?;
    let p: Value = serde_json::from_slice(&bytes)?;
    if p["revision"] != "p12_assr_component_v1"
        || number(&p, "render_sample_rate_hz") != 48000.0
        || number(&p, "render_seconds") != 20.0
        || number(&p, "target_hz") != 40.0
        || number(&p, "carrier_hz") != 5000.0
        || number(&p, "duty_cycle") != 0.04
        || number(&p, "candidate_model_trials") != 16.0
    {
        return Err("unsupported reconstruction protocol".into());
    }
    let cfg = CandidateDynamicsConfig {
        noise_std: number(&p, "candidate_noise_std"),
        ..Default::default()
    };
    cfg.validate()?;
    let snapshot = cfg.snapshot(BrainType::Normal);
    let profile = LevelCalibrationProfile::virtual_reference_v1();
    let mut conditions = Vec::new();
    for active in [false, true] {
        // Integer sample gates avoid floating-point drift at exact cycle boundaries.
        let audio: Vec<f32> = (0..960000)
            .map(|i| {
                if active && i % 1200 < 48 {
                    (number(&p, "digital_peak")
                        * (std::f64::consts::TAU * 5000.0 * i as f64 / 48000.0).sin())
                        as f32
                } else {
                    0.0
                }
            })
            .collect();
        let bank = GammatoneFilterbank::new(48000.0)
            .process_to_calibrated_band_groups_with_channels_revision(
                &audio,
                &profile,
                true,
                AuditoryDecimationRevision::LinearPhaseFirV1,
            )?;
        let channels = CochlearChannelInput {
            center_frequencies_hz: bank.channel_center_frequencies_hz,
            envelopes: bank.channel_envelopes_decimated,
        };
        let input = wc::pool_channels(&channels);
        let mut state = 0.0;
        let decay = (-0.001 / number(&p, "linear_time_constant_secs")).exp();
        let linear: Vec<f64> = input
            .iter()
            .map(|x| {
                let previous = state;
                state = decay * state + (1.0 - decay) * x;
                previous
            })
            .collect();
        let responses: Vec<_> = (0..16)
            .map(|i| {
                wc::simulate_ear(
                    &input,
                    &snapshot.parameters,
                    number(&p, "arousal"),
                    &cfg,
                    SeedTreeV1::new(p["candidate_run_seed"].as_u64().unwrap())
                        .evaluation(SeedPanel::BenchmarkConfirmation, i)
                        .candidate_neural_seed(Hemisphere::Left),
                )
            })
            .collect::<Result<_, _>>()?;
        let ids: Vec<_> = (0..16).map(|i| format!("model_replica_{i}")).collect();
        let targets = [AssrTarget {
            frequency_hz: 40.0,
            origin: TargetOrigin::Protocol,
        }];
        let trials: Vec<_> = responses
            .iter()
            .zip(&ids)
            .map(|(r, id)| AssrTrial {
                id,
                reference: &input,
                response: Some(&r.response),
                valid: 2000..18000,
                time_origin_secs: 0.0,
                independent: true,
                timing_markers: None,
            })
            .collect();
        let assr = assr_analysis::analyze_assr(
            &AssrInput {
                reference_id: "reconstructed_pooled_audio_envelope",
                ear: "protocol",
                carrier_hz: Some(5000.0),
                level_profile_id: Some(&profile.id),
                sample_rate_hz: 1000.0,
                response_source: ResponseSource::CandidateDynamic,
                response_unit: wc::OUTPUT_UNIT,
                targets: &targets,
                trials: &trials,
            },
            &AssrAnalysisConfig::default(),
        )?;
        // An unconditional power descriptor also exists for silence. P-05's
        // no-reference status is preserved rather than replaced with fake phase.
        let power = |x: &[f64]| -> f64 {
            let x = &x[2000..18000];
            let n = x.len() as f64;
            let mu = x.iter().sum::<f64>() / n;
            let mut re = 0.0;
            let mut im = 0.0;
            let mut weight = 0.0;
            for (i, v) in x.iter().enumerate() {
                let w = 0.5 - 0.5 * (std::f64::consts::TAU * i as f64 / n).cos();
                let phase = std::f64::consts::TAU * 40.0 * i as f64 / 1000.0;
                re += w * (v - mu) * phase.cos();
                im -= w * (v - mu) * phase.sin();
                weight += w;
            }
            2.0 * (re * re + im * im) / (weight * weight)
        };
        let candidate_power = responses.iter().map(|r| power(&r.response)).sum::<f64>() / 16.0;
        conditions.push(json!({
            "condition": if active {"Stimulus"} else {"Rest"},
            "features": {
                "acoustic_power": audio.iter().map(|x| (*x as f64).powi(2)).sum::<f64>() / audio.len() as f64,
                "linear_power": power(&linear), "candidate_power": candidate_power
            },
            "audio_blake3": blake3::hash(&audio.iter().flat_map(|x| x.to_le_bytes()).collect::<Vec<_>>()).to_hex().to_string(),
            "input_blake3": assr_analysis::signal_hash(&input),
            "response_blake3": responses.iter().map(|r| assr_analysis::signal_hash(&r.response)).collect::<Vec<_>>(),
            "assr": assr
        }));
    }
    use sha2::{Digest, Sha256};
    let output = json!({
        "revision": "p12_reconstructed_audio_bridge_v1", "protocol_sha256": format!("{:x}", Sha256::digest(bytes)),
        "stimulus_origin": "reconstructed_not_original_audio", "physical_level": null,
        "absolute_latency": null, "candidate_snapshot": snapshot, "level_profile": profile,
        "conditions": conditions, "linear_model": "first_order_lowpass_10ms_on_same_pooled_input",
        "scope": "condition_descriptors_not_subject_specific_eeg_or_preset_score",
        "source_hashes": {
            "bridge": blake3::hash(include_bytes!("p12_assr_bridge.rs")).to_hex().to_string(),
            "candidate": blake3::hash(include_bytes!("../neural/candidate_dynamics.rs")).to_hex().to_string(),
            "auditory": blake3::hash(include_bytes!("../auditory/mod.rs")).to_hex().to_string(),
            "assr": blake3::hash(include_bytes!("../auditory/assr_analysis.rs")).to_hex().to_string(),
            "cargo_lock": blake3::hash(include_bytes!("../../Cargo.lock")).to_hex().to_string()
        }
    });
    fs::write(args.output, serde_json::to_string_pretty(&output)? + "\n")?;
    Ok(())
}
