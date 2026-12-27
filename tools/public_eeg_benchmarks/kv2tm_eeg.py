"""Three-person development extraction; trial identities never enter QC."""
from __future__ import annotations

import json
from pathlib import Path
import tarfile

import numpy as np

from tools.public_eeg_benchmarks import kv2tm as analysis, kv2tm_source as source


def finite_list(values):
    return [float(v) if np.isfinite(v) else None for v in values]


def analyze_person(archive_path, participant, cache):
    meta = source.metadata(archive_path, participant)
    cache = Path(cache)
    cache.mkdir(parents=True, exist_ok=True)
    trials, blocks, spectra = [], [], []
    with tarfile.open(archive_path, "r:") as archive:
        entries = source.members(archive, participant)
        for block_index, name in enumerate(meta["blocks"], 1):
            print(f"Reading {participant} block {block_index}/5", flush=True)
            temporary = cache / f"{participant}_block{block_index}.f64"
            if temporary.exists():
                raise source.SourceError("Incomplete previous block cache exists; preserve or remove explicitly")
            info = source.read_block(archive.extractfile(entries[name]), temporary)
            data = np.memmap(temporary, dtype="<f8", mode="r", shape=(info["samples"], 11))
            mapping = [r for r in meta["trials"] if r["block"] == block_index]
            triggers, alignment = source.align_triggers(data, mapping)
            eeg = data[:, 2:]
            qc = source.qc_intervals(eeg)
            block_counts = {"technical_rejected": 0, "amplitude_rejected": 0}
            for ordinal, (trigger, row) in enumerate(zip(triggers, mapping)):
                if row["synchronization"]:
                    continue
                start, stop = int(trigger) + 1000, int(trigger) + 11000
                complete = start >= 0 and stop <= len(eeg)
                technical = not complete or source.overlaps(start, stop, qc, "technical")
                if complete and not np.isfinite(eeg[start:stop]).all():
                    technical = True
                amplitude = source.overlaps(start, stop, qc, "amplitude")
                z = None if technical else analysis.coefficients(eeg[start:stop].T)
                trials.append({**row, "ordinal_in_block": ordinal, "trigger_sample_zero_based": int(trigger),
                               "measurement_start": start, "measurement_stop": stop,
                               "technical_valid": not technical, "primary_valid": not technical and not amplitude,
                               "amplitude_flag": amplitude, "incomplete": not complete})
                spectra.append(np.full((9, 22), np.nan + 1j * np.nan) if z is None else z)
                block_counts["technical_rejected"] += int(technical)
                block_counts["amplitude_rejected"] += int(not technical and amplitude)
            blocks.append({"name": name, **info, "triggers": len(triggers), "alignment": alignment, **block_counts,
                           "ptp_threshold": finite_list(qc["threshold"]), "ptp_median": finite_list(qc["median"]),
                           "ptp_scaled_mad": finite_list(qc["scaled_mad"]),
                           "raw_measurement_samples_unchanged": True})
            # This is our own transient numeric conversion; the verified source TAR remains intact.
            del eeg, data
            temporary.unlink()
    z = np.asarray(spectra)
    np.savez_compressed(cache / f"{participant}_coefficients.npz", coefficients=z)
    return {"participant": participant, "role": "development", "metadata": meta,
            "source_integrity": source.verify_file(archive_path, source.record(f"{participant}.tar")),
            "blocks": blocks, "trials": trials, "measurements": aggregate(trials, z),
            "coefficients_sha256": source.sha256(cache / f"{participant}_coefficients.npz"),
            "expert_QC_validated": False, "source_amplitude_units": meta["amplitude_unit"],
            "absolute_audio_phase_available": False}


def aggregate(trials, z):
    if len(trials) != 300 or np.shape(z) != (300, 9, 22):
        raise source.SourceError("Expected 300 trials with fixed ROI and spectral bins")
    measurements = []
    for condition in range(1, 7):
        for level in range(1, 6):
            ids = [i for i, t in enumerate(trials) if t["condition"] == condition and t["level"] == level]
            if len(ids) != 10:
                raise source.SourceError("Each source condition requires exactly ten recorded trials")
            for variant, valid in (("primary", "primary_valid"), ("technical_only", "technical_valid")):
                kept = [i for i in ids if trials[i][valid]]
                for rate in analysis.FREQUENCIES:
                    measured = analysis.measurement(z[kept], rate) if kept else None
                    measurements.append({"condition": condition, "level": level, "depth": analysis.DEPTHS[level - 1],
                        "rate_hz": rate, "variant": variant, "available_trials": len(kept),
                        "complete": len(kept) >= 6 and measured is not None and measured["target_log_power"] is not None,
                        "measurement": measured,
                        "primary_stimulus": (condition == 1 and rate == 40.) or (condition == 4 and rate == 35.)})
    return measurements


def compare(people, features, design):
    result = {"participants": [p["participant"] for p in people], "scope": "development_pilot_no_neural_parameter_fit",
              "levels": {}, "confirmatory_holdout_opened": False, "promotion_allowed": False,
              "primary_level_db": 80., "human_accuracy": None, "confidence_model_is_true": None}
    complete_ids = []
    for person in people:
        primary = [r for r in person["measurements"] if r["primary_stimulus"] and r["variant"] == "primary"]
        if len(primary) == 10 and all(r["complete"] for r in primary):
            complete_ids.append(person["participant"])
    result["people_with_complete_primary_panel"] = complete_ids
    if set(complete_ids) != set(source.PARTICIPANTS) or len(people) != 3:
        result.update({"status": "descriptive_incomplete_people_or_conditions", "model_winner": None})
        return result
    for level in (77., 80., 83.):
        rows = [r for r in features["conditions"] if r["level_db"] == level]
        arrays, _ = analysis.matrices(rows)
        y = []
        for person in people:
            values = {(r["rate_hz"], r["depth"]): r["measurement"]["target_log_power"]
                      for r in person["measurements"] if r["primary_stimulus"] and r["variant"] == "primary"}
            y.append([values[(r["rate_hz"], r["depth"])] for r in rows])
        y = np.asarray(y)[None, ...]
        predictions = analysis.grouped_predictions(arrays, y, [r["depth"] for r in rows])
        errors = {k: np.abs(v[0] - y[0]) for k, v in predictions.items()}
        passed = design["levels"][str(int(level))]["engineering_discrimination_passed"]
        result["levels"][str(int(level))] = {"conditions": [{"rate_hz": r["rate_hz"], "depth": r["depth"]} for r in rows],
            "observed": y[0].tolist(), "held_out_predictions": {k: v[0].tolist() for k, v in predictions.items()},
            "MAE": {k: float(v.mean()) for k, v in errors.items()},
            "MAE_by_person": {k: v.mean(axis=1).tolist() for k, v in errors.items()},
            "MAE_by_condition": {k: v.mean(axis=0).tolist() for k, v in errors.items()},
            "engineering_discrimination_passed": passed, "model_winner": None,
            "interpretation": "exploratory_errors_not_final_validation" if passed else "descriptive_errors_no_model_ranking"}
    result["status"] = "exploratory_comparison" if design["levels"]["80"]["engineering_discrimination_passed"] else "descriptive_weak_model_discrimination"
    result["model_winner"] = None
    return result
