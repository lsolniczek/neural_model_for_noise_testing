//! Offline, budgeted input-gain experiment. No production parameter changes.
use clap::Parser;
use neural_preset_optimizer::{
    auditory::{
        assr_analysis::signal_hash, AuditoryDecimationRevision, CochlearChannelInput,
        GammatoneFilterbank,
    },
    brain_type::BrainType,
    input_drive::{self, InputDriveRevision},
    level_calibration::{calibrated_band_rms, LevelCalibrationProfile},
    neural::candidate_dynamics::{self as wc, CandidateDynamicsConfig, CandidateEarResponse},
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
    #[arg(long)]
    phase: String,
    #[arg(long)]
    ledger: PathBuf,
    #[arg(long)]
    ticket: String,
}
fn hash(bytes: &[u8]) -> String {
    format!("{:x}", Sha256::digest(bytes))
}
fn expected_count(phase: &str) -> Result<usize, String> {
    match phase {
        "clean" => Ok(81),
        "ou" => Ok(162),
        "offsets" => Ok(162),
        "long" => Ok(27),
        "compat" => Ok(2),
        _ => Err("unknown phase".into()),
    }
}
fn conditions(phase: &str) -> Vec<Value> {
    let offsets = if phase == "offsets" {
        vec![-3, 3]
    } else {
        vec![0]
    };
    let levels = if phase == "long" {
        vec![40, 60, 80]
    } else {
        (40..=80).step_by(5).collect()
    };
    let mut rows = Vec::new();
    for offset in offsets {
        for &level in &levels {
            let id = if phase == "long" {
                format!("l{level}")
            } else if phase == "offsets" {
                format!("o{offset}_{level}")
            } else {
                format!("s{level}")
            };
            rows.push(json!({"id":id,"level_db":level,"offset_db":offset,
            "seconds":if phase=="long" {20.48} else {10.24}}));
        }
    }
    rows
}
fn trace(dir: &Path, name: &str, x: &[f64]) -> Result<Value, Box<dyn std::error::Error>> {
    let bytes: Vec<_> = x.iter().flat_map(|v| v.to_le_bytes()).collect();
    fs::write(dir.join(name), &bytes)?;
    Ok(json!({"file":name,"samples":x.len(),"sha256":hash(&bytes),"blake3":signal_hash(x)}))
}
fn response(
    dir: &Path,
    name: &str,
    r: &CandidateEarResponse,
) -> Result<Value, Box<dyn std::error::Error>> {
    Ok(json!({"solver_input_blake3":r.input_blake3,
        "response":trace(dir,&format!("{name}_response.f64"),&r.response)?,
        "excitation":trace(dir,&format!("{name}_excitation.f64"),&r.excitation)?,
        "inhibition":trace(dir,&format!("{name}_inhibition.f64"),&r.inhibition)?}))
}
fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args = Args::parse();
    let start = Instant::now();
    let expected = expected_count(&args.phase)?;
    let bytes = fs::read(&args.protocol)?;
    let p: Value = serde_json::from_slice(&bytes)?;
    let protocol_hash = hash(&bytes);
    let gains: Vec<f64> = (-4..=4).map(|k| 4. * 2_f64.powf(k as f64 / 2.)).collect();
    if p["revision"] != "p12_level_growth_preflight_v1"
        || p["gains"] != json!(gains)
        || p["sample_rate_hz"] != 48000
        || p["model_sample_rate_hz"] != 1000
        || p["modulation_hz"] != 39.0625
        || p["carrier_hz"] != 1000
        || p["depth"] != 1.
        || p["run_seed"] != 2026092302_u64
        || p["arousal"] != 0.5
        || p["hard_limit"] != 1000
        || p["grid_trajectories_with_replay"] != 864
        || p["compatibility_extra_trajectories"] != 2
        || p["physical_calibration"] != false
        || p["new_human_eeg"] != false
        || p["promotion_allowed"] != false
    {
        return Err("unsupported protocol".into());
    }
    if args.output_dir.exists() {
        return Err("refusing existing output".into());
    }
    let ledger: Value = serde_json::from_slice(&fs::read(&args.ledger)?)?;
    let entries = ledger["reservations"]
        .as_array()
        .ok_or("missing reservations")?;
    let total = entries
        .iter()
        .map(|e| e["trajectories"].as_u64().ok_or("invalid reservation"))
        .collect::<Result<Vec<_>, _>>()?
        .iter()
        .sum::<u64>();
    if total > 1000 || ledger["hard_limit"] != 1000 || ledger["protocol_sha256"] != protocol_hash {
        return Err("budget or protocol mismatch".into());
    }
    let matching: Vec<_> = entries
        .iter()
        .filter(|e| e["ticket"] == args.ticket)
        .collect();
    if matching.len() != 1
        || matching[0]["phase"] != args.phase
        || matching[0]["trajectories"] != expected
        || matching[0]["output"] != args.output_dir.to_string_lossy().as_ref()
        || !args.ticket.starts_with('t')
        || !args.ticket[1..].chars().all(|x| x.is_ascii_digit())
    {
        return Err("invalid execution ticket".into());
    }
    // Atomic, permanent claim: a killed/failed invocation cannot reuse its budget.
    let _claim = fs::OpenOptions::new().write(true).create_new(true).open(
        args.ledger
            .parent()
            .ok_or("ledger directory")?
            .join(format!("{}.started", args.ticket)),
    )?;
    let manifest: Value = serde_json::from_slice(&fs::read(args.audio.join("manifest.json"))?)?;
    if manifest["protocol_sha256"] != protocol_hash {
        return Err("audio protocol mismatch".into());
    }
    let rows = manifest["audio"]
        .as_array()
        .ok_or("audio manifest missing")?;
    let wanted = conditions(&args.phase);
    if rows.len() != wanted.len() {
        return Err("audio condition count".into());
    }
    let mut profile = LevelCalibrationProfile::virtual_reference_v1();
    profile.id = "level-growth-virtual80-flat".into();
    profile.reference_signal.left_level_db_spl = 80.;
    profile.reference_signal.right_level_db_spl = 80.;
    profile.validate()?;
    let mut prepared = Vec::new();
    for (row, condition) in rows.iter().zip(wanted) {
        if row["condition"] != condition {
            return Err("audio condition identity/order".into());
        }
        let id = condition["id"].as_str().ok_or("id")?;
        let file = format!("{id}.f32");
        if row["file"] != file {
            return Err("unexpected audio path".into());
        }
        let b = fs::read(args.audio.join(file))?;
        let n = if args.phase == "long" { 983040 } else { 491520 };
        if b.len() != n * 4 || hash(&b) != row["sha256"] {
            return Err("audio hash or duration mismatch".into());
        }
        if args.phase == "compat" && condition["level_db"] != 60 {
            continue;
        }
        let audio: Vec<f32> = b
            .chunks_exact(4)
            .map(|v| f32::from_le_bytes(v.try_into().unwrap()))
            .collect();
        if audio.iter().any(|v| !v.is_finite() || v.abs() >= 1.) {
            return Err("clipped/nonfinite audio".into());
        }
        let level = profile
            .level_from_rms(calibrated_band_rms(&audio, 48000, &profile, true)?, true)
            .ok_or("silent stimulus")?;
        let target =
            condition["level_db"].as_f64().unwrap() + condition["offset_db"].as_f64().unwrap();
        if (level - target).abs() > 0.1 {
            return Err("virtual level outside 0.1 dB".into());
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
        if channels.envelopes[0].len() != n / 48 {
            return Err("frontend length mismatch".into());
        }
        prepared.push((condition, channels, level));
    }
    fs::create_dir(&args.output_dir)?;
    let mut records = Vec::new();
    let mut count = 0;
    for (condition, channels, level) in prepared {
        let id = condition["id"].as_str().unwrap();
        let input = wc::pool_channels(&channels);
        let flat: Vec<_> = channels.envelopes.iter().flatten().copied().collect();
        let channels_trace = trace(&args.output_dir, &format!("{id}_channels.f64"), &flat)?;
        let input_trace = trace(&args.output_dir, &format!("{id}_input.f64"), &input)?;
        let mut runs = Vec::new();
        let replicas = if args.phase == "ou" {
            vec![1, 2]
        } else {
            vec![0]
        };
        for replica in replicas {
            let cfg = CandidateDynamicsConfig {
                noise_std: if replica == 0 { 0. } else { 0.015 },
                ..Default::default()
            };
            let base = cfg.snapshot(BrainType::Normal);
            let seeds = SeedPolicy::domain_separated(2026092302, SeedPanel::Direct, replica)
                .evaluation_plan()
                .unwrap();
            if args.phase == "compat" {
                let (bilateral, _) = input_drive::simulate(
                    &channels,
                    &channels,
                    &base,
                    0.5,
                    seeds,
                    0.,
                    1000.,
                    InputDriveRevision::FixedPressureMeanV1,
                )?;
                count += 2;
                for (ear, hemi, rr) in [
                    ("left", Hemisphere::Left, &bilateral.left),
                    ("right", Hemisphere::Right, &bilateral.right),
                ] {
                    let seed = seeds.candidate_neural_seed(hemi);
                    runs.push(json!({"gain_index":4,"gain":4.,"replica":replica,"ear":ear,
                        "seed_hex":seed.iter().map(|b|format!("{b:02x}")).collect::<String>(),
                        "production_snapshot":base,"effective_parameters":base.parameters,
                        "traces":response(&args.output_dir,&format!("{id}_{ear}"),rr)?}));
                }
            } else {
                for (index, gain) in gains.iter().enumerate() {
                    let mut parameters = base.parameters.clone();
                    parameters.input_gain = *gain;
                    let seed = seeds.candidate_neural_seed(Hemisphere::Left);
                    if count >= expected {
                        return Err("trajectory allocation exhausted".into());
                    }
                    count += 1;
                    let rr = wc::simulate_ear(&input, &parameters, 0.5, &cfg, seed)?;
                    runs.push(
                        json!({"gain_index":index,"gain":gain,"replica":replica,"ear":"left",
                    "seed_hex":seed.iter().map(|b|format!("{b:02x}")).collect::<String>(),
                    "production_snapshot":base,"effective_parameters":parameters,
                    "traces":response(&args.output_dir,&format!("{id}_g{index}_r{replica}"),&rr)?}),
                    );
                }
            }
        }
        records.push(json!({"condition":condition,"virtual_level_db":level,"channels":channels_trace,"input":input_trace,"runs":runs}));
    }
    if count != expected {
        return Err("incomplete trajectory panel".into());
    }
    fs::write(
        args.output_dir.join("manifest.json"),
        serde_json::to_vec_pretty(&json!({
            "protocol_sha256":protocol_hash,"phase":args.phase,"ear_simulations":count,
            "level_profile":profile,"input_drive_contract":InputDriveRevision::FixedPressureMeanV1.snapshot(),
            "conditions":records,"source_sha256":{"bridge":hash(include_bytes!("p12_level_growth_bridge.rs")),
                "kernel":hash(include_bytes!("../neural/candidate_dynamics.rs")),"contract":hash(include_bytes!("../input_drive.rs"))},
            "execution_seconds":start.elapsed().as_secs_f64(),"offline_parameters_only":true
        }))?,
    )?;
    println!(
        "{}: completed {} ear trajectories in {:.2}s",
        args.phase,
        count,
        start.elapsed().as_secs_f64()
    );
    Ok(())
}
