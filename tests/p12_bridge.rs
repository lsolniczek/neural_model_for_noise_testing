//! End-to-end bridge contract: actual rendered input, P-04 dynamics, P-05 output.
use serde_json::Value;
use std::{fs, path::PathBuf, process::Command};

#[test]
fn reconstructed_bridge_is_reproducible_and_keeps_silence_phase_unavailable() {
    let root = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
    let output = std::env::temp_dir().join(format!("p12-bridge-{}.json", std::process::id()));
    let run = || {
        let result = Command::new(env!("CARGO_BIN_EXE_p12_assr_bridge"))
            .arg("--protocol")
            .arg(root.join("benchmarks/p12/protocol.json"))
            .arg("--output")
            .arg(&output)
            .output()
            .unwrap();
        assert!(
            result.status.success(),
            "{}",
            String::from_utf8_lossy(&result.stderr)
        );
        fs::read(&output).unwrap()
    };
    let first = run();
    assert_eq!(first, run());
    let value: Value = serde_json::from_slice(&first).unwrap();
    assert_eq!(
        value["candidate_snapshot"]["revision"],
        "candidate_wc_ei_v1"
    );
    assert!(value["physical_level"].is_null());
    assert!(value["absolute_latency"].is_null());
    let conditions = value["conditions"].as_array().unwrap();
    assert_eq!(conditions.len(), 2);
    let rest = conditions
        .iter()
        .find(|c| c["condition"] == "Rest")
        .unwrap();
    let active = conditions
        .iter()
        .find(|c| c["condition"] == "Stimulus")
        .unwrap();
    assert_eq!(rest["features"]["acoustic_power"], 0.0);
    assert!(active["features"]["acoustic_power"].as_f64().unwrap() > 0.0);
    assert_ne!(active["audio_blake3"], rest["audio_blake3"]);
    assert_ne!(active["input_blake3"], rest["input_blake3"]);
    for c in conditions {
        assert_eq!(c["response_blake3"].as_array().unwrap().len(), 16);
        assert_eq!(c["assr"]["response_source"], "candidate_dynamic");
        assert!(c["features"]["candidate_power"]
            .as_f64()
            .unwrap()
            .is_finite());
    }
    assert_eq!(rest["assr"]["rates"][0]["status"], "no_reference");
    assert!(rest["assr"]["rates"][0]["itpc"].is_null());
    fs::remove_file(output).unwrap();
}
