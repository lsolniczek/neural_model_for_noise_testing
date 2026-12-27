#!/usr/bin/env python3
"""Offline P-12/P-05C component validation. Default workflow keeps holdout closed."""
from __future__ import annotations

import argparse
import json
import math
import random
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.calibration.grouped_validation import (
    bootstrap_mean, digest, fit_nested, grouped_folds, paired_comparison,
    predict, summarize_predictions, validate_splits,
)
from tools.public_eeg_benchmarks.p12_source import (
    audit_subject, extract_subject, inventory, rows, sha256,
)

FAMILIES = {"training_mean": [], "acoustic_only": ["acoustic_power"],
            "linear_response": ["linear_power"], "candidate_dynamic": ["candidate_power"]}
LIMITATIONS = [
    "Only 40 Hz, one carrier, unknown physical level, no depth sweep or level-matched unmodulated control.",
    "Reconstructed stimulus; absolute audio timing and latency unavailable. Phase is marker-locked only.",
    "SET/TSV markers differ by up to one sample (4 ms); observed phase metrics are unavailable on this source.",
    "Author-preprocessed EEG; source units unspecified; QC detects invalid/flat/incomplete epochs only.",
    "Two conditions with train-calibrated readouts cannot distinguish the competing response mechanisms.",
    "Sequential physical blocks are repeated measurements, not independent people; CI resamples people.",
    "Development CV is exploratory evidence; conditional bootstrap omits model-retraining uncertainty.",
    "No validation of clinical profiles, cognitive benefit, final preset score, or runtime promotion.",
    "This retrospective protocol is frozen for this run, not a prospective preregistration or a claim of no historical data access.",
]


def write_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n")


def load(path):
    return json.loads(Path(path).read_text())


def source_code_hashes():
    return {str(p.relative_to(ROOT)): sha256(p) for p in (
        Path(__file__).resolve(), ROOT / "tools/public_eeg_benchmarks/p12_source.py",
        ROOT / "tools/calibration/grouped_validation.py")}


def prepare(root, protocol_path, work):
    work.mkdir(parents=True, exist_ok=True)
    if (work / "preparation.json").exists():
        raise ValueError("Preparation already exists; do not silently redraw a participant holdout")
    protocol = load(protocol_path)
    inv = inventory(root, protocol)
    participant_rows = rows(root / "participants.tsv")
    excluded = protocol["excluded_metadata_participants"]
    if {r["participant_id"] for r in participant_rows if r["Group"] == "-"} != set(excluded):
        raise ValueError("Unexpected population metadata exclusions")
    ids = sorted(set(inv["source_participants"]) - set(excluded))
    random.Random(protocol["split_seed"]).shuffle(ids)
    held, dev = sorted(ids[:protocol["holdout_count"]]), sorted(ids[protocol["holdout_count"]:])
    split = {"split_schema_version": "p12_locked_participants_v1", "seed": protocol["split_seed"],
             "development_participants": dev, "holdout_participants": held,
             "excluded_participants": excluded,
             "folds": grouped_folds(dev, protocol["outer_folds"], protocol["split_seed"])}
    validate_splits([{"trial_id": p, "participant_id": p} for p in dev + held], split)
    # Only metadata and integrity are read for held-out participants.
    audits = [audit_subject(root, subject, protocol) for subject in inv["source_participants"]]
    prep = {"protocol_sha256": sha256(protocol_path), "inventory_digest": digest(inv),
            "split_digest": digest(split), "audit_digest": digest(audits),
            "prepared_at_utc": datetime.now(timezone.utc).isoformat(),
            "holdout_status": "closed_no_outcome_analysis", "source_code_hashes": source_code_hashes()}
    write_json(work / "source_inventory.json", inv)
    write_json(work / "source_audit.json", audits)
    write_json(work / "splits.json", split)
    write_json(work / "preparation.json", prep)
    return prep


def verify_preparation(root, protocol_path, work):
    protocol, prep, splits = load(protocol_path), load(work / "preparation.json"), load(work / "splits.json")
    if sha256(protocol_path) != prep["protocol_sha256"] or digest(splits) != prep["split_digest"]:
        raise ValueError("Frozen protocol/splits changed")
    if digest(load(work / "source_audit.json")) != prep["audit_digest"]:
        raise ValueError("Source audit changed")
    if digest(load(work / "source_inventory.json")) != prep["inventory_digest"]:
        raise ValueError("Source inventory changed")
    current = inventory(root, protocol)
    if digest(current) != prep["inventory_digest"]:
        raise ValueError("Source data changed after preparation")
    return protocol, prep, splits


def model_features(path, protocol_path):
    value = load(path)
    if (value["protocol_sha256"] != sha256(protocol_path)
            or value["revision"] != "p12_reconstructed_audio_bridge_v1"
            or value["candidate_snapshot"]["revision"] != "candidate_wc_ei_v1"):
        raise ValueError("Model bridge/protocol revision mismatch")
    conditions = value["conditions"]
    if len(conditions) != 2 or {r["condition"] for r in conditions} != {"Stimulus", "Rest"}:
        raise ValueError("Expected exactly Stimulus and Rest model responses")
    for r in conditions:
        for name in ("acoustic_power", "linear_power", "candidate_power"):
            if not math.isfinite(r["features"][name]) or r["features"][name] < 0:
                raise ValueError("Invalid model response descriptor")
    return {r["condition"]: r["features"] for r in conditions}


def condition_design(features):
    # With an affine readout each nonconstant scalar descriptor spans the same
    # two-condition contrast. Additional participants cannot create missing
    # stimulus levels or distinguish mechanisms on this design.
    deltas = {f: features["Stimulus"][names[0]] - features["Rest"][names[0]]
              for f, names in FAMILIES.items() if names}
    varying = [name for name, delta in deltas.items() if delta != 0]
    return {"distinct_stimulus_conditions": len(features), "maximum_design_rank_including_intercept": 2,
            "feature_deltas": deltas, "nonconstant_families": varying,
            "affine_readouts_have_equivalent_condition_span": len(varying) == len(deltas),
            "individual_predictors_available": False,
            "interpretation": "mechanisms_not_identifiable_from_two_condition_calibrated_readouts"}


def extract(root, work, ids, protocol, features):
    measurements, exclusions, phase = [], [], []
    for audit in load(work / "source_audit.json"):
        if audit["participant_id"] not in ids:
            continue
        measured, excluded, phases = extract_subject(root, audit, protocol)
        for r in measured:
            r.update(features[r["condition"]])
        measurements.extend(measured)
        exclusions.extend(excluded)
        phase.extend(phases)
    if {r["participant_id"] for r in measurements} != set(ids):
        raise ValueError("A participant has no usable epochs; report/revise development protocol explicitly")
    return measurements, exclusions, phase


def fit_models(training, protocol):
    return {family: fit_nested(training, features, protocol["primary_outcome"],
                              alphas=protocol["ridge_alphas"], folds=protocol["inner_folds"],
                              seed=protocol["split_seed"])
            for family, features in FAMILIES.items()}


def predict_models(models, test, fold):
    return [{"model_family": family, "participant_id": r["participant_id"], "trial_id": r["trial_id"],
             "condition": r["condition"], "fold_id": fold, "channel": r["channel"],
             "y_true": r[model["outcome"]], "y_pred": predict(model, r)}
            for family, model in models.items() for r in test]


def paired_stimulus_effect(measurements, protocol):
    pairs = defaultdict(dict)
    for r in measurements:
        pairs[r["pair_id"]][r["condition"]] = r
    by_pid = defaultdict(list)
    for pair in pairs.values():
        if set(pair) == {"Stimulus", "Rest"}:
            a, b = pair["Stimulus"], pair["Rest"]
            by_pid[a["participant_id"]].append(a[protocol["primary_outcome"]] - b[protocol["primary_outcome"]])
    vals = [mean(by_pid[p]) for p in sorted(by_pid)]
    lo, hi = bootstrap_mean(vals, protocol["split_seed"], protocol["bootstrap_count"])
    return {"mean_stimulus_minus_silence_snr_db": mean(vals) if vals else None,
            "ci95_low": lo, "ci95_high": hi, "participants": len(vals),
            "complete_pairs": sum(map(len, by_pid.values())), "control_kind": protocol["control_kind"]}


def evaluate(measurements, splits, protocol, frozen=None):
    predictions, fits, summaries, contrasts = [], [], {}, {}
    for channel in (protocol["primary_channel"], protocol["sensitivity_channel"]):
        channel_rows = [r for r in measurements if r["channel"] == channel]
        if not channel_rows:
            raise ValueError(f"No usable data in {channel}")
        if frozen is None:
            for fold in splits["folds"]:
                training = [r for r in channel_rows if r["participant_id"] in fold["train_participants"]]
                test = [r for r in channel_rows if r["participant_id"] in fold["test_participants"]]
                if not training or not test:
                    raise ValueError("Empty development train/test support")
                models = fit_models(training, protocol)
                fits.append({"channel": channel, "fold_id": fold["fold_id"], "models": models})
                predictions.extend(predict_models(models, test, fold["fold_id"]))
        else:
            predictions.extend(predict_models(frozen[channel], channel_rows, "locked_holdout"))
        subset = [r for r in predictions if r["channel"] == channel]
        summaries[channel] = {family: summarize_predictions([r for r in subset if r["model_family"] == family],
                                  protocol["split_seed"], protocol["bootstrap_count"]) for family in FAMILIES}
        contrasts[channel] = {baseline: paired_comparison(
            [r for r in subset if r["model_family"] == "candidate_dynamic"],
            [r for r in subset if r["model_family"] == baseline],
            protocol["split_seed"], protocol["bootstrap_count"])
            for baseline in ("training_mean", "acoustic_only", "linear_response")}
    return {"predictions": predictions, "fits": fits, "metrics": summaries, "model_comparisons": contrasts,
            "stimulus_silence_effect": {c: paired_stimulus_effect([r for r in measurements if r["channel"] == c], protocol)
                                       for c in (protocol["primary_channel"], protocol["sensitivity_channel"])}}


def promotion_decision(report, protocol):
    primary = report["model_comparisons"][protocol["primary_channel"]]
    superiority = all(primary[name]["ci95_low"] is not None
                      and primary[name]["ci95_low"] > protocol["promotion"]["minimum_paired_mae_improvement_ci_low"]
                      for name in ("acoustic_only", "linear_response"))
    return {"promoted": False, "candidate_superiority": superiority,
            "evaluation_is_holdout": report["evaluation_set"] == "locked_holdout",
            "stimulus_coverage_sufficient": False, "audio_timing_verified": False,
            "mechanism_identifiable": False, "reason": "ds005048_single_rate_reconstructed_audio_insufficient_for_promotion",
            "preset_efficacy_validated": False}


def report_markdown(report, protocol):
    primary = protocol["primary_channel"]
    effect = report["stimulus_silence_effect"][primary]
    lines = ["# P-12 / P-05C — ds005048", "", f"Evaluation: `{report['evaluation_set']}`.", "",
             f"Source participants: 35; evaluated: {report['participant_count']}; holdout: `{report['holdout_status']}`.", "",
             "Primary endpoint: Fz 40 Hz SNR (dB); equal weight per participant.", "",
             "| Model | MAE dB | 95% CI |", "|---|---:|---|"]
    for family, m in report["metrics"][primary].items():
        lines.append(f"| {family} | {m['mae']:.4f} | [{m['mae_ci95_low']:.4f}, {m['mae_ci95_high']:.4f}] |")
    lines += ["", f"Stimulus minus silence SNR: {effect['mean_stimulus_minus_silence_snr_db']:.4f} dB "
              f"(95% CI [{effect['ci95_low']:.4f}, {effect['ci95_high']:.4f}]).", "",
              "| Baseline | Candidate MAE improvement (dB) | Paired 95% CI |",
              "|---|---:|---|"]
    for name, c in report["model_comparisons"][primary].items():
        lines.append(f"| {name} | {c['mae_improvement']:.6f} | [{c['ci95_low']:.6f}, {c['ci95_high']:.6f}] |")
    lines += ["", "Promotion: **not permitted**. Detecting 40 Hz in human EEG is not evidence of an advantage of WC.", "",
              "## Limits", ""] + [f"- {s}" for s in LIMITATIONS]
    lines += ["", "Cz is sensitivity analysis, not a second opportunity to pass the primary endpoint.",
              "Full predictions, model coefficients, phase statuses, exclusions and provenance are in the JSON artifacts."]
    return "\n".join(lines) + "\n"


def consume_holdout(work, lock_digest):
    # Exclusive creation before reading any held-out outcome; failed runs also
    # consume the lock. Re-analysis cannot silently masquerade as a fresh test.
    path = work / "holdout_consumption.json"
    with path.open("x") as f:
        json.dump({"lock_digest": lock_digest, "started_utc": datetime.now(timezone.utc).isoformat(),
                   "status": "consumed_before_outcome_read"}, f, indent=2)


def verify_frozen_lock(work, prep, model_hash):
    path = work / "frozen_model.json"
    expected = (work / "frozen_model.sha256").read_text().strip()
    if sha256(path) != expected:
        raise ValueError("Frozen model checksum mismatch")
    lock = load(path)
    if (lock["preparation_digest"] != digest(prep) or lock["model_features_sha256"] != model_hash
            or lock["source_code_hashes"] != source_code_hashes()
            or lock["development_sha256"] != sha256(work / "development.json")):
        raise ValueError("Frozen evaluation artifacts changed")
    return lock


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "development", "freeze", "holdout"])
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--protocol", type=Path, default=ROOT / "benchmarks/p12/protocol.json")
    parser.add_argument("--work-dir", type=Path, required=True)
    parser.add_argument("--model-features", type=Path)
    args = parser.parse_args()
    work = args.work_dir
    if args.action == "prepare":
        prepare(args.source_root, args.protocol, work)
        print("Prepared verified source inventory and participant split; holdout outcomes unread.")
        return 0
    protocol, prep, splits = verify_preparation(args.source_root, args.protocol, work)
    if args.model_features is None:
        parser.error("--model-features required after preparation")
    features = model_features(args.model_features, args.protocol)
    model_hash = sha256(args.model_features)
    frozen = None
    if args.action == "holdout":
        lock = verify_frozen_lock(work, prep, model_hash)
        consume_holdout(work, digest(lock))
        frozen = lock["models"]
        ids = splits["holdout_participants"]
    else:
        if (work / "holdout_consumption.json").exists():
            raise ValueError("Holdout already consumed; development/freeze cannot silently start again")
        ids = splits["development_participants"]
    measurements, exclusions, phase = extract(args.source_root, work, ids, protocol, features)
    if args.action == "freeze":
        dev = load(work / "development.json")
        if (dev["model_features_sha256"] != model_hash or dev["preparation_digest"] != digest(prep)
                or dev["source_code_hashes"] != source_code_hashes()):
            raise ValueError("Development report differs from current model or evaluator")
        lock = {"preparation_digest": digest(prep), "model_features_sha256": model_hash,
                "development_sha256": sha256(work / "development.json"), "source_code_hashes": source_code_hashes(),
                "models": {c: fit_models([r for r in measurements if r["channel"] == c], protocol)
                           for c in (protocol["primary_channel"], protocol["sensitivity_channel"])}}
        with (work / "frozen_model.json").open("x") as f:
            json.dump(lock, f, indent=2, sort_keys=True, allow_nan=False)
        (work / "frozen_model.sha256").write_text(sha256(work / "frozen_model.json") + "\n")
        print("Readout frozen; holdout remains closed.")
        return 0
    report = evaluate(measurements, splits, protocol, frozen=frozen)
    report.update({"revision": "p12_empirical_component_v1", "dataset_id": protocol["dataset_id"],
                   "run_mode": "real_public_data", "provenance_status": "source_verified",
                   "evidence_category": "component_development_only" if frozen is None else "component_holdout_only",
                   "evaluation_set": "development_cv" if frozen is None else "locked_holdout",
                   "holdout_status": "closed" if frozen is None else "consumed",
                   "participant_count": len(ids), "preparation_digest": digest(prep),
                   "model_features_sha256": model_hash, "source_code_hashes": source_code_hashes(),
                   "limitations": LIMITATIONS, "exclusions": exclusions, "phase": phase})
    report["promotion_decision"] = promotion_decision(report, protocol)
    report["condition_design"] = condition_design(features)
    report["model_assr_status"] = {r["condition"]: r["assr"]["rates"][0]["status"]
                                   for r in load(args.model_features)["conditions"]}
    name = "development" if frozen is None else "holdout"
    write_json(work / f"{name}_measurements.json", measurements)
    report["measurements_sha256"] = sha256(work / f"{name}_measurements.json")
    write_json(work / f"{name}.json", report)
    (work / f"{name}.md").write_text(report_markdown(report, protocol))
    print(work / f"{name}.md")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, FileExistsError) as exc:
        raise SystemExit(str(exc))
