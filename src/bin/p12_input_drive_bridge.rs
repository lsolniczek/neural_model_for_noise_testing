//! Bounded synthetic engineering benchmark using the production contract.
use clap::Parser;
use neural_preset_optimizer::{
    auditory::{
        assr_analysis::signal_hash, AuditoryDecimationRevision, CochlearChannelInput,
        GammatoneFilterbank,
    },
    brain_type::BrainType,
    input_drive::{self, InputDriveRevision},
    level_calibration::{calibrated_band_rms, LevelCalibrationProfile},
    neural::candidate_dynamics::{self as wc, CandidateDynamicsConfig},
    reproducibility::{Hemisphere, SeedPanel, SeedPolicy},
};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::{
    fs,
    path::{Path, PathBuf},
    time::Instant,
};
#[derive(Parser)]
struct Args {
    #[arg(long)]
    protocol: PathBuf,
    #[arg(long)]
    audio: PathBuf,
    #[arg(long)]
    output_dir: PathBuf,
}
fn hash(bytes: &[u8]) -> String {
    format!("{:x}", Sha256::digest(bytes))
}
fn trace(dir: &Path, name: &str, values: &[f64]) -> Result<Value, Box<dyn std::error::Error>> {
    let bytes: Vec<_> = values.iter().flat_map(|x| x.to_le_bytes()).collect();
    fs::write(dir.join(name), &bytes)?;
    Ok(
        json!({"file":name,"samples":values.len(),"sha256":hash(&bytes),"blake3":signal_hash(values)}),
    )
}
fn conditions() -> Vec<Value> {
    let mut rows =
        vec![json!({"id":"c000","carrier":"silence","level_db":null,"rate_hz":0,"depth":0.})];
    for carrier in ["tone", "white", "pink"] {
        for level in [40, 60, 80] {
            for (rate, depth) in [(0, 0.), (40, 0.25), (40, 1.), (80, 0.25), (80, 1.)] {
                rows.push(json!({"id":format!("c{:03}",rows.len()),"carrier":carrier,"level_db":level,"rate_hz":rate,"depth":depth}));
            }
        }
    }
    rows
}
fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args = Args::parse();
    let start = Instant::now();
    let protocol_bytes = fs::read(&args.protocol)?;
    let p: Value = serde_json::from_slice(&protocol_bytes)?;
    let manifest: Value = serde_json::from_slice(&fs::read(args.audio.join("manifest.json"))?)?;
    if p["conditions"] != json!(conditions())
        || p["run_seed"] != 2026092301_u64
        || p["ear_simulations_with_replay"] != 920
        || p["hard_limit"] != 1000
        || p["arousal"] != 0.5
        || p["seconds"] != 10
        || p["sample_rate_hz"] != 48000
        || p["window_seconds"] != json!([1, 9])
        || p["neural_parameter_fitting"] != false
        || p["input_normalization"] != false
        || p["new_human_EEG"] != false
        || p["promotion_allowed"] != false
        || p["reference_level_db"] != 80
        || p["replicas"] != json!(["clean", "r0", "r1", "r2", "r3"])
        || manifest["protocol_sha256"] != hash(&protocol_bytes)
    {
        return Err("unsupported protocol or budget".into());
    }
    let rows = manifest["audio"].as_array().ok_or("audio missing")?;
    if rows.len() != 46 {
        return Err("expected 46 audio conditions".into());
    }
    let mut profile = LevelCalibrationProfile::virtual_reference_v1();
    profile.id = "input-drive-contract-virtual80-flat".into();
    profile.reference_signal.left_level_db_spl = 80.;
    profile.reference_signal.right_level_db_spl = 80.;
    profile.validate()?;
    // Complete preflight of ALL conditions before any neural simulation.
    let mut prepared = Vec::new();
    for (row, condition) in rows.iter().zip(conditions()) {
        if row["condition"] != condition {
            return Err("condition order/identity changed".into());
        }
        let name = format!("{}.f32", condition["id"].as_str().unwrap());
        if row["file"] != name {
            return Err("unexpected audio path".into());
        }
        let bytes = fs::read(args.audio.join(name))?;
        if hash(&bytes) != row["sha256"] || bytes.len() != 480000 * 4 {
            return Err("audio hash/length mismatch".into());
        }
        let audio: Vec<f32> = bytes
            .chunks_exact(4)
            .map(|b| f32::from_le_bytes(b.try_into().unwrap()))
            .collect();
        if audio.iter().any(|x| !x.is_finite() || x.abs() >= 1.) {
            return Err("nonfinite/clipped audio".into());
        }
        let level =
            profile.level_from_rms(calibrated_band_rms(&audio, 48000, &profile, true)?, true);
        if condition["carrier"] == "silence" {
            if audio.iter().any(|x| *x != 0.) || level.is_some() {
                return Err("silence changed".into());
            }
        } else if level.is_none_or(|v| (v - condition["level_db"].as_f64().unwrap()).abs() > 0.1) {
            return Err("virtual level outside 0.1 dB; do not auto-attenuate".into());
        }
        let bank = GammatoneFilterbank::new(48000.)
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
        input_drive::validate_channels(&channels, 1000.)?;
        prepared.push((condition, channels, level));
    }
    fs::create_dir(&args.output_dir)?;
    let mut records = Vec::new();
    for (condition, channels, level) in prepared {
        let id = condition["id"].as_str().unwrap();
        let pooled = wc::pool_channels(&channels);
        let flat: Vec<_> = channels.envelopes.iter().flatten().copied().collect();
        let channel_trace = trace(&args.output_dir, &format!("{id}_channels.f64"), &flat)?;
        let input = trace(&args.output_dir, &format!("{id}_input.f64"), &pooled)?;
        let mut runs = Vec::new();
        for replica in 0..5 {
            let cfg = CandidateDynamicsConfig {
                noise_std: if replica == 0 { 0. } else { 0.015 },
                ..Default::default()
            };
            let snapshot = cfg.snapshot(BrainType::Normal);
            let seeds = SeedPolicy::domain_separated(2026092301, SeedPanel::Direct, replica)
                .evaluation_plan()
                .unwrap();
            let (response, diagnostics) = input_drive::simulate(
                &channels,
                &channels,
                &snapshot,
                0.5,
                seeds,
                0.,
                1000.,
                InputDriveRevision::FixedPressureMeanV1,
            )?;
            let mut ears = Vec::new();
            for (ear, hemi, result) in [
                ("left", Hemisphere::Left, &response.left),
                ("right", Hemisphere::Right, &response.right),
            ] {
                ears.push(json!({"ear":ear,"seed_hex":seeds.candidate_neural_seed(hemi).iter().map(|b|format!("{b:02x}")).collect::<String>(),
                    "response":trace(&args.output_dir,&format!("{id}_{replica}_{ear}_response.f64"),&result.response)?,
                    "excitation":trace(&args.output_dir,&format!("{id}_{replica}_{ear}_excitation.f64"),&result.excitation)?,
                    "inhibition":trace(&args.output_dir,&format!("{id}_{replica}_{ear}_inhibition.f64"),&result.inhibition)?,
                    "solver_input_blake3":result.input_blake3}));
            }
            runs.push(json!({"replica":replica,"candidate_snapshot":snapshot,"diagnostics":diagnostics,"ears":ears}));
        }
        records.push(json!({"condition":condition,"virtual_level_db":level,"channels":channel_trace,"input":input,"runs":runs}));
    }
    let result = json!({"protocol_sha256":hash(&protocol_bytes),"ear_simulations":460,"level_profile":profile,
        "input_drive_contract":InputDriveRevision::FixedPressureMeanV1.snapshot(),"conditions":records,
        "source_sha256":{"bridge":hash(include_bytes!("p12_input_drive_bridge.rs")),"contract":hash(include_bytes!("../input_drive.rs"))},
        "execution_seconds":start.elapsed().as_secs_f64()});
    fs::write(
        args.output_dir.join("manifest.json"),
        serde_json::to_vec_pretty(&result)?,
    )?;
    println!(
        "Completed 460 ear simulations in {:.2}s",
        start.elapsed().as_secs_f64()
    );
    Ok(())
}
