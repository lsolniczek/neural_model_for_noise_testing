//! Frozen-parameter engineering screen. No human data or parameter search.
use clap::Parser;
use neural_preset_optimizer::{
    auditory::{AuditoryDecimationRevision, CochlearChannelInput, GammatoneFilterbank},
    brain_type::BrainType,
    level_calibration::LevelCalibrationProfile,
    neural::candidate_dynamics::{self as wc, CandidateDynamicsConfig},
    reproducibility::{Hemisphere, SeedPanel, SeedTreeV1},
};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::{
    fs,
    io::Write,
    path::{Path, PathBuf},
    time::Instant,
};

const REVISION: &str = "p12_rich_stimulus_screen_v1";
const RATES: [f64; 6] = [4., 8., 16., 24., 40., 64.];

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

fn expected_simulation() -> Value {
    json!({"rates_hz":RATES,"depths":[0.25,1.0],"carriers":["tone","white","pink"],
        "carrier_hz":500.0,"noise_band_hz":[200.0,6000.0],"seconds":15.0,
        "audio_sample_rate_hz":48000,"model_sample_rate_hz":1000,"fade_seconds":0.01,
        "rms_dbfs":-30.2,"noise_std":0.015,"noisy_replicas":4,"noise_realizations_per_phase":2,
        "phases":["development","confirmation"],"run_seed":2026092204_u64,"audio_count":130,
        "ear_simulations":650,"with_replay":1300,"hard_limit":1500})
}

fn validate(protocol: &Value, audio: &Value, protocol_hash: &str) -> Result<(), String> {
    if protocol["revision"] != REVISION
        || protocol["simulation"] != expected_simulation()
        || audio["revision"] != REVISION
        || audio["protocol_sha256"] != protocol_hash
    {
        return Err("Unsupported protocol, hash or simulation budget".into());
    }
    let rows = audio["conditions"].as_array().ok_or("Missing audio grid")?;
    if rows.len() != 130 {
        return Err("Expected exactly 130 inputs / 650 simulations".into());
    }
    let mut index = 0;
    for phase in ["development", "confirmation"] {
        for carrier in ["tone", "white", "pink"] {
            for realization in 0..if carrier == "tone" { 1 } else { 2 } {
                let conditions = RATES
                    .iter()
                    .flat_map(|r| [(*r, 0.25), (*r, 1.0)])
                    .chain(std::iter::once((0.0, 0.0)));
                for (rate, depth) in conditions {
                    let row = &rows[index];
                    if row["condition_id"] != format!("c{index:03}")
                        || row["phase"] != phase
                        || row["carrier"] != carrier
                        || row["realization"] != realization
                        || row["rate_hz"] != rate
                        || row["depth"] != depth
                        || row["control"] != (depth == 0.0)
                        || row["carrier_seed"].as_u64().is_none()
                    {
                        return Err("Incomplete, reordered or unsupported stimulus grid".into());
                    }
                    index += 1;
                }
            }
        }
    }
    Ok(())
}

fn seed(row: &Value, replica: u64) -> [u8; 32] {
    let address = json!([
        2026092204_u64,
        row["phase"],
        row["carrier"],
        row["realization"],
        row["rate_hz"],
        row["depth"]
    ])
    .to_string();
    let digest = blake3::derive_key(
        "nmm.p12.rich_stimulus_screen_v1.condition",
        address.as_bytes(),
    );
    let root = u64::from_le_bytes(digest[..8].try_into().unwrap());
    let panel = if row["phase"] == "development" {
        SeedPanel::BenchmarkDevelopment
    } else {
        SeedPanel::BenchmarkConfirmation
    };
    SeedTreeV1::new(root)
        .evaluation(panel, replica)
        .candidate_neural_seed(Hemisphere::Left)
}

fn read_audio(base: &Path, row: &Value) -> Result<Vec<f32>, Box<dyn std::error::Error>> {
    let name = row["file"].as_str().ok_or("Missing audio filename")?;
    if Path::new(name).components().count() != 1 || name.contains('/') || name.contains('\\') {
        return Err("Unsafe audio filename".into());
    }
    let path = base.join(name).canonicalize()?;
    if !path.starts_with(base.canonicalize()?) {
        return Err("Audio outside cache".into());
    }
    let data = fs::read(path)?;
    if data.len() != 720000 * 4 || row["samples"] != 720000 || row["sha256"] != hash(&data) {
        return Err("Audio size or hash mismatch".into());
    }
    let x: Vec<f32> = data
        .chunks_exact(4)
        .map(|v| f32::from_le_bytes(v.try_into().unwrap()))
        .collect();
    let rms = (x.iter().map(|v| (*v as f64).powi(2)).sum::<f64>() / x.len() as f64).sqrt();
    if x.iter().any(|v| !v.is_finite() || v.abs() >= 1.) || (20. * rms.log10() + 30.2).abs() > 1e-6
    {
        return Err("Invalid audio or RMS".into());
    }
    Ok(x)
}

fn trace(dir: &Path, name: &str, x: &[f64]) -> Result<Value, Box<dyn std::error::Error>> {
    if x.len() != 15000 || x.iter().any(|v| !v.is_finite()) {
        return Err("Invalid trace".into());
    }
    let data: Vec<u8> = x.iter().flat_map(|v| v.to_le_bytes()).collect();
    fs::OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(dir.join(name))?
        .write_all(&data)?;
    Ok(json!({"file":name,"samples":x.len(),"dtype":"float64_le","sha256":hash(&data)}))
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args = Args::parse();
    let start = Instant::now();
    let bytes = fs::read(&args.protocol)?;
    let p: Value = serde_json::from_slice(&bytes)?;
    let a: Value = serde_json::from_slice(&fs::read(args.audio.join("manifest.json"))?)?;
    validate(&p, &a, &hash(&bytes))?;
    // create_dir fails even for an existing empty directory: no silent resume or overwrite.
    fs::create_dir(&args.output_dir)?;
    let config = CandidateDynamicsConfig::default();
    let clean_config = CandidateDynamicsConfig {
        noise_std: 0.,
        ..config.clone()
    };
    let snapshot = config.snapshot(BrainType::Normal);
    let profile = LevelCalibrationProfile::virtual_reference_v1();
    let mut records = Vec::new();
    for row in a["conditions"].as_array().unwrap() {
        let id = row["condition_id"].as_str().unwrap();
        eprintln!("Simulating {id}: {} {} Hz", row["carrier"], row["rate_hz"]);
        let audio = read_audio(&args.audio, row)?;
        let bank = GammatoneFilterbank::new(48000.)
            .process_to_calibrated_band_groups_with_channels_revision(
                &audio,
                &profile,
                true,
                AuditoryDecimationRevision::LinearPhaseFirV1,
            )?;
        let input = wc::pool_channels(&CochlearChannelInput {
            center_frequencies_hz: bank.channel_center_frequencies_hz,
            envelopes: bank.channel_envelopes_decimated,
        });
        let clean = wc::simulate_ear(
            &input,
            &snapshot.parameters,
            0.5,
            &clean_config,
            seed(row, 4),
        )?;
        let mut record = row.clone();
        record["audio_sha256"] = row["sha256"].clone();
        record["input"] = trace(&args.output_dir, &format!("{id}_input.f64"), &input)?;
        record["candidate_zero_noise"] = trace(
            &args.output_dir,
            &format!("{id}_clean.f64"),
            &clean.response,
        )?;
        let mut noisy = Vec::new();
        for replica in 0..4 {
            let s = seed(row, replica);
            let response = wc::simulate_ear(&input, &snapshot.parameters, 0.5, &config, s)?;
            noisy.push(json!({"replica":replica,
                "seed_hex":s.iter().map(|b| format!("{b:02x}")).collect::<String>(),
                "trace":trace(&args.output_dir,&format!("{id}_r{replica}.f64"),&response.response)?}));
        }
        record["candidate_noisy"] = json!(noisy);
        records.push(record);
    }
    let manifest = json!({"revision":REVISION,"protocol_sha256":hash(&bytes),"simulation":p["simulation"],
        "candidate_snapshot":snapshot,"level_profile":profile,"physical_spl":null,"arousal":0.5,
        "ear_simulations":650,"conditions":records,"execution_seconds":start.elapsed().as_secs_f64(),
        "source_sha256":{
            "bridge":hash(include_bytes!("p12_rich_stimulus_bridge.rs")),
            "candidate":hash(include_bytes!("../neural/candidate_dynamics.rs")),
            "auditory":hash(include_bytes!("../auditory/mod.rs")),
            "gammatone":hash(include_bytes!("../auditory/gammatone.rs")),
            "decimation":hash(include_bytes!("../auditory/decimation.rs")),
            "calibration":hash(include_bytes!("../level_calibration.rs")),
            "reproducibility":hash(include_bytes!("../reproducibility.rs")),
            "brain_type":hash(include_bytes!("../brain_type.rs")),
            "cargo_lock":hash(include_bytes!("../../Cargo.lock"))}});
    fs::write(
        args.output_dir.join("manifest.json"),
        serde_json::to_string_pretty(&manifest)? + "\n",
    )?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn seeds_repeat_and_separate_every_address_component() {
        let a = json!({"phase":"development","carrier":"white","realization":0,"rate_hz":4.0,"depth":0.25});
        let reference = seed(&a, 0);
        assert_eq!(seed(&a, 0), reference);
        assert_ne!(seed(&a, 1), reference);
        for (k, v) in [
            ("phase", json!("confirmation")),
            ("carrier", json!("pink")),
            ("realization", json!(1)),
            ("rate_hz", json!(8.0)),
            ("depth", json!(1.0)),
        ] {
            let mut b = a.clone();
            b[k] = v;
            assert_ne!(seed(&b, 0), reference);
        }
    }
    #[test]
    fn rejects_incomplete_grids_and_unbounded_protocols() {
        let mut p = json!({"revision":REVISION,"simulation":expected_simulation()});
        let a = json!({"revision":REVISION,"protocol_sha256":"test","conditions":[]});
        assert!(validate(&p, &a, "test").unwrap_err().contains("130"));
        p["simulation"]["noisy_replicas"] = json!(1000000);
        assert!(validate(&p, &a, "test").unwrap_err().contains("budget"));
        assert!(validate(&p, &a, "wrong").is_err());
    }
}
