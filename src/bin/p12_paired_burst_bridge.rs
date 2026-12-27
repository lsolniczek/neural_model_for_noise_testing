//! Offline paired-burst screen. Production kernel and parameters are unchanged.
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
fn condition(real: u64, level: Option<u64>, kind: &str, gap: Option<u64>, long: bool) -> Value {
    let n = if long { 6000 } else { 4000 };
    let onset = if long { 4000 } else { 2000 };
    let name = format!(
        "{}{}",
        if real == 0 { "d" } else { "c" },
        if long { "_long" } else { "" }
    );
    let id = if kind == "silence" {
        format!("silence{}", n / 1000)
    } else {
        format!(
            "{name}_l{}_{}{}",
            level.unwrap(),
            kind,
            gap.map(|g| format!("_g{g}")).unwrap_or_default()
        )
    };
    json!({"id":id,"realization":real,"level_db":level,"kind":kind,"gap_ms":gap,"samples":n,"onset_a_ms":onset})
}
fn conditions(phase: &str) -> Result<Vec<Value>, String> {
    if phase == "compatibility" {
        return Ok(vec![
            condition(0, Some(70), "pair", Some(100), false),
            condition(0, None, "silence", None, false),
        ]);
    }
    if ![
        "development",
        "confirmation",
        "long_development",
        "long_confirmation",
    ]
    .contains(&phase)
    {
        return Err("unknown phase".into());
    }
    let real = u64::from(phase.ends_with("confirmation"));
    let long = phase.starts_with("long_");
    let mut rows = vec![];
    for level in [67, 70, 73] {
        if long {
            rows.push(condition(real, Some(level), "pair", Some(25), true));
        } else {
            rows.push(condition(real, Some(level), "a", None, false));
            for gap in [25, 50, 100, 250, 500] {
                for kind in ["b", "pair"] {
                    rows.push(condition(real, Some(level), kind, Some(gap), false));
                }
            }
        }
    }
    if real == 0 {
        rows.push(condition(0, None, "silence", None, long));
    }
    Ok(rows)
}
fn trace(dir: &Path, name: &str, x: &[f64]) -> Result<Value, Box<dyn std::error::Error>> {
    let bytes: Vec<_> = x.iter().flat_map(|v| v.to_le_bytes()).collect();
    fs::write(dir.join(name), &bytes)?;
    Ok(json!({"file":name,"samples":x.len(),"sha256":hash(&bytes),"blake3":signal_hash(x)}))
}
fn response(
    dir: &Path,
    id: &str,
    r: &CandidateEarResponse,
) -> Result<Value, Box<dyn std::error::Error>> {
    Ok(json!({"solver_input_blake3":r.input_blake3,
        "response":trace(dir,&format!("{id}_response.f64"),&r.response)?,
        "excitation":trace(dir,&format!("{id}_excitation.f64"),&r.excitation)?,
        "inhibition":trace(dir,&format!("{id}_inhibition.f64"),&r.inhibition)?}))
}
fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args = Args::parse();
    let start = Instant::now();
    let bytes = fs::read(&args.protocol)?;
    let protocol_hash = hash(&bytes);
    let p: Value = serde_json::from_slice(&bytes)?;
    let expected_protocol: Value = serde_json::from_str(include_str!(
        "../../tools/public_eeg_benchmarks/paired_burst_protocol_v1.json"
    ))?;
    if p != expected_protocol {
        return Err("unsupported protocol".into());
    }
    let wanted = conditions(&args.phase)?;
    let expected = wanted.len();
    if args.output_dir.exists() {
        return Err("refusing existing output".into());
    }
    let ledger: Value = serde_json::from_slice(&fs::read(&args.ledger)?)?;
    let entries = ledger["reservations"]
        .as_array()
        .ok_or("missing reservations")?;
    let mut total = 0u64;
    for e in entries {
        let count = e["trajectories"]
            .as_u64()
            .filter(|n| *n > 0)
            .ok_or("invalid reservation")?;
        total = total
            .checked_add(count)
            .ok_or("invalid reservation overflow")?;
    }
    if total > 200 || ledger["hard_limit"] != 200 || ledger["protocol_sha256"] != protocol_hash {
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
        || args.ticket.len() < 2
        || !args.ticket.starts_with('t')
        || !args.ticket[1..].chars().all(|x| x.is_ascii_digit())
    {
        return Err("invalid execution ticket".into());
    }
    let audio_bytes = fs::read(args.audio.join("manifest.json"))?;
    let audio_hash = hash(&audio_bytes);
    if ledger["audio_manifest_sha256"] != audio_hash {
        return Err("audio manifest hash mismatch".into());
    }
    let manifest: Value = serde_json::from_slice(&audio_bytes)?;
    let rows = manifest["audio"].as_array().ok_or("missing audio rows")?;
    let all: Vec<_> = [
        "development",
        "long_development",
        "confirmation",
        "long_confirmation",
    ]
    .into_iter()
    .flat_map(|phase| conditions(phase).unwrap())
    .collect();
    if manifest["protocol_sha256"] != protocol_hash
        || rows.len() != all.len()
        || rows.iter().zip(&all).any(|(r, c)| r["condition"] != *c)
    {
        return Err("audio grid/protocol mismatch".into());
    }
    // Preflight all requested audio before any neural trajectory or frontend work.
    let mut prepared_audio = vec![];
    for c in wanted {
        let row = rows
            .iter()
            .find(|r| r["condition"] == c)
            .ok_or("missing audio condition")?;
        let id = c["id"].as_str().unwrap();
        let file = format!("{id}.f32");
        if row["file"] != file {
            return Err("unexpected audio path".into());
        }
        let b = fs::read(args.audio.join(&file))?;
        let n = c["samples"].as_u64().unwrap() as usize * 48;
        if b.len() != n * 4 || hash(&b) != row["sha256"] {
            return Err("audio hash or duration mismatch".into());
        }
        let x: Vec<f32> = b
            .chunks_exact(4)
            .map(|s| f32::from_le_bytes(s.try_into().unwrap()))
            .collect();
        if x.iter().any(|v| !v.is_finite() || v.abs() >= 1.) {
            return Err("clipped/nonfinite audio".into());
        }
        let kind = c["kind"].as_str().unwrap();
        let a = c["onset_a_ms"].as_u64().unwrap() as usize * 48;
        let mut starts = vec![];
        if kind == "a" || kind == "pair" {
            starts.push(a);
        }
        if kind == "b" || kind == "pair" {
            starts.push(a + (50 + c["gap_ms"].as_u64().unwrap() as usize) * 48);
        }
        for (i, v) in x.iter().enumerate() {
            if !starts.iter().any(|s| (*s..*s + 2400).contains(&i)) && *v != 0. {
                return Err("audio outside stimulus window".into());
            }
        }
        for &s in &starts {
            let active = &x[s..s + 2400];
            let rms = (active.iter().map(|v| f64::from(*v).powi(2)).sum::<f64>() / 2400.).sqrt();
            if rms <= 0.
                || (100. + 20. * rms.log10() - c["level_db"].as_f64().unwrap()).abs() > 0.01
            {
                return Err("active level mismatch".into());
            }
            if active[0] != 0. || active[2399] != 0. {
                return Err("nonzero ramp endpoint".into());
            }
        }
        if starts.len() == 2 && x[starts[0]..starts[0] + 2400] != x[starts[1]..starts[1] + 2400] {
            return Err("different paired bursts".into());
        }
        prepared_audio.push((c, x));
    }
    // Atomic permanent claim: no reuse after interruption or failure.
    let _claim = fs::OpenOptions::new().write(true).create_new(true).open(
        args.ledger
            .parent()
            .ok_or("ledger parent")?
            .join(format!("{}.started", args.ticket)),
    )?;
    let mut profile = LevelCalibrationProfile::virtual_reference_v1();
    profile.id = "paired-burst-virtual80-flat".into();
    profile.reference_signal.left_level_db_spl = 80.;
    profile.reference_signal.right_level_db_spl = 80.;
    profile.validate()?;
    let mut prepared = vec![];
    for (c, x) in prepared_audio {
        let band = calibrated_band_rms(&x, 48000, &profile, true)?;
        let bank = GammatoneFilterbank::new(48000.)
            .process_to_calibrated_band_groups_with_channels_revision(
                &x,
                &profile,
                true,
                AuditoryDecimationRevision::LinearPhaseFirV1,
            )?;
        let channels = CochlearChannelInput {
            center_frequencies_hz: bank.channel_center_frequencies_hz,
            envelopes: bank.channel_envelopes_decimated,
        };
        input_drive::validate_channels(&channels, 1000.)?;
        if channels.envelopes[0].len() != c["samples"].as_u64().unwrap() as usize {
            return Err("frontend length mismatch".into());
        }
        prepared.push((c, channels, profile.level_from_rms(band, true)));
    }
    fs::create_dir(&args.output_dir)?;
    let cfg = CandidateDynamicsConfig {
        noise_std: 0.,
        ..Default::default()
    };
    let base = cfg.snapshot(BrainType::Normal);
    let seeds = SeedPolicy::domain_separated(2026092305, SeedPanel::Direct, 0)
        .evaluation_plan()
        .unwrap();
    let mut records = vec![];
    let mut count = 0;
    let mut outputs = vec![];
    let mut combined = Value::Null;
    if args.phase == "compatibility" {
        let (bilateral, _) = input_drive::simulate(
            &prepared[0].1,
            &prepared[1].1,
            &base,
            0.5,
            seeds,
            0.,
            1000.,
            InputDriveRevision::FixedPressureMeanV1,
        )?;
        count += 2;
        let mean: Vec<f64> = bilateral
            .left
            .response
            .iter()
            .zip(&bilateral.right.response)
            .map(|(l, r)| (l + r) * 0.5)
            .collect();
        if signal_hash(&mean) != bilateral.combined_response_blake3 {
            return Err("combined response differs".into());
        }
        combined = trace(&args.output_dir, "combined.f64", &mean)?;
        outputs.push(bilateral.left);
        outputs.push(bilateral.right);
    }
    for (i, (c, channels, level)) in prepared.into_iter().enumerate() {
        let id = c["id"].as_str().unwrap();
        let input = wc::pool_channels(&channels);
        let hemi = if args.phase == "compatibility" && i == 1 {
            Hemisphere::Right
        } else {
            Hemisphere::Left
        };
        let seed = seeds.candidate_neural_seed(hemi);
        let rr = if args.phase == "compatibility" {
            outputs[i].clone()
        } else {
            if count >= expected {
                return Err("trajectory allocation exhausted".into());
            }
            count += 1;
            wc::simulate_ear(&input, &base.parameters, 0.5, &cfg, seed)?
        };
        let flat: Vec<_> = channels.envelopes.iter().flatten().copied().collect();
        records.push(json!({"condition":c,"whole_band_level_db":level,
            "channels":trace(&args.output_dir,&format!("{id}_channels.f64"),&flat)?,
            "input":trace(&args.output_dir,&format!("{id}_input.f64"),&input)?,
            "traces":response(&args.output_dir,id,&rr)?,
            "seed_hex":seed.iter().map(|b|format!("{b:02x}")).collect::<String>(),
            "ear":if args.phase=="compatibility" && i==1 {"right"} else {"left"}}));
    }
    if count != expected {
        return Err("incomplete trajectory panel".into());
    }
    fs::write(
        args.output_dir.join("manifest.json"),
        serde_json::to_vec_pretty(&json!({
            "protocol_sha256":protocol_hash,"audio_manifest_sha256":audio_hash,"phase":args.phase,
            "ear_simulations":count,"production_snapshot":base,"level_profile":profile,
            "input_drive_contract":InputDriveRevision::FixedPressureMeanV1.snapshot(),
            "conditions":records,"combined":combined,"offline_parameters_only":true,
            "source_sha256":{"bridge":hash(include_bytes!("p12_paired_burst_bridge.rs")),
                "kernel":hash(include_bytes!("../neural/candidate_dynamics.rs")),"contract":hash(include_bytes!("../input_drive.rs")),
                "protocol":hash(include_bytes!("../../tools/public_eeg_benchmarks/paired_burst_protocol_v1.json"))},
            "execution_seconds":start.elapsed().as_secs_f64()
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
