//! Virtual calibration sensitivity only. Original audio, fixed neural parameters.
use clap::Parser;
use neural_preset_optimizer::{
    auditory::{AuditoryDecimationRevision, CochlearChannelInput, GammatoneFilterbank},
    brain_type::BrainType,
    level_calibration::{calibrated_band_rms, FrequencyResponsePoint, LevelCalibrationProfile},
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

const REVISION: &str = "p12_lenaig_calibration_sensitivity_v1";
const CARRIERS: [&str; 4] = ["brownnoise", "catspurring", "cicadas", "sinusoid"];
const RECEIPTS: &[u8] =
    include_bytes!("../../benchmarks/p12/lenaig_audio_qualification_v1/source_receipts.json");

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

fn simulation() -> Value {
    json!({"carriers":CARRIERS,"seconds":10.0,"audio_sample_rate_hz":48000,
        "model_sample_rate_hz":1000,"noise_std":0.015,"noisy_replicas_per_phase":4,
        "phases":["development","confirmation"],"ears":["left","right"],"audio_count":8,
        "profile_count":9,"ear_simulations":648,"with_replay":1296,"hard_limit":1500,"run_seed":2026092206_u64})
}

fn profiles() -> Value {
    let mut result = Vec::new();
    for level in [50., 60., 70.] {
        for (shape, offsets) in [
            ("flat", [0., 0., 0.]),
            ("bass", [6., 0., -6.]),
            ("treble", [-6., 0., 6.]),
        ] {
            result.push(json!({"id":format!("g{level:.0}_{shape}"),"reference_level_db":level,"shape":shape,"offsets_db":offsets}));
        }
    }
    json!(result)
}

fn profile(spec: &Value) -> LevelCalibrationProfile {
    let mut p = LevelCalibrationProfile::virtual_reference_v1();
    p.id = format!("lenaig-stress-{}", spec["id"].as_str().unwrap());
    p.reference_signal.left_level_db_spl = spec["reference_level_db"].as_f64().unwrap();
    p.reference_signal.right_level_db_spl = p.reference_signal.left_level_db_spl;
    p.frequency_response = [50., 1000., 8000.]
        .iter()
        .enumerate()
        .map(|(i, f)| {
            let offset = spec["offsets_db"][i].as_f64().unwrap();
            FrequencyResponsePoint {
                frequency_hz: *f,
                left_offset_db: offset,
                right_offset_db: offset,
            }
        })
        .collect();
    p
}

fn validate(p: &Value, a: &Value, phash: &str) -> Result<(), String> {
    if p["revision"] != REVISION
        || p["simulation"] != simulation()
        || p["profiles"] != profiles()
        || p["reference_profile"] != "g60_flat"
        || p["input_normalization"] != false
        || p["measured_calibration_available"] != false
        || p["physical_SPL"] != Value::Null
        || p["new_human_EEG_analysis_allowed"] != false
        || p["promotion_allowed"] != false
        || p["neural_parameter_fitting"] != false
        || p["source_receipts_sha256"] != hash(RECEIPTS)
        || a["revision"] != REVISION
        || a["protocol_sha256"] != phash
    {
        return Err("Unsupported bounded protocol, calibration scope or source identity".into());
    }
    let rows = a["audio"].as_array().ok_or("Missing audio")?;
    if rows.len() != 8 {
        return Err("Exactly eight original ear waveforms required".into());
    }
    let receipts: Value = serde_json::from_slice(RECEIPTS).map_err(|e| e.to_string())?;
    for (i, row) in rows.iter().enumerate() {
        let name = format!("stimulus_{}.wav", CARRIERS[i / 2]);
        let receipt = receipts
            .as_array()
            .unwrap()
            .iter()
            .find(|r| r["file"] == name)
            .unwrap();
        if row["audio_id"] != format!("a{i}")
            || row["carrier"] != CARRIERS[i / 2]
            || row["ear"] != if i % 2 == 0 { "left" } else { "right" }
            || row["source_file"] != name
            || row["source_sha256"] != receipt["sha256"]
            || row["file"] != format!("a{i}.f32")
            || row["samples"] != 480000
        {
            return Err("Incomplete, reordered or unsupported original audio grid".into());
        }
    }
    Ok(())
}

fn seed(row: &Value, phase: &str, replica: u64) -> [u8; 32] {
    // Profile intentionally omitted: common random numbers across calibration scenarios.
    let address = json!([2026092206_u64, row["carrier"], row["ear"], phase]).to_string();
    let digest = blake3::derive_key(
        "nmm.p12.lenaig_calibration_sensitivity_v1.condition",
        address.as_bytes(),
    );
    let root = u64::from_le_bytes(digest[..8].try_into().unwrap());
    let panel = if phase == "development" {
        SeedPanel::BenchmarkDevelopment
    } else {
        SeedPanel::BenchmarkConfirmation
    };
    SeedTreeV1::new(root)
        .evaluation(panel, replica)
        .candidate_neural_seed(if row["ear"] == "left" {
            Hemisphere::Left
        } else {
            Hemisphere::Right
        })
}

fn read_audio(base: &Path, row: &Value) -> Result<Vec<f32>, Box<dyn std::error::Error>> {
    let name = row["file"].as_str().ok_or("Missing audio filename")?;
    if Path::new(name).components().count() != 1 || name.contains('/') || name.contains('\\') {
        return Err("Unsafe audio path".into());
    }
    let path = base.join(name).canonicalize()?;
    if !path.starts_with(base.canonicalize()?) {
        return Err("Audio outside cache".into());
    }
    let data = fs::read(path)?;
    if data.len() != 480000 * 4 || row["sha256"] != hash(&data) {
        return Err("Audio size or checksum changed".into());
    }
    let x: Vec<f32> = data
        .chunks_exact(4)
        .map(|b| f32::from_le_bytes(b.try_into().unwrap()))
        .collect();
    if x.iter().any(|v| !v.is_finite() || *v < -1. || *v >= 1.) {
        return Err("Invalid PCM amplitude".into());
    }
    Ok(x)
}

fn trace(dir: &Path, name: &str, x: &[f64]) -> Result<Value, Box<dyn std::error::Error>> {
    if x.len() != 10000 || x.iter().any(|v| !v.is_finite()) {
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
    let audios: Vec<Vec<f32>> = a["audio"]
        .as_array()
        .unwrap()
        .iter()
        .map(|r| read_audio(&args.audio, r))
        .collect::<Result<_, _>>()?;
    fs::create_dir(&args.output_dir)?;
    let config = CandidateDynamicsConfig::default();
    let clean_config = CandidateDynamicsConfig {
        noise_std: 0.,
        ..config.clone()
    };
    let snapshot = config.snapshot(BrainType::Normal);
    let mut records = Vec::new();
    for (pi, spec) in p["profiles"].as_array().unwrap().iter().enumerate() {
        let profile = profile(spec);
        profile.validate()?;
        eprintln!(
            "Simulating profile {}: eight ear inputs, 72 neural responses",
            spec["id"]
        );
        for (ai, row) in a["audio"].as_array().unwrap().iter().enumerate() {
            let id = format!("c{:03}", pi * 8 + ai);
            let left = row["ear"] == "left";
            let bank = GammatoneFilterbank::new(48000.)
                .process_to_calibrated_band_groups_with_channels_revision(
                    &audios[ai],
                    &profile,
                    left,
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
                seed(row, "development", 4),
            )?;
            let mut record = row.clone();
            record["condition_id"] = json!(id);
            record["profile_id"] = spec["id"].clone();
            record["level_profile"] = serde_json::to_value(&profile)?;
            record["audio_sha256"] = row["sha256"].clone();
            record["input"] = trace(&args.output_dir, &format!("{id}_input.f64"), &input)?;
            record["input_peak"] = json!(input.iter().map(|v| v.abs()).fold(0., f64::max));
            record["drive_limit_exceeded_samples"] =
                json!(input.iter().filter(|v| v.abs() > 4.).count());
            record["virtual_level_db_50_8000"] = json!(profile.level_from_rms(
                calibrated_band_rms(&audios[ai], 48000, &profile, left)?,
                left
            ));
            record["candidate_zero_noise"] = trace(
                &args.output_dir,
                &format!("{id}_clean.f64"),
                &clean.response,
            )?;
            let mut noisy = Vec::new();
            for phase in ["development", "confirmation"] {
                for replica in 0..4 {
                    let s = seed(row, phase, replica);
                    let response = wc::simulate_ear(&input, &snapshot.parameters, 0.5, &config, s)?;
                    noisy.push(json!({"phase":phase,"replica":replica,
                        "seed_hex":s.iter().map(|b| format!("{b:02x}")).collect::<String>(),
                        "trace":trace(&args.output_dir,&format!("{id}_{phase}_r{replica}.f64"),&response.response)?}));
                }
            }
            record["candidate_noisy"] = json!(noisy);
            records.push(record);
        }
    }
    let manifest = json!({"revision":REVISION,"protocol_sha256":hash(&bytes),"simulation":p["simulation"],
        "candidate_snapshot":snapshot,"physical_SPL":null,"measured_calibration_available":false,
        "arousal":0.5,"ear_simulations":648,"conditions":records,"execution_seconds":start.elapsed().as_secs_f64(),
        "source_sha256":{
            "bridge":hash(include_bytes!("p12_lenaig_sensitivity_bridge.rs")),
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
    fn seeds_paired_across_profiles_separate_ears_phases_and_replicas() {
        let a = json!({"carrier":"sinusoid","ear":"left","profile_id":"g60_flat"});
        let reference = seed(&a, "development", 0);
        let mut b = a.clone();
        b["profile_id"] = json!("g70_bass");
        assert_eq!(seed(&b, "development", 0), reference);
        assert_ne!(seed(&a, "confirmation", 0), reference);
        assert_ne!(seed(&a, "development", 1), reference);
        for (k, v) in [("ear", "right"), ("carrier", "brownnoise")] {
            let mut b = a.clone();
            b[k] = json!(v);
            assert_ne!(seed(&b, "development", 0), reference);
        }
    }
    #[test]
    fn calibration_changes_only_declared_gain_and_response() {
        let specs = profiles();
        let low = profile(&specs[0]);
        let middle = profile(&specs[3]);
        for left in [true, false] {
            assert!(
                (20. * (middle.model_drive_gain(1000., left).unwrap()
                    / low.model_drive_gain(1000., left).unwrap())
                .log10()
                    - 10.)
                    .abs()
                    < 1e-12
            );
        }
        let bass = profile(&specs[4]);
        assert_eq!(bass.response_offset_db(50., true).unwrap(), 6.);
        assert_eq!(bass.response_offset_db(8000., false).unwrap(), -6.);
        assert_eq!(bass.response_offset_db(1000., true).unwrap(), 0.);
        assert_eq!(
            bass.reference_signal.left_level_db_spl,
            bass.reference_signal.right_level_db_spl
        );
        assert!(bass.measurement.is_none());
        assert_eq!(bass.kind, low.kind);
        assert!(bass.validate().is_ok());
    }
    #[test]
    fn rejects_unbounded_protocol_and_false_physical_claim() {
        let mut p = json!({"revision":REVISION,"simulation":simulation(),"profiles":profiles(),
            "reference_profile":"g60_flat","input_normalization":false,"measured_calibration_available":false,
            "physical_SPL":null,"new_human_EEG_analysis_allowed":false,"promotion_allowed":false,
            "neural_parameter_fitting":false,"source_receipts_sha256":hash(RECEIPTS)});
        let receipts: Value = serde_json::from_slice(RECEIPTS).unwrap();
        let rows: Vec<Value> = (0..8).map(|i| {
            let name = format!("stimulus_{}.wav",CARRIERS[i/2]);
            let receipt = receipts.as_array().unwrap().iter().find(|r|r["file"]==name).unwrap();
            json!({"audio_id":format!("a{i}"),"carrier":CARRIERS[i/2],"ear":if i%2==0 {"left"} else {"right"},
                "source_file":name,"source_sha256":receipt["sha256"],"file":format!("a{i}.f32"),"samples":480000})
        }).collect();
        let a = json!({"revision":REVISION,"protocol_sha256":"test","audio":rows});
        assert!(validate(&p, &a, "test").is_ok());
        p["measured_calibration_available"] = json!(true);
        assert!(validate(&p, &a, "test").is_err());
        p["measured_calibration_available"] = json!(false);
        p["simulation"]["noisy_replicas_per_phase"] = json!(1000000);
        assert!(validate(&p, &a, "test").is_err());
    }
}
