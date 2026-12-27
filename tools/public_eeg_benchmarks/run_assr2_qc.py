"""Offline ASSR2 QC stages: audit, freeze (with tests), then analyze."""
from __future__ import annotations

import argparse
import datetime
import json
from pathlib import Path
import platform
import resource
import subprocess
import sys
import time

import numpy as np

from tools.public_eeg_benchmarks import assr2_pilot as pilot
from tools.public_eeg_benchmarks import assr2_qc as qc
from tools.public_eeg_benchmarks import report_assr2_qc as report

ROOT = Path(__file__).resolve().parents[2]
PILOT = ROOT / "benchmarks/p12/assr2_pilot"
CODE = ["tools/public_eeg_benchmarks/assr2_qc.py",
        "tools/public_eeg_benchmarks/run_assr2_qc.py",
        "tools/public_eeg_benchmarks/report_assr2_qc.py",
        "tests/public_eeg_benchmarks/test_assr2_qc.py",
        "tools/public_eeg_benchmarks/requirements-assr2.txt",
        "tools/public_eeg_benchmarks/requirements-p12.txt"]
PILOT_RESULTS_SHA = "82f692feb41fa958eb4b510634faa96c9136c487e14bdd3ea4ff7205e3a9657a"


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def read_json(path):
    return json.loads(Path(path).read_text())


def execution(start):
    memory = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    divisor = 2**20 if sys.platform == "darwin" else 1024
    return {"seconds": time.monotonic() - start, "peak_rss_mib": memory / divisor}


def versions():
    import mne, scipy, matplotlib
    return {"python": platform.python_version(), "platform": platform.platform(),
            "numpy": np.__version__, "scipy": scipy.__version__, "mne": mne.__version__,
            "matplotlib": matplotlib.__version__}


def validate_hashes(base, hashes):
    for name, expected in hashes.items():
        path = (Path(base) / name).resolve()
        if not path.is_relative_to(Path(base).resolve()):
            raise ValueError("Hash path outside artifact root")
        if not path.is_file() or pilot.sha256(path) != expected:
            raise ValueError(f"Hash mismatch: {name}")


def protected_manifest():
    if pilot.sha256(PILOT / "results.json") != PILOT_RESULTS_SHA:
        raise ValueError("Original pilot results changed")
    frozen = read_json(PILOT / "verification.json")["artifacts_sha256"]
    validate_hashes(ROOT, frozen)
    paths = [p for p in PILOT.rglob("*") if p.is_file()]
    return {**frozen, **{str(p.relative_to(ROOT)): pilot.sha256(p) for p in paths}}


def protect_output(output, fresh=False):
    output = Path(output).resolve()
    if output == PILOT or output.is_relative_to(PILOT) or PILOT.is_relative_to(output):
        raise ValueError("Cannot overwrite original pilot or its ancestors")
    if fresh and output.exists() and any(output.iterdir()):
        raise ValueError("Audit requires a new empty output directory")
    return output


def source_manifest(data, original):
    manifest = {f["member"]: f["sha256"] for f in original["source_integrity"]["files"]}
    validate_hashes(data, manifest)
    return manifest


def interval_summary(detected):
    result = {}
    fs = detected["sample_rate_hz"]
    for variant, events in detected["intervals"].items():
        causes = {}
        for key in sorted({(e["reason"], e["channel"]) for e in events}):
            spans = [(e["start"], e["stop"]) for e in events if (e["reason"], e["channel"]) == key]
            causes["/".join(key)] = {"merged_intervals": len(spans), "seconds": sum(b - a for a, b in qc.union_intervals(spans)) / fs}
        result[variant] = {"union_bad_seconds": sum(b - a for a, b in qc.union_intervals((e["start"], e["stop"]) for e in events)) / fs,
                           "cause_durations_can_overlap": causes}
    return result


def unavailable_windows(person, blocks, p, reason):
    return [{"window_id": f"{person}_b{b['block']:02d}_w{k:02d}", "participant_id": person,
             "block": b["block"], "window": k, "rate_hz": b["rate_hz"], "load": b["load"],
             "start_sample": None, "stop_sample": None, "raw_ptp_uv": {"Fz": None, "FCz": None},
             "variants": {v: {"keep": False, "qc_unavailable": True,
                                "slow_variation_flag_channels": [],
                                "reasons": [{"reason": reason, "channel": "all", "qc_unavailable": True}]}
                          for v in qc.VARIANTS}} for b in blocks for k in range(p["eeg_windows_per_block"])]


def audit(data, output):
    started = time.monotonic()
    output = protect_output(output, fresh=True)
    protected = protected_manifest()
    p, _ = pilot.load_protocol(PILOT / "protocol.json")
    original = read_json(PILOT / "results.json")
    inputs = source_manifest(data, original)
    config = qc.default_protocol()
    output.mkdir(parents=True, exist_ok=True)
    pilot.write_json(output / "protocol.json", config)
    pilot.write_json(output / "input_manifest.json", {"source_sha256": inputs, "protected_sha256": protected,
                                                     "code_sha256": {name: pilot.sha256(ROOT / name) for name in CODE},
                                                     "versions": versions(), "created_at_utc": now()})
    all_rows, subjects, intervals, plots, examples = [], [], {}, [], []
    for person in config["participants"]:
        print(f"QC audit {person} (no ASSR calculation)", flush=True)
        logs, log_hash = pilot.read_log(data / "data_log.zip", person, p)
        try:
            channels, fs, ranges, header = qc.read_source(data / f"assr2_{person}.bdf")
            blocks = pilot.decode_blocks(channels["Status"], fs, logs, p)
            previous = next(s["blocks"] for s in original["subjects"] if s["participant_id"] == person)
            if blocks != previous:
                raise qc.SourceUnavailable("decoded_blocks_differ_from_original_pilot")
        except (qc.SourceUnavailable, ValueError) as error:
            all_rows.extend(unavailable_windows(person, logs, p, str(error)))
            subjects.append({"participant_id": person, "status": "qc_unavailable", "reason": str(error)})
            continue
        guard = qc.guard_evidence(fs, config)
        if not guard["passed"]:
            raise ValueError("Filter guard test failed; revise before freeze and outcome analysis")
        detected = qc.detect_artifacts(channels, fs, ranges, config)
        rows = qc.window_decisions(person, blocks, channels, fs, detected, p, config)
        selected = report.select_examples(rows, config)
        plots.extend(report.diagnostic_plots(output, person, channels, fs, detected, selected))
        examples.extend(selected)
        all_rows.extend(rows)
        intervals[person] = detected["intervals"]
        subjects.append({"participant_id": person, "status": "available", "sample_rate_hz": fs,
                         "samples": detected["samples"], "source_channels": header["labels"],
                         "source_unit": "uV", "internal_unit": "V", "header_size_check": True,
                         "log_sha256": log_hash, "blocks": blocks,
                         "filter_spec": detected["filter_spec"], "guard_evidence": guard,
                         "interval_statistics": interval_summary(detected)})
        del channels, detected
    if len(all_rows) != 972 or len({r["window_id"] for r in all_rows}) != 972:
        raise ValueError("Expected exactly 972 unique windows, including unavailable blocks")
    for row in all_rows:
        keeps = [row["variants"][v]["keep"] for v in qc.VARIANTS]
        if keeps != sorted(keeps):
            raise ValueError("Nonmonotonic threshold retention")
    with (output / "qc_windows.jsonl").open("w") as stream:
        for row in all_rows:
            stream.write(json.dumps(row, allow_nan=False, sort_keys=True) + "\n")
    pilot.write_json(output / "qc_intervals.json", intervals)
    pilot.write_json(output / "review_selection.json", {"seed": config["review_seed"], "examples": examples, "plots": plots})
    summary = report.audit_summary(all_rows, subjects, p, config)
    summary["execution"] = execution(started)
    pilot.write_json(output / "qc_summary.json", summary)
    report.write_audit(output, summary, plots)
    pilot.write_json(output / "visual_review.json", {"status": "pending", "reviewed_files": [], "notes": [],
                                                    "purpose": "check_implementation_not_optimize_masks_or_assign_gold_labels"})
    validate_hashes(ROOT, protected)
    pilot.write_json(output / "audit_seal.json", {
        "completed_at_utc": now(),
        "artifacts_sha256": {f.name: pilot.sha256(f) for f in sorted(output.iterdir())
                             if f.is_file() and f.name != "visual_review.json"}})
    print(json.dumps({"execution": summary["execution"], "variants": summary["variants"]}, indent=2), flush=True)


def run_tests(output):
    """Public discover runs all legacy suites and the new synthetic fixtures offline."""
    command = [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-p", "test_*.py", "-v"]
    process = subprocess.run(command, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    (output / "tests.log").write_text(process.stdout)
    import re
    match = re.search(r"Ran (\d+) tests? in", process.stdout)
    skipped = "skipped=" in process.stdout
    passed = process.returncode == 0 and match is not None and not skipped
    result = {"command": "python -m unittest discover -s tests -p test_*.py -v",
              "passed": passed, "tests_run": int(match.group(1)) if match else 0,
              "skipped": skipped, "returncode": process.returncode, "log_sha256": pilot.sha256(output / "tests.log"),
              "code_sha256": {name: pilot.sha256(ROOT / name) for name in CODE}, "completed_at_utc": now()}
    pilot.write_json(output / "test_verification.json", result)
    if not passed:
        raise ValueError("Tests failed or skipped; see tests.log. No freeze written.")
    return result


def freeze(data, output):
    output = protect_output(output)
    if (output / "protocol_freeze.json").exists():
        raise ValueError("Already frozen; use a new revision for changes")
    if (output / "results.json").exists():
        raise ValueError("Cannot freeze after outcome analysis")
    validate_hashes(output, read_json(output / "audit_seal.json")["artifacts_sha256"])
    manifest = read_json(output / "input_manifest.json")
    validate_hashes(ROOT, manifest["protected_sha256"])
    validate_hashes(ROOT, manifest["code_sha256"])
    validate_hashes(data, manifest["source_sha256"])
    if read_json(output / "protocol.json") != qc.default_protocol():
        raise ValueError("Configuration changed since audit; new revision required")
    review = read_json(output / "visual_review.json")
    expected_plots = {p["file"] for p in read_json(output / "review_selection.json")["plots"]}
    if review["status"] != "reviewed" or set(review["reviewed_files"]) != expected_plots or not review["notes"]:
        raise ValueError("Complete the blinded diagnostic review before freeze")
    if not all(s.get("guard_evidence", {"passed": True})["passed"] for s in read_json(output / "qc_summary.json")["subjects"]):
        raise ValueError("Invalid filter guard")
    test_result = run_tests(output)
    artifacts = {p.name: pilot.sha256(p) for p in sorted(output.iterdir()) if p.is_file()}
    pilot.write_json(output / "protocol_freeze.json", {
        "revision": "assr2_qc_v1", "frozen_at_utc": now(), "artifacts_sha256": artifacts,
        "source_sha256": manifest["source_sha256"], "protected_sha256": manifest["protected_sha256"],
        "code_sha256": manifest["code_sha256"], "tests_run": test_result["tests_run"],
        "versions": versions(), "scope": "development_masks_frozen_before_new_QC_outcomes_not_prospective_preregistration"})
    print(f"Frozen {len(artifacts)} artifacts after {test_result['tests_run']} passing tests", flush=True)


def verify_freeze(data, output):
    frozen = read_json(output / "protocol_freeze.json")
    validate_hashes(output, frozen["artifacts_sha256"])
    validate_hashes(ROOT, frozen["code_sha256"])
    validate_hashes(ROOT, frozen["protected_sha256"])
    validate_hashes(data, frozen["source_sha256"])
    if frozen.get("revision") not in (None, qc.default_protocol()["revision"]):
        raise ValueError("Unsupported frozen revision")
    current = versions()
    for package in ("numpy", "scipy", "mne", "matplotlib"):
        if current[package] != frozen["versions"][package]:
            raise ValueError(f"Frozen dependency version mismatch: {package}")
    return frozen


def analyze(data, output):
    started = time.monotonic()
    output = protect_output(output)
    if any((output / name).exists() for name in ("results.json", "verification.json", "README.md")):
        raise ValueError("Results already exist; use a new output revision, do not overwrite")
    verify_freeze(data, output)
    config = read_json(output / "protocol.json")
    p, _ = pilot.load_protocol(PILOT / "protocol.json")
    original = read_json(PILOT / "results.json")
    summary = read_json(output / "qc_summary.json")
    windows = [json.loads(line) for line in (output / "qc_windows.jsonl").read_text().splitlines()]
    rows, differences = [], []
    for person in config["participants"]:
        print(f"Measure original retained samples: {person}", flush=True)
        info = next(s for s in summary["subjects"] if s["participant_id"] == person)
        if info["status"] != "available":
            blocks, _ = pilot.read_log(data / "data_log.zip", person, p)
            channels = None
        else:
            channels, fs, ranges, _ = qc.read_source(data / f"assr2_{person}.bdf")
            blocks = info["blocks"]
        for block in blocks:
            decisions = sorted([w for w in windows if w["participant_id"] == person and w["block"] == block["block"]], key=lambda w: w["window"])
            for channel in ("Fz", "FCz"):
                spectra = [None] * p["eeg_windows_per_block"]
                start, stop = decisions[0]["start_sample"], decisions[-1]["stop_sample"]
                if channels is not None and start is not None and stop <= len(channels[channel]):
                    x = channels[channel][start:stop] - channels["Nz"][start:stop]
                    clipped = np.zeros(len(x), dtype=bool)
                    for c in (channel, "Nz"):
                        lo, hi = ranges[c]
                        clipped |= (channels[c][start:stop] <= lo) | (channels[c][start:stop] >= hi)
                    spectra = qc.window_spectra(x, clipped, fs, block["rate_hz"], p)
                for variant in ("original_all", *qc.VARIANTS):
                    keep = [True] * len(decisions) if variant == "original_all" else [w["variants"][variant]["keep"] for w in decisions]
                    result = qc.aggregate_windows(spectra, keep, 1 if variant == "original_all" else config["minimum_clean_windows"])
                    if variant == "original_all" and channels is not None:
                        previous = next(r for r in original["measurements"] if r["participant_id"] == person
                                        and r["channel"] == channel and r["block"] == block["block"])
                        if previous["status"] != result["status"]:
                            raise ValueError("Original pilot status regression")
                        for key in ("valid_windows", "target_psd_uv2_per_hz", "noise_psd_uv2_per_hz", "target_snr_db",
                                    "mean_window_target_peak_amplitude_uv", "within_block_phase_consistency"):
                            a, b = previous.get(key), result.get(key)
                            if (a is None) != (b is None) or (a is not None and not np.isclose(a, b, rtol=1e-10, atol=1e-10)):
                                raise ValueError(f"Original pilot numerical regression: {person}/{block['block']}/{channel}/{key}")
                        if result["target_snr_db"] is not None:
                            differences.append(abs(previous["target_snr_db"] - result["target_snr_db"]))
                    rows.append({"participant_id": person, "channel": channel, "block": block["block"],
                                 "rate_hz": block["rate_hz"], "load": block["load"], "variant": variant, **result})
        del channels
    conditions = qc.summarize_conditions(rows, p, config)
    result = {"revision": config["revision"], "participants": config["participants"], "rates_hz": p["rates_hz"],
              "protocol_sha256": pilot.sha256(output / "protocol.json"),
              "protocol_freeze_sha256": pilot.sha256(output / "protocol_freeze.json"),
              "mask_sha256": pilot.sha256(output / "qc_windows.jsonl"), "measurements": rows,
              "condition_summary": conditions, "matched_comparisons": qc.matched_comparisons(conditions, p),
              "oracle": {"compared_channel_blocks": len(differences), "max_abs_snr_difference_db": max(differences, default=0.)},
              "execution": execution(started), "versions": versions(),
              "confirmatory_holdout_opened": False, "promotion_allowed": False,
              "absolute_acoustic_phase": None, "cross_trial_itpc": None}
    # Timing covers source verification and measurement; report rendering is separate.
    verify_freeze(data, output)
    result["execution"] = execution(started)
    pilot.write_json(output / "results.json", result)
    report.final_report(output, result, summary)
    pilot.write_json(output / "verification.json", {
        "recorded_at_utc": now(), "tests": read_json(output / "test_verification.json"),
        "oracle": result["oracle"], "original_artifacts_unchanged": True,
        "unique_time_windows": len(windows), "channel_windows": 2 * len(windows), "physical_blocks": 54,
        "all_variants_reported": True, "threshold_retention_monotonic": True,
        "blinded_review": "visual_review.json", "execution": result["execution"],
        "artifacts_sha256": {p.name: pilot.sha256(p) for p in sorted(output.iterdir()) if p.is_file()},
        "confirmatory_holdout_opened": False, "promotion_allowed": False})
    print(json.dumps({"oracle": result["oracle"], "execution": result["execution"]}, indent=2), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("audit", "freeze", "analyze"))
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    {"audit": audit, "freeze": freeze, "analyze": analyze}[args.action](args.data.resolve(), args.output)


if __name__ == "__main__":
    main()
