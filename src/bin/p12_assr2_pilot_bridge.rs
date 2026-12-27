//! ASSR2 engineering pilot: shape reconstruction at a declared virtual level.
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
use sha2::{Digest, Sha256};
use std::{fs, path::PathBuf};

#[derive(Parser)]
struct Args {
    #[arg(long)]
    protocol: PathBuf,
    #[arg(long)]
    audio_manifest: PathBuf,
    #[arg(long)]
    output: PathBuf,
}

fn target_power(x: &[f64], rate: f64) -> f64 {
    let x = &x[2000..18000];
    let n = x.len() as f64;
    let mean = x.iter().sum::<f64>() / n;
    let (mut re, mut im, mut weight) = (0.0, 0.0, 0.0);
    for (i, value) in x.iter().enumerate() {
        let w = 0.5 - 0.5 * (std::f64::consts::TAU * i as f64 / n).cos();
        let phase = std::f64::consts::TAU * rate * i as f64 / 1000.0;
        re += w * (value - mean) * phase.cos();
        im -= w * (value - mean) * phase.sin();
        weight += w;
    }
    2.0 * (re * re + im * im) / (weight * weight)
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args = Args::parse();
    let protocol_bytes = fs::read(&args.protocol)?;
    let protocol: Value = serde_json::from_slice(&protocol_bytes)?;
    let digest = format!("{:x}", Sha256::digest(&protocol_bytes));
    let amendment_bytes = fs::read(args.protocol.with_file_name("metadata_amendment.json"))?;
    let amendment: Value = serde_json::from_slice(&amendment_bytes)?;
    let manifest: Value = serde_json::from_slice(&fs::read(&args.audio_manifest)?)?;
    if protocol["revision"] != "assr2_technical_pilot_v1"
        || protocol["render_sample_rate_hz"] != 48000
        || protocol["render_seconds"] != 20.0
        || protocol["candidate_model_trials"] != 2
        || protocol["candidate_noise_std"] != 0.015
        || protocol["arousal"] != 0.5
        || protocol["candidate_run_seed"] != 1205
        || protocol["linear_time_constant_seconds"] != 0.01
        || protocol["model_valid_start_seconds"] != 2.0
        || protocol["model_valid_end_seconds"] != 18.0
        || manifest["protocol_sha256"] != digest
        || amendment["protocol_sha256"] != digest
        || manifest["amendment_sha256"] != format!("{:x}", Sha256::digest(&amendment_bytes))
        || !manifest["physical_spl"].is_null()
    {
        return Err("unsupported or inconsistent pilot protocol".into());
    }
    let cfg = CandidateDynamicsConfig::default();
    let snapshot = cfg.snapshot(BrainType::Normal);
    let profile = LevelCalibrationProfile::virtual_reference_v1();
    let mut results = Vec::new();
    let mut seen = Vec::new();
    for row in manifest["conditions"]
        .as_array()
        .ok_or("missing conditions")?
    {
        let rate = row["rate_hz"].as_f64().ok_or("missing rate")?;
        if row["model_supported"] == false && rate == 81.92 {
            continue;
        }
        if ![20.48, 40.96].contains(&rate) || seen.contains(&rate) {
            return Err("unsupported or duplicate model rate; do not round 81.92 to 80".into());
        }
        seen.push(rate);
        let filename = row["audio_file"].as_str().ok_or("missing audio file")?;
        if PathBuf::from(filename).components().count() != 1 {
            return Err("audio member must be a local basename".into());
        }
        let bytes = fs::read(
            args.audio_manifest
                .parent()
                .ok_or("missing parent")?
                .join(filename),
        )?;
        if bytes.len() != 960000 * 4
            || row["audio_sha256"] != format!("{:x}", Sha256::digest(&bytes))
        {
            return Err("audio length/hash mismatch".into());
        }
        let audio: Vec<f32> = bytes
            .chunks_exact(4)
            .map(|b| f32::from_le_bytes(b.try_into().unwrap()))
            .collect();
        if audio.iter().any(|x| !x.is_finite() || x.abs() > 1.0) {
            return Err("nonfinite or clipped reconstruction".into());
        }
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
        let decay = (-0.001_f64 / 0.01).exp();
        let linear: Vec<f64> = input
            .iter()
            .map(|x| {
                let previous = state;
                state = decay * state + (1.0 - decay) * x;
                previous
            })
            .collect();
        let responses = (0..2)
            .map(|replica| {
                wc::simulate_ear(
                    &input,
                    &snapshot.parameters,
                    0.5,
                    &cfg,
                    SeedTreeV1::new(1205)
                        .evaluation(SeedPanel::BenchmarkConfirmation, replica)
                        .candidate_neural_seed(Hemisphere::Left),
                )
            })
            .collect::<Result<Vec<_>, _>>()?;
        let targets = [AssrTarget {
            frequency_hz: rate,
            origin: TargetOrigin::Protocol,
        }];
        let ids = ["engineering_replica_0", "engineering_replica_1"];
        let trials: Vec<_> = responses
            .iter()
            .zip(ids)
            .map(|(response, id)| AssrTrial {
                id,
                reference: &input,
                response: Some(&response.response),
                valid: 2000..18000,
                time_origin_secs: 0.0,
                independent: true,
                timing_markers: None,
            })
            .collect();
        let assr = assr_analysis::analyze_assr(
            &AssrInput {
                reference_id: "reconstructed_500hz_am_virtual_level",
                ear: "left",
                carrier_hz: Some(500.0),
                level_profile_id: Some(&profile.id),
                sample_rate_hz: 1000.0,
                response_source: ResponseSource::CandidateDynamic,
                response_unit: wc::OUTPUT_UNIT,
                targets: &targets,
                trials: &trials,
            },
            &AssrAnalysisConfig::default(),
        )?;
        results.push(json!({
            "rate_hz": rate, "audio_sha256": row["audio_sha256"],
            "acoustic_mean_square": audio.iter().map(|x| (*x as f64).powi(2)).sum::<f64>() / audio.len() as f64,
            "pooled_target_power": target_power(&input, rate),
            "linear_target_power": target_power(&linear, rate),
            "candidate_target_power": responses.iter().map(|r| target_power(&r.response, rate)).sum::<f64>() / 2.0,
            "response_blake3": responses.iter().map(|r| assr_analysis::signal_hash(&r.response)).collect::<Vec<_>>(),
            "assr": assr
        }));
    }
    if seen.len() != 2 {
        return Err("both supported pilot rates required".into());
    }
    let output = json!({
        "revision": "assr2_pilot_model_descriptors_v1", "protocol_sha256": digest,
        "amendment_sha256": manifest["amendment_sha256"],
        "physical_spl": null, "absolute_latency": null, "candidate_snapshot": snapshot,
        "level_profile": profile, "conditions": results,
        "unsupported_rate": {"rate_hz": 81.92, "reason": "outside_validated_0.5_to_80_hz_domain"},
        "identifiability": "two_supported_acoustic_conditions_do_not_support_ranking_freely_affine_calibrated_models",
        "scope": "engineering_descriptors_at_virtual_level_no_eeg_fitting_or_population_inference",
        "source_hashes": {
            "bridge": blake3::hash(include_bytes!("p12_assr2_pilot_bridge.rs")).to_hex().to_string(),
            "candidate": blake3::hash(include_bytes!("../neural/candidate_dynamics.rs")).to_hex().to_string(),
            "auditory": blake3::hash(include_bytes!("../auditory/mod.rs")).to_hex().to_string(),
            "decimation": blake3::hash(include_bytes!("../auditory/decimation.rs")).to_hex().to_string(),
            "assr": blake3::hash(include_bytes!("../auditory/assr_analysis.rs")).to_hex().to_string(),
            "cargo_lock": blake3::hash(include_bytes!("../../Cargo.lock")).to_hex().to_string()
        }
    });
    fs::write(args.output, serde_json::to_string_pretty(&output)? + "\n")?;
    Ok(())
}
