//! Bounded stimulus screen. Exports model traces, never reads human EEG.
use clap::Parser;
use neural_preset_optimizer::{
    auditory::{AuditoryDecimationRevision, CochlearChannelInput, GammatoneFilterbank},
    brain_type::BrainType,
    level_calibration::LevelCalibrationProfile,
    neural::candidate_dynamics::{self as wc, CandidateDynamicsConfig},
    reproducibility::{Hemisphere, SeedPanel, SeedTreeV1},
};
use serde::Deserialize;
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::{fs, io::Write, path::PathBuf, time::Instant};

#[derive(Parser)]
struct Args {
    #[arg(long)]
    protocol: PathBuf,
    #[arg(long)]
    output_dir: PathBuf,
}

#[derive(Clone, Deserialize)]
#[serde(deny_unknown_fields)]
struct Simulation {
    rates_hz: Vec<f64>,
    depths: Vec<f64>,
    carrier_hz: f64,
    rms_dbfs: f64,
    seconds: f64,
    audio_sample_rate_hz: usize,
    model_sample_rate_hz: usize,
    fade_seconds: f64,
    noisy_replicas: usize,
    noise_std: f64,
    run_seed: u64,
}

impl Simulation {
    fn validate(&self) -> Result<(), String> {
        let finite = [
            self.carrier_hz,
            self.rms_dbfs,
            self.seconds,
            self.fade_seconds,
            self.noise_std,
        ]
        .iter()
        .all(|x| x.is_finite());
        if !finite
            || self.audio_sample_rate_hz != 48000
            || self.model_sample_rate_hz != 1000
            || self.carrier_hz != 500.0
            || self.rms_dbfs != -30.2
            || self.seconds != 15.0
            || self.fade_seconds != 0.01
            || self.noise_std != 0.015
            || self.noisy_replicas != 8
            || self.rates_hz.is_empty()
            || self.depths.is_empty()
            || self.rates_hz.len() * self.depths.len() > 12
            || self.rates_hz.iter().any(|r| {
                !r.is_finite()
                    || !(2.0..=78.4).contains(r)
                    || (r * 6.25 - (r * 6.25).round()).abs() > 1e-8
            })
            || self
                .depths
                .iter()
                .any(|d| !d.is_finite() || *d <= 0.0 || *d > 1.0)
            || self
                .rates_hz
                .iter()
                .enumerate()
                .any(|(i, r)| self.rates_hz[..i].contains(r))
            || self
                .depths
                .iter()
                .enumerate()
                .any(|(i, d)| self.depths[..i].contains(d))
        {
            return Err("unsupported or unbounded exploratory simulation".into());
        }
        Ok(())
    }
}

fn render(c: &Simulation, rate: f64, depth: f64) -> Vec<f32> {
    let fs = c.audio_sample_rate_hz as f64;
    let n = (c.seconds * fs).round() as usize;
    let fade = (c.fade_seconds * fs).round() as usize;
    let mut audio: Vec<f64> = (0..n)
        .map(|i| {
            let t = i as f64 / fs;
            let ramp = (i.min(n - 1 - i) as f64 / fade as f64).min(1.0);
            (1.0 + depth * (std::f64::consts::TAU * rate * t).cos())
                * (std::f64::consts::TAU * c.carrier_hz * t).sin()
                * ramp
        })
        .collect();
    let rms = (audio.iter().map(|v| v * v).sum::<f64>() / n as f64).sqrt();
    let gain = 10.0_f64.powf(c.rms_dbfs / 20.0) / rms;
    audio.iter_mut().for_each(|x| *x *= gain);
    audio.into_iter().map(|x| x as f32).collect()
}

fn condition_seed(root: u64, rate: f64, depth: f64, replica: usize) -> [u8; 32] {
    let address: Vec<u8> = [root, rate.to_bits(), depth.to_bits()]
        .iter()
        .flat_map(|x| x.to_le_bytes())
        .collect();
    let digest = blake3::derive_key("nmm.p12.exploratory_screen_v1.condition", &address);
    let condition_root = u64::from_le_bytes(digest[..8].try_into().unwrap());
    let panel = if replica < 4 {
        SeedPanel::BenchmarkDevelopment
    } else {
        SeedPanel::BenchmarkConfirmation
    };
    SeedTreeV1::new(condition_root)
        .evaluation(panel, (replica % 4) as u64)
        .candidate_neural_seed(Hemisphere::Left)
}

fn write_trace(
    dir: &std::path::Path,
    name: &str,
    values: &[f64],
) -> Result<Value, Box<dyn std::error::Error>> {
    if values.len() != 15000 || values.iter().any(|x| !x.is_finite()) {
        return Err("invalid model trace".into());
    }
    let bytes: Vec<u8> = values.iter().flat_map(|x| x.to_le_bytes()).collect();
    let mut file = fs::OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(dir.join(name))?;
    file.write_all(&bytes)?;
    Ok(
        json!({"file":name,"samples":values.len(),"dtype":"float64_le",
              "sha256":format!("{:x}",Sha256::digest(&bytes))}),
    )
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args = Args::parse();
    let started = Instant::now();
    let bytes = fs::read(&args.protocol)?;
    let protocol: Value = serde_json::from_slice(&bytes)?;
    if protocol["revision"] != "p12_exploratory_screen_v1" {
        return Err("unsupported protocol revision".into());
    }
    let c: Simulation = serde_json::from_value(protocol["simulation"].clone())?;
    c.validate()?;
    if args.output_dir.exists() && fs::read_dir(&args.output_dir)?.next().is_some() {
        return Err("output directory must be empty; do not overwrite an existing revision".into());
    }
    fs::create_dir_all(&args.output_dir)?;
    let config = CandidateDynamicsConfig {
        noise_std: c.noise_std,
        ..Default::default()
    };
    let deterministic = CandidateDynamicsConfig {
        noise_std: 0.0,
        ..config.clone()
    };
    let snapshot = config.snapshot(BrainType::Normal);
    let profile = LevelCalibrationProfile::virtual_reference_v1();
    let mut conditions: Vec<_> = c
        .rates_hz
        .iter()
        .flat_map(|r| c.depths.iter().map(move |d| (*r, *d)))
        .collect();
    conditions.push((0.0, 0.0));
    let mut records = Vec::new();
    for (index, (rate, depth)) in conditions.into_iter().enumerate() {
        eprintln!(
            "Screen condition {}: {} Hz, depth {}",
            index + 1,
            rate,
            depth
        );
        let audio = render(&c, rate, depth);
        if audio.iter().any(|x| !x.is_finite() || x.abs() >= 1.0) {
            return Err("clipped stimulus".into());
        }
        let audio_bytes: Vec<u8> = audio.iter().flat_map(|x| x.to_le_bytes()).collect();
        let bank = GammatoneFilterbank::new(48000.0)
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
        let prefix = format!("c{index:02}");
        let input_file = write_trace(&args.output_dir, &format!("{prefix}_input.f64"), &input)?;
        let clean = wc::simulate_ear(
            &input,
            &snapshot.parameters,
            0.5,
            &deterministic,
            condition_seed(c.run_seed, rate, depth, 0),
        )?;
        let deterministic_file = write_trace(
            &args.output_dir,
            &format!("{prefix}_candidate_zero_noise.f64"),
            &clean.response,
        )?;
        let mut noisy = vec![];
        for replica in 0..c.noisy_replicas {
            let seed = condition_seed(c.run_seed, rate, depth, replica);
            let response = wc::simulate_ear(&input, &snapshot.parameters, 0.5, &config, seed)?;
            noisy.push(json!({"replica":replica,"panel":if replica<4 {"development"}else{"confirmation"},
                "seed_hex":seed.iter().map(|b|format!("{b:02x}")).collect::<String>(),
                "trace":write_trace(&args.output_dir,&format!("{prefix}_candidate_{replica}.f64"),&response.response)?}));
        }
        let rms =
            (audio.iter().map(|x| (*x as f64).powi(2)).sum::<f64>() / audio.len() as f64).sqrt();
        records.push(json!({"condition_id":prefix,"rate_hz":rate,"depth":depth,"control":depth==0.0,
            "audio_samples":audio.len(),"audio_sha256":format!("{:x}",Sha256::digest(&audio_bytes)),
            "measured_rms_dbfs":20.0*rms.log10(),"audio_peak":audio.iter().map(|x|x.abs()).fold(0.0_f32,f32::max),
            "input":input_file,"candidate_zero_noise":deterministic_file,"candidate_noisy":noisy}));
    }
    let result = json!({"revision":"p12_exploratory_traces_v1","protocol_sha256":format!("{:x}",Sha256::digest(&bytes)),
        "simulation":protocol["simulation"],"candidate_snapshot":snapshot,"level_profile":profile,
        "physical_spl":null,"arousal":0.5,"ear":"single_ear_engineering_screen",
        "scope":"synthetic_stimuli_no_human_EEG_no_parameter_fitting",
        "conditions":records,"execution_seconds":started.elapsed().as_secs_f64(),
        "source_sha256":{
            "bridge":format!("{:x}",Sha256::digest(include_bytes!("p12_exploratory_bridge.rs"))),
            "candidate":format!("{:x}",Sha256::digest(include_bytes!("../neural/candidate_dynamics.rs"))),
            "auditory":format!("{:x}",Sha256::digest(include_bytes!("../auditory/mod.rs"))),
            "decimation":format!("{:x}",Sha256::digest(include_bytes!("../auditory/decimation.rs"))),
            "cargo_lock":format!("{:x}",Sha256::digest(include_bytes!("../../Cargo.lock")))}});
    fs::write(
        args.output_dir.join("manifest.json"),
        serde_json::to_string_pretty(&result)? + "\n",
    )?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    fn config() -> Simulation {
        Simulation {
            rates_hz: vec![20.48, 40.96],
            depths: vec![0.25, 1.0],
            carrier_hz: 500.0,
            rms_dbfs: -30.2,
            seconds: 15.0,
            audio_sample_rate_hz: 48000,
            model_sample_rate_hz: 1000,
            fade_seconds: 0.01,
            noisy_replicas: 8,
            noise_std: 0.015,
            run_seed: 20260922,
        }
    }
    #[test]
    fn exact_rms_matching_including_fades_and_control() {
        let c = config();
        for (r, d) in [(20.48, 0.25), (40.96, 1.0), (0.0, 0.0)] {
            let x = render(&c, r, d);
            let rms = (x.iter().map(|v| (*v as f64).powi(2)).sum::<f64>() / x.len() as f64).sqrt();
            assert!((20.0 * rms.log10() - c.rms_dbfs).abs() < 1e-7);
            assert_eq!(x[0], 0.0);
            assert_eq!(x[x.len() - 1], 0.0);
            assert!(x.iter().all(|v| v.is_finite() && v.abs() < 1.0));
        }
    }
    #[test]
    fn invalid_domain_and_unbounded_work_rejected() {
        let mut c = config();
        assert!(c.validate().is_ok());
        c.rates_hz = vec![81.92];
        assert!(c.validate().is_err());
        c.rates_hz = vec![35.0];
        assert!(c.validate().is_err());
        c.rates_hz = vec![20.48, 20.48];
        assert!(c.validate().is_err());
        c = config();
        c.depths = vec![f64::NAN];
        assert!(c.validate().is_err());
        c = config();
        c.noisy_replicas = 1000000;
        assert!(c.validate().is_err());
    }
    #[test]
    fn seed_address_is_repeatable_and_separates_conditions_panels() {
        let a = condition_seed(17, 20.48, 0.25, 0);
        assert_eq!(a, condition_seed(17, 20.48, 0.25, 0));
        for b in [
            condition_seed(18, 20.48, 0.25, 0),
            condition_seed(17, 40.96, 0.25, 0),
            condition_seed(17, 20.48, 1.0, 0),
            condition_seed(17, 20.48, 0.25, 4),
        ] {
            assert_ne!(a, b);
        }
    }
}
