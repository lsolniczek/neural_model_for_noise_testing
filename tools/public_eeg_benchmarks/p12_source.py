"""Strict ds005048 SET/FDT reader and source verification for P-12.

Reads author-preprocessed data, not original acquisition data. Optional numpy,
scipy and h5py imports are delayed so statistics/manifest tests stay lightweight.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import re
import subprocess
from pathlib import Path

STEM = "task-40HzAuditoryEntrainment"


def sha256(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def rows(path):
    with Path(path).open(newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def subject_files(root, subject):
    stem = Path(root) / subject / "eeg" / f"{subject}_{STEM}"
    return {key: Path(str(stem) + suffix) for key, suffix in {
        "set": "_eeg.set", "fdt": "_eeg.fdt", "json": "_eeg.json",
        "events": "_events.tsv", "channels": "_channels.tsv"}.items()}


def verify_annex(path, pointer):
    match = re.search(r"SHA256E-s(\d+)--([a-f0-9]{64})\.", pointer)
    if not match or not path.is_file():
        raise ValueError(f"Missing file or unrecognized annex key: {path}")
    value = sha256(path)
    if path.stat().st_size != int(match[1]) or value != match[2]:
        raise ValueError(f"Annex size/hash mismatch: {path}")
    return value


def inventory(root, protocol):
    root = Path(root).resolve()
    def git(*args):
        return subprocess.check_output(["git", "-C", str(root), *args])
    if git("rev-parse", "HEAD").decode().strip() != protocol["source_commit"]:
        raise ValueError("Source commit differs from frozen protocol")
    participants = rows(root / "participants.tsv")
    ids = [r["participant_id"] for r in participants]
    if len(ids) != 35 or len(set(ids)) != 35:
        raise ValueError("Expected all 35 ds005048 source participants")
    paths = [root / p for p in ("participants.tsv", "participants.json", "dataset_description.json",
                                "README", f"{STEM}_events.json")]
    for subject in ids:
        paths.extend(subject_files(root, subject).values())
    hashes = {}
    for path in paths:
        rel = path.relative_to(root).as_posix()
        committed = git("show", f"{protocol['source_commit']}:{rel}")
        if path.suffix in (".fdt", ".set"):
            hashes[rel] = verify_annex(path, committed.decode())
        else:
            if path.read_bytes() != committed:
                raise ValueError(f"Source metadata differs from pinned commit: {rel}")
            hashes[rel] = sha256(path)
    return {"dataset_id": "ds005048", "source_commit": protocol["source_commit"],
            "source_files": hashes, "source_participants": ids,
            "integrity_status": "full_annex_and_git_metadata_verified",
            "source_processing": "author_preprocessed_eeg_not_raw_acquisition"}


def read_set(path):
    import h5py
    import numpy as np
    if h5py.is_hdf5(path):
        with h5py.File(path) as f:
            e = f["EEG"] if "EEG" in f else f
            scalar = lambda key: float(np.asarray(e[key]).squeeze())
            char = lambda obj: "".join(chr(int(x)) for x in np.asarray(obj).flatten())
            labels = [char(f[r]) for r in np.asarray(e["chanlocs"]["labels"]).flatten()]
            events = []
            latencies = np.asarray(e["event"]["latency"]).flatten()
            types = np.asarray(e["event"]["type"]).flatten()
            for latency, kind in zip(latencies, types):
                obj = f[kind]
                is_char = obj.attrs.get("MATLAB_class") in (b"char", "char")
                kind = char(obj) if is_char else str(int(np.asarray(obj).squeeze()))
                events.append({"sample": float(np.asarray(f[latency]).squeeze()), "value": kind})
            return {**{k: scalar(k) for k in ("nbchan", "pnts", "trials", "srate")},
                    "data": char(e["data"]), "channels": labels, "events": events}
    from scipy.io import loadmat
    m = loadmat(path, simplify_cells=True)
    e = m.get("EEG", m)
    def items(value):
        return [value] if isinstance(value, dict) else list(value)
    events = [{"sample": float(r["latency"]), "value": str(r["type"])} for r in items(e["event"])]
    return {**{k: float(e[k]) for k in ("nbchan", "pnts", "trials", "srate")},
            "data": str(e["data"]), "channels": [str(c["labels"]) for c in items(e["chanlocs"])],
            "events": events}


def audit_subject(root, subject, protocol):
    files = subject_files(root, subject)
    meta = read_set(files["set"])
    sidecar = json.loads(files["json"].read_text())
    channels = [r["name"] for r in rows(files["channels"])]
    fs = protocol["sample_rate_hz"]
    if (meta["trials"] != 1 or meta["srate"] != fs or sidecar["SamplingFrequency"] != fs
            or meta["nbchan"] != len(channels) or meta["channels"] != channels
            or len(set(channels)) != len(channels) or Path(meta["data"]).name != files["fdt"].name
            or meta["pnts"] != int(meta["pnts"])
            or files["fdt"].stat().st_size != int(meta["pnts"]) * len(channels) * 4):
        raise ValueError(f"SET/FDT/JSON/channel mismatch for {subject}")
    for name in (protocol["primary_channel"], protocol["sensitivity_channel"]):
        if name not in channels:
            raise ValueError(f"Missing frozen channel {name} for {subject}")
    if abs(float(sidecar["RecordingDuration"]) - meta["pnts"] / fs) > 1 / fs:
        raise ValueError(f"Recording duration mismatch for {subject}")
    events = rows(files["events"])
    if len(events) != len(meta["events"]):
        raise ValueError(f"SET/TSV event count mismatch for {subject}")
    previous = -1
    discrepancies = []
    for r, s in zip(events, meta["events"]):
        onset, sample, duration = float(r["onset"]), float(r["sample"]), float(r["duration"])
        if (not all(math.isfinite(x) for x in (onset, sample, duration)) or onset < 0 or duration <= 0
                or sample <= previous or abs(sample - (onset * fs + 1)) > 1e-6
                or abs(sample - s["sample"]) > protocol["maximum_marker_discrepancy_samples_for_power"]
                or float(r["value"]) != float(s["value"])
                or r["trial_type"] not in ("Stimulus", "Rest")
                or int(r["value"]) != {"Stimulus": 2, "Rest": 1}[r["trial_type"]]):
            raise ValueError(f"Invalid marker alignment for {subject}")
        previous = sample
        discrepancies.append(sample - s["sample"])
    return {"participant_id": subject, "samples": int(meta["pnts"]), "channels": channels,
            "sample_rate_hz": fs, "events": events, "set_metadata_verified": True,
            "event_sample_convention": "one_based_eeglab_sample_equals_onset_times_fs_plus_one",
            "set_tsv_marker_discrepancy_samples": discrepancies,
            "phase_timing_status": "exact_marker_agreement" if all(abs(d) < 1e-6 for d in discrepancies) else "marker_disagreement",
            "absolute_audio_sync": "unavailable"}


def measure_epoch(signal, protocol):
    import numpy as np
    from scipy.signal import welch
    x = np.asarray(signal, dtype=float)
    if not np.isfinite(x).all():
        raise ValueError("nonfinite_epoch")
    if np.ptp(x) <= 1e-12:
        raise ValueError("flat_epoch")
    fs = protocol["sample_rate_hz"]
    f, psd = welch(x, fs=fs, window="hann", nperseg=int(fs * protocol["psd_window_secs"]),
                   noverlap=0, detrend="constant", scaling="density")
    target = abs(f - protocol["target_hz"]) <= protocol["target_half_width_hz"]
    noise = np.zeros_like(f, dtype=bool)
    for lo, hi in protocol["noise_bands_hz"]:
        noise |= (f >= lo) & (f <= hi)
    target_mean, noise_mean = float(np.mean(psd[target])), float(np.mean(psd[noise]))
    if target_mean <= 0 or noise_mean <= 0:
        raise ValueError("undefined_spectral_ratio")
    # One complex phase per complete physical stimulus block, not per Welch window.
    w = 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(len(x)) / len(x))
    coeff = 2 * np.sum(w * (x - x.mean()) * np.exp(-2j * np.pi * protocol["target_hz"]
                                                   * np.arange(len(x)) / fs)) / w.sum()
    return {"target_snr_db": 10 * math.log10(target_mean / noise_mean),
            "target_power_source_units_squared": float(psd[target].sum() * (f[1] - f[0])),
            "phase_real": float(coeff.real), "phase_imag": float(coeff.imag),
            "welch_windows": len(x) // int(fs * protocol["psd_window_secs"])}


def phase_summary(measurements, protocol):
    import numpy as np
    z = np.array([complex(r["phase_real"], r["phase_imag"]) for r in measurements])
    result = {"physical_blocks": len(z), "event_locked_itpc": None, "event_locked_ppc": None,
              "absolute_latency_ms": None, "stimulus_response_plv": None,
              "scope": "marker_locked_descriptive_blocks_not_verified_audio_phase_or_independent_trials"}
    if len(z) < protocol["phase_minimum_trials"]:
        return dict(result, status="insufficient_physical_blocks")
    if any(abs(v) <= 1e-12 for v in z) or np.mean([r["target_snr_db"] for r in measurements]) < protocol["phase_minimum_snr_db"]:
        return dict(result, status="low_snr")
    itpc = float(abs(np.mean(z / abs(z))))
    return dict(result, status="available_marker_locked_only", event_locked_itpc=itpc,
                event_locked_ppc=(len(z) * itpc * itpc - 1) / (len(z) - 1))


def extract_subject(root, audit, protocol):
    import numpy as np
    subject = audit["participant_id"]
    data = np.memmap(subject_files(root, subject)["fdt"], dtype="<f4", mode="r",
                     shape=(audit["samples"], len(audit["channels"])))
    measurements, exclusions, phase = [], [], []
    for channel in (protocol["primary_channel"], protocol["sensitivity_channel"]):
        ci = audit["channels"].index(channel)
        for index, event in enumerate(audit["events"]):
            start = round((float(event["onset"]) + protocol["epoch_start_secs"]) * audit["sample_rate_hz"])
            end = round((float(event["onset"]) + protocol["epoch_end_secs"]) * audit["sample_rate_hz"])
            key = {"participant_id": subject, "trial_id": f"{subject}_{index:02d}_{channel}",
                   "channel": channel, "condition": event["trial_type"], "event_index": index,
                   "pair_id": f"{subject}_{index // 2:02d}_{channel}"}
            if end > len(data) or float(event["duration"]) < protocol["epoch_end_secs"]:
                exclusions.append(dict(key, reason="incomplete_epoch"))
                continue
            try:
                values = measure_epoch(data[start:end, ci], protocol)
            except ValueError as exc:
                exclusions.append(dict(key, reason=str(exc)))
                continue
            measurements.append(dict(key, **values))
        for condition in ("Stimulus", "Rest"):
            subset = [r for r in measurements if r["channel"] == channel and r["condition"] == condition]
            summary = phase_summary(subset, protocol)
            if audit["phase_timing_status"] != "exact_marker_agreement":
                summary.update(status="marker_disagreement", event_locked_itpc=None, event_locked_ppc=None)
            phase.append({"participant_id": subject, "channel": channel, "condition": condition, **summary})
    return measurements, exclusions, phase
