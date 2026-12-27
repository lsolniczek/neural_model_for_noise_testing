//! Fixed-parameter, bounded KV2TM reconstruction. No EEG or preset search.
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

fn seed(root: u64, level: f64, rate: f64, depth: f64, replica: usize, left: bool) -> [u8; 32] {
    let address: Vec<u8> = [root, level.to_bits(), rate.to_bits(), depth.to_bits()]
        .iter()
        .flat_map(|x| x.to_le_bytes())
        .collect();
    let digest = blake3::derive_key("nmm.p12.kv2tm_v1.condition", &address);
    let root = u64::from_le_bytes(digest[..8].try_into().unwrap());
    let panel = if replica < 10 {
        SeedPanel::BenchmarkDevelopment
    } else {
        SeedPanel::BenchmarkConfirmation
    };
    SeedTreeV1::new(root)
        .evaluation(panel, (replica % 10) as u64)
        .candidate_neural_seed(if left {
            Hemisphere::Left
        } else {
            Hemisphere::Right
        })
}

fn read_audio(base: &Path, row: &Value) -> Result<Vec<f32>, Box<dyn std::error::Error>> {
    let filename = row["file"].as_str().ok_or("missing audio file")?;
    if Path::new(filename).components().count() != 1
        || filename.contains('/')
        || filename.contains('\\')
    {
        return Err("unsafe audio filename".into());
    }
    let path = base.join(filename).canonicalize()?;
    if !path.starts_with(base.canonicalize()?) {
        return Err("audio outside cache".into());
    }
    let bytes = fs::read(path)?;
    if bytes.len() != 672000 * 4 || row["samples"] != 672000 || row["sha256"] != hash(&bytes) {
        return Err("audio size or hash mismatch".into());
    }
    let values: Vec<f32> = bytes
        .chunks_exact(4)
        .map(|x| f32::from_le_bytes(x.try_into().unwrap()))
        .collect();
    if values.iter().any(|x| !x.is_finite() || x.abs() >= 1.0) {
        return Err("invalid or clipped audio".into());
    }
    Ok(values)
}

fn trace(dir: &Path, name: &str, values: &[f64]) -> Result<Value, Box<dyn std::error::Error>> {
    if values.len() != 14000 || values.iter().any(|x| !x.is_finite()) {
        return Err("invalid trace".into());
    }
    let bytes: Vec<u8> = values.iter().flat_map(|x| x.to_le_bytes()).collect();
    fs::OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(dir.join(name))?
        .write_all(&bytes)?;
    Ok(json!({"file":name,"samples":values.len(),"dtype":"float64_le","sha256":hash(&bytes)}))
}

fn pooled(
    audio: &[f32],
    profile: &LevelCalibrationProfile,
    left: bool,
) -> Result<Vec<f64>, Box<dyn std::error::Error>> {
    let bank = GammatoneFilterbank::new(48000.0)
        .process_to_calibrated_band_groups_with_channels_revision(
            audio,
            profile,
            left,
            AuditoryDecimationRevision::LinearPhaseFirV1,
        )?;
    Ok(wc::pool_channels(&CochlearChannelInput {
        center_frequencies_hz: bank.channel_center_frequencies_hz,
        envelopes: bank.channel_envelopes_decimated,
    }))
}

fn validate_protocol(p: &Value) -> Result<u64, Box<dyn std::error::Error>> {
    let s = &p["simulation"];
    if p["revision"] != "p12_kv2tm_pilot_v1"
        || s["carrier_hz"] != 1000.0
        || s["rates_hz"] != json!([35.0, 40.0])
        || s["depths"] != json!([0.0625, 0.125, 0.25, 0.5, 1.0])
        || s["nominal_carrier_levels_db"] != json!([77.0, 80.0, 83.0])
        || s["active_seconds"] != 11.0
        || s["silence_seconds"] != 3.0
        || s["audio_sample_rate_hz"] != 48000
        || s["model_sample_rate_hz"] != 1000
        || s["noisy_replicas"] != 20
        || s["noise_std"] != 0.015
        || s["maximum_ear_simulations"] != 1500
    {
        return Err("unsupported or unbounded protocol".into());
    }
    Ok(s["run_seed"].as_u64().ok_or("invalid run seed")?)
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let a = Args::parse();
    let started = Instant::now();
    let bytes = fs::read(&a.protocol)?;
    let p: Value = serde_json::from_slice(&bytes)?;
    let root = validate_protocol(&p)?;
    let audio_manifest: Value = serde_json::from_slice(&fs::read(a.audio.join("manifest.json"))?)?;
    if audio_manifest["protocol_sha256"] != hash(&bytes) {
        return Err("audio protocol mismatch".into());
    }
    let rows = audio_manifest["conditions"]
        .as_array()
        .ok_or("missing conditions")?;
    if rows.len() != 11 {
        return Err("expected ten conditions and one control".into());
    }
    let expected: Vec<(f64, f64)> = [35., 40.]
        .iter()
        .flat_map(|r| [0.0625, 0.125, 0.25, 0.5, 1.].map(|d| (*r, d)))
        .chain(std::iter::once((0., 0.)))
        .collect();
    for (i, ((rate, depth), row)) in expected.iter().zip(rows).enumerate() {
        if row["rate_hz"] != *rate
            || row["depth"] != *depth
            || row["control"] != (*depth == 0.)
            || row["condition_id"] != format!("c{i:02}")
        {
            return Err("unexpected stimulus grid".into());
        }
    }
    if a.output_dir.exists() && fs::read_dir(&a.output_dir)?.next().is_some() {
        return Err("new empty output required".into());
    }
    fs::create_dir_all(&a.output_dir)?;
    let audio: Vec<Vec<f32>> = rows
        .iter()
        .map(|r| read_audio(&a.audio, r))
        .collect::<Result<_, _>>()?;
    let config = CandidateDynamicsConfig::default();
    let snapshot = config.snapshot(BrainType::Normal);
    let deterministic = CandidateDynamicsConfig {
        noise_std: 0.,
        ..config.clone()
    };
    let mut records = vec![];
    let mut profiles = vec![];
    let mut simulations = 0;
    for level in [77.0, 80.0, 83.0] {
        let mut profile = LevelCalibrationProfile::virtual_reference_v1();
        profile.id = format!("kv2tm-assumed-carrier-{level:.0}db-v1");
        profile.reference_signal.rms_dbfs = 20.0 * (0.5 / 2.0_f64.sqrt()).log10();
        profile.reference_signal.left_level_db_spl = level;
        profile.reference_signal.right_level_db_spl = level;
        profile.validate()?;
        let right_input = pooled(&audio[10], &profile, false)?;
        for (i, (rate, depth)) in expected.iter().enumerate() {
            eprintln!("KV2TM {level:.0} dB c{i:02}: {rate} Hz, depth {depth}");
            let input = pooled(&audio[i], &profile, true)?;
            let prefix = format!("l{level:.0}_c{i:02}");
            let left_file = trace(&a.output_dir, &format!("{prefix}_input_left.f64"), &input)?;
            let right_file = trace(
                &a.output_dir,
                &format!("{prefix}_input_right.f64"),
                &right_input,
            )?;
            let mut noisy = vec![];
            let mut clean_file = Value::Null;
            for rep in 0..21 {
                let cfg = if rep == 20 { &deterministic } else { &config };
                let replica = if rep == 20 { 0 } else { rep };
                let sl = seed(root, level, *rate, *depth, replica, true);
                let sr = seed(root, level, *rate, *depth, replica, false);
                let l = wc::simulate_ear(&input, &snapshot.parameters, 0.5, cfg, sl)?;
                let r = wc::simulate_ear(&right_input, &snapshot.parameters, 0.5, cfg, sr)?;
                simulations += 2;
                let combined: Vec<f64> = l
                    .response
                    .iter()
                    .zip(&r.response)
                    .map(|(l, r)| (l + r) * 0.5)
                    .collect();
                let f = trace(
                    &a.output_dir,
                    &format!("{prefix}_candidate_{rep:02}.f64"),
                    &combined,
                )?;
                if rep == 20 {
                    clean_file = f;
                } else {
                    noisy.push(json!({"replica":rep,"panel":if rep<10 {"development"} else {"confirmation"},
                        "seed_left":sl,"seed_right":sr,"trace":f}));
                }
            }
            records.push(json!({"condition_id":format!("c{i:02}"),"level_db":level,"rate_hz":rate,"depth":depth,
                "control":*depth==0.,"input_left":left_file,"input_right":right_file,
                "candidate_zero_noise":clean_file,"candidate_noisy":noisy}));
        }
        profiles.push(profile);
    }
    if simulations != 1386 {
        return Err("simulation budget mismatch".into());
    }
    let manifest = json!({"revision":"kv2tm_model_traces_v1","protocol_sha256":hash(&bytes),
        "audio_manifest_sha256":hash(&fs::read(a.audio.join("manifest.json"))?),
        "candidate_snapshot":snapshot,"arousal":0.5,"level_profiles":profiles,
        "ear_simulations":simulations,"conditions":records,"execution_seconds":started.elapsed().as_secs_f64(),
        "source_sha256":{
            "bridge":hash(include_bytes!("p12_kv2tm_bridge.rs")),
            "candidate":hash(include_bytes!("../neural/candidate_dynamics.rs")),
            "gammatone":hash(include_bytes!("../auditory/gammatone.rs")),
            "decimation":hash(include_bytes!("../auditory/decimation.rs")),
            "calibration":hash(include_bytes!("../level_calibration.rs")),
            "cargo_lock":hash(include_bytes!("../../Cargo.lock"))},
        "physical_calibration":"assumed_virtual_not_measured","parameter_fitting":false,
        "scope":"fixed_current_NMM_independent_ears_no_central_binaural_mechanism"});
    fs::write(
        a.output_dir.join("manifest.json"),
        serde_json::to_string_pretty(&manifest)? + "\n",
    )?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn seeds_repeat_and_separate_levels_ears_and_panels() {
        let a = seed(20260925, 80., 35., 0.25, 0, true);
        assert_eq!(a, seed(20260925, 80., 35., 0.25, 0, true));
        for b in [
            seed(20260925, 77., 35., 0.25, 0, true),
            seed(20260925, 80., 40., 0.25, 0, true),
            seed(20260925, 80., 35., 0.5, 0, true),
            seed(20260925, 80., 35., 0.25, 10, true),
            seed(20260925, 80., 35., 0.25, 0, false),
        ] {
            assert_ne!(a, b);
        }
    }
    #[test]
    fn virtual_level_anchor_preserves_uncompensated_modulation_energy() {
        let mut p = LevelCalibrationProfile::virtual_reference_v1();
        let carrier_rms = 0.5 / 2.0_f64.sqrt();
        p.reference_signal.rms_dbfs = 20. * carrier_rms.log10();
        p.reference_signal.left_level_db_spl = 80.;
        p.validate().unwrap();
        assert!((p.level_from_rms(carrier_rms, true).unwrap() - 80.).abs() < 1e-12);
        assert!(
            (p.level_from_rms(carrier_rms * 1.5_f64.sqrt(), true)
                .unwrap()
                - 81.7609125905568)
                .abs()
                < 1e-10
        );
        assert!(p.measurement.is_none());
    }
    #[test]
    fn unexpected_protocol_rejected_before_simulation() {
        assert!(validate_protocol(&json!({"revision":"p12_exploratory_screen_v1"})).is_err());
        assert!(validate_protocol(&json!({"revision":"p12_kv2tm_pilot_v1","simulation":{"maximum_ear_simulations":999999}})).is_err());
    }
}
