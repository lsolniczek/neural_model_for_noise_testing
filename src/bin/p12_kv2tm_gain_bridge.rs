//! Offline gain screen on frozen KV2TM pooled inputs; no EEG or parameter fit.
use clap::Parser;
use neural_preset_optimizer::{
    brain_type::BrainType,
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
    source: PathBuf,
    #[arg(long)]
    output_dir: PathBuf,
    #[arg(long)]
    ledger: PathBuf,
    #[arg(long)]
    ticket: String,
}
fn hash(bytes: &[u8]) -> String {
    format!("{:x}", Sha256::digest(bytes))
}
fn trace(dir: &Path, name: &str, x: &[f64]) -> Result<Value, Box<dyn std::error::Error>> {
    let bytes: Vec<_> = x.iter().flat_map(|v| v.to_le_bytes()).collect();
    fs::write(dir.join(name), &bytes)?;
    Ok(json!({"file":name,"samples":x.len(),"sha256":hash(&bytes)}))
}
fn conditions() -> Vec<Value> {
    let mut rows = Vec::new();
    for level in [77., 80., 83.] {
        let mut index = 0;
        for rate in [35., 40.] {
            for depth in [0.0625, 0.125, 0.25, 0.5, 1.] {
                rows.push(json!({"id":format!("l{level:.0}_c{index:02}"),"condition_id":format!("c{index:02}"),
                "level_db":level,"rate_hz":rate,"depth":depth,"control":false}));
                index += 1;
            }
        }
        rows.push(json!({"id":format!("l{level:.0}_c10"),"condition_id":"c10","level_db":level,"rate_hz":0.,"depth":0.,"control":true}));
    }
    rows
}
fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args = Args::parse();
    let started = Instant::now();
    let bytes = fs::read(&args.protocol)?;
    let p: Value = serde_json::from_slice(&bytes)?;
    let phash = hash(&bytes);
    let gains: Vec<_> = (-4..=4).map(|k| 4. * 2_f64.powf(k as f64 / 2.)).collect();
    if p["revision"] != "p12_kv2tm_gain_screen_v1"
        || p["gains"] != json!(gains)
        || p["conditions"] != json!(conditions())
        || p["sample_rate_hz"] != 1000
        || p["samples"] != 14000
        || p["noise_std"] != 0.
        || p["arousal"] != 0.5
        || p["run_seed"] != 2026092304_u64
        || p["trajectories_per_execution"] != 297
        || p["planned_trajectories"] != 594
        || p["hard_limit"] != 1000
        || p["new_eeg"] != false
        || p["promotion_allowed"] != false
        || p["fit_to_humans"] != false
    {
        return Err("unsupported protocol".into());
    }
    if args.output_dir.exists() {
        return Err("refusing existing output".into());
    }
    let ledger: Value = serde_json::from_slice(&fs::read(&args.ledger)?)?;
    let reservations = ledger["reservations"]
        .as_array()
        .ok_or("missing reservations")?;
    let mut total = 0_u64;
    for item in reservations {
        let n = item["trajectories"]
            .as_u64()
            .ok_or("invalid reserved count")?;
        if n == 0 {
            return Err("empty reservation".into());
        }
        total = total.checked_add(n).ok_or("reservation overflow")?;
    }
    if total > 1000 || ledger["hard_limit"] != 1000 || ledger["protocol_sha256"] != phash {
        return Err("budget or protocol mismatch".into());
    }
    let ticket: Vec<_> = reservations
        .iter()
        .filter(|v| v["ticket"] == args.ticket)
        .collect();
    if ticket.len() != 1
        || ticket[0]["trajectories"] != 297
        || ticket[0]["output"] != args.output_dir.to_string_lossy().as_ref()
        || !args.ticket.starts_with('t')
        || args.ticket.len() < 2
        || !args.ticket[1..].chars().all(|v| v.is_ascii_digit())
    {
        return Err("invalid execution ticket".into());
    }
    let source_bytes = fs::read(args.source.join("manifest.json"))?;
    let source_hash = hash(&source_bytes);
    if ledger["source_manifest_sha256"] != source_hash {
        return Err("source manifest identity".into());
    }
    let source: Value = serde_json::from_slice(&source_bytes)?;
    if source["protocol_sha256"] != phash
        || source["upstream_model_sha256"] != p["upstream_model_sha256"]
    {
        return Err("source protocol mismatch".into());
    }
    let rows = source["conditions"]
        .as_array()
        .ok_or("missing source conditions")?;
    if rows.len() != 33 {
        return Err("expected 33 inputs".into());
    }
    // Validate every input before claiming a ticket or simulating any neuron.
    let mut prepared = Vec::new();
    for (row, condition) in rows.iter().zip(conditions()) {
        let id = condition["id"].as_str().unwrap();
        let name = format!("{id}.f64");
        if row["condition"] != condition
            || row["input"]["file"] != name
            || row["input"]["samples"] != 14000
        {
            return Err("source condition/path/size".into());
        }
        let b = fs::read(args.source.join(name))?;
        if b.len() != 14000 * 8 || hash(&b) != row["input"]["sha256"] {
            return Err("source input hash mismatch".into());
        }
        let x: Vec<_> = b
            .chunks_exact(8)
            .map(|v| f64::from_le_bytes(v.try_into().unwrap()))
            .collect();
        if x.iter().any(|v| !v.is_finite() || *v < 0. || *v > 4.) {
            return Err("invalid pooled input".into());
        }
        prepared.push((condition, x, row["input"]["sha256"].clone()));
    }
    let _claim = fs::OpenOptions::new().write(true).create_new(true).open(
        args.ledger
            .parent()
            .ok_or("ledger parent")?
            .join(format!("{}.started", args.ticket)),
    )?;
    fs::create_dir(&args.output_dir)?;
    let config = CandidateDynamicsConfig {
        noise_std: 0.,
        ..Default::default()
    };
    let snapshot = config.snapshot(BrainType::Normal);
    let seed = SeedPolicy::domain_separated(2026092304, SeedPanel::Direct, 0)
        .evaluation_plan()
        .unwrap()
        .candidate_neural_seed(Hemisphere::Left);
    let mut records = Vec::new();
    let mut count = 0;
    for (condition, input, input_sha) in prepared {
        let id = condition["id"].as_str().unwrap();
        let mut runs = Vec::new();
        for (i, gain) in gains.iter().enumerate() {
            let mut parameters = snapshot.parameters.clone();
            parameters.input_gain = *gain;
            if count >= 297 {
                return Err("trajectory allocation exhausted".into());
            }
            count += 1;
            let r = wc::simulate_ear(&input, &parameters, 0.5, &config, seed)?;
            runs.push(json!({"gain_index":i,"gain":gain,"effective_parameters":parameters,"solver_input_blake3":r.input_blake3,
                "response":trace(&args.output_dir,&format!("{id}_g{i}_response.f64"),&r.response)?,
                "excitation":trace(&args.output_dir,&format!("{id}_g{i}_excitation.f64"),&r.excitation)?,
                "inhibition":trace(&args.output_dir,&format!("{id}_g{i}_inhibition.f64"),&r.inhibition)?}));
        }
        records.push(json!({"condition":condition,"input_sha256":input_sha,"runs":runs}));
    }
    if count != 297 {
        return Err("incomplete grid".into());
    }
    fs::write(
        args.output_dir.join("manifest.json"),
        serde_json::to_vec_pretty(&json!({
            "protocol_sha256":phash,"source_manifest_sha256":source_hash,"ear_simulations":count,
            "production_snapshot":snapshot,"offline_parameters_only":true,
            "seed_hex":seed.iter().map(|b|format!("{b:02x}")).collect::<String>(),
            "conditions":records,"execution_seconds":started.elapsed().as_secs_f64(),
            "source_sha256":{"bridge":hash(include_bytes!("p12_kv2tm_gain_bridge.rs")),
                "kernel":hash(include_bytes!("../neural/candidate_dynamics.rs"))}
        }))?,
    )?;
    println!(
        "Completed {count} ear trajectories in {:.2}s",
        started.elapsed().as_secs_f64()
    );
    Ok(())
}
