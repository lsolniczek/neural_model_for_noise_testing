"""Frozen three-person ASSR2 technical pilot, not confirmatory validation."""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import io
import json
from pathlib import Path
import time
import zipfile

import numpy as np
from scipy import signal

RATE_NAMES = {"20Hz_AM": 20.48, "40Hz_AM": 40.96, "80Hz_AM": 81.92}
BLOCK_TTL = {62: 20.48, 61: 40.96, 59: 81.92}
VISUAL_TTL = {1: "no", 2: "low", 34: "low", 4: "high", 36: "high"}


def sha256(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(2**20), b""):
            h.update(block)
    return h.hexdigest()


def write_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")


def load_protocol(path):
    path = Path(path)
    p = json.loads(path.read_text())
    frozen = json.loads(path.with_name("protocol_freeze.json").read_text())
    amendment = json.loads(path.with_name("metadata_amendment.json").read_text())
    if sha256(path) != frozen["protocol_sha256"] or sha256(path) != amendment["protocol_sha256"]:
        raise ValueError("Frozen protocol hash mismatch")
    if p["participants"] != ["fp05", "fp06", "fp07"]:
        raise ValueError("Unsupported pilot selection")
    return p, amendment


def read_log(archive_path, participant, p):
    name = f"fp_{int(participant[2:])}.txt"
    with zipfile.ZipFile(archive_path) as archive:
        data = archive.read(name)
    rows = list(csv.DictReader(io.StringIO(data.decode("utf-8-sig")), delimiter="\t"))
    groups = collections.defaultdict(list)
    for row in rows:
        if int(row["fp"]) != int(participant[2:]):
            raise ValueError("Participant/log mismatch")
        groups[int(row["block_nr"])].append(row)
    if sorted(groups) != list(range(1, p["expected_blocks_per_participant"] + 1)):
        raise ValueError("Unexpected log blocks")
    blocks = []
    for number, trials in sorted(groups.items()):
        if len(trials) != 247 or [int(t["trial_nr"]) for t in trials] != list(range(1, 248)):
            raise ValueError("Unexpected visual log trials")
        tone, load = trials[0]["tone"], trials[0]["load"]
        if any(t["tone"] != tone or t["load"] != load for t in trials):
            raise ValueError("Inconsistent block log")
        rate = RATE_NAMES[tone.removesuffix("_inv")]
        if any(BLOCK_TTL.get((~int(t["tone_trigger"])) & 63) != rate for t in trials):
            raise ValueError("Log tone/code mismatch")
        blocks.append({"block": number, "rate_hz": rate, "load": load,
                       "carrier_inverted": tone.endswith("_inv"), "visual_trials": trials})
    counts = collections.Counter((b["rate_hz"], b["load"]) for b in blocks)
    expected = {(r, load): p["expected_blocks_per_rate_load"] for r in p["rates_hz"]
                for load in ("no", "low", "high")}
    if dict(counts) != expected:
        raise ValueError("Log condition balance mismatch")
    return blocks, hashlib.sha256(data).hexdigest()


def rising_edges(mask):
    mask = np.asarray(mask, dtype=bool)
    return np.flatnonzero(mask & np.r_[False, ~mask[:-1]])


def decode_blocks(status, fs, logs, p):
    status = np.asarray(status, dtype=np.int64) & 65535
    ttl = (status >> 10) & 63
    changed = np.r_[False, ttl[1:] != ttl[:-1]]
    starts = np.flatnonzero(changed & np.isin(ttl, list(BLOCK_TTL)))
    if len(starts) != len(logs):
        raise ValueError(f"BDF/log block count mismatch: {len(starts)} / {len(logs)}")
    edges = {key: rising_edges((status & bit) != 0) for key, bit in [("left", 16), ("right", 32)]}
    visual = np.flatnonzero(changed & np.isin(ttl, list(VISUAL_TTL)))
    result = []
    for index, (start, log) in enumerate(zip(starts, logs)):
        if BLOCK_TTL[int(ttl[start])] != log["rate_hz"]:
            raise ValueError("BDF/log rate sequence mismatch")
        stop = int(starts[index + 1]) if index + 1 < len(starts) else len(status)
        onsets = {}
        for key, values in edges.items():
            candidates = values[(values >= start) & (values <= start + p["audio_onset_search_seconds"] * fs)]
            onsets[key] = int(candidates[0]) if len(candidates) else None
        present = [v for v in onsets.values() if v is not None]
        onset = min(present) if present else None
        ve = visual[(visual > start) & (visual < stop)]
        expected = [(~int(t["trigger"])) & 63 for t in log["visual_trials"]]
        visual_match = len(ve) == len(expected) and np.array_equal(ttl[ve], expected)
        timing = None
        if visual_match:
            log_t = np.array([float(t["trial_start"]) for t in log["visual_trials"]])
            eeg_t = ve / fs
            drift = (eeg_t[-1] - eeg_t[0]) - (log_t[-1] - log_t[0])
            timing = {"log_vs_eeg_visual_span_difference_ms": float(drift * 1000),
                      "scope": "visual_trigger_clock_check_not_audio_clock_calibration"}
        row = {k: v for k, v in log.items() if k != "visual_trials"}
        row.update({"trigger_sample": int(start), "audio_sample": onset,
                    "audio_left_sample": onsets["left"], "audio_right_sample": onsets["right"],
                    "audio_delay_ms": (onset - int(start)) / fs * 1000 if onset is not None else None,
                    "next_block_or_recording_end_sample": stop,
                    "visual_event_count": len(ve), "visual_log_matches": bool(visual_match),
                    "visual_clock_check": timing,
                    "timing_status": "recorded_audio_edge_not_calibrated_acoustic_phase" if present else "missing_audio_edge",
                    "audio_rising_edges_in_block": {key: int(np.sum((v >= start) & (v < stop))) for key, v in edges.items()}})
        result.append(row)
    return result


def bdf_header(path):
    with Path(path).open("rb") as stream:
        fixed = stream.read(256)
        if fixed[:8] != b"\xffBIOSEMI":
            raise ValueError("Expected BioSemi BDF")
        header_bytes, records = int(fixed[184:192]), int(fixed[236:244])
        duration, n = float(fixed[244:252]), int(fixed[252:256])
        fields, channels = {}, stream.read(n * 256)
    at = 0
    for key, width in [("labels", 16), ("transducers", 80), ("units", 8), ("physical_min", 8),
                       ("physical_max", 8), ("digital_min", 8), ("digital_max", 8),
                       ("prefilter", 80), ("samples_per_record", 8), ("reserved", 32)]:
        fields[key] = [channels[at + i * width:at + (i + 1) * width].decode("latin1").strip() for i in range(n)]
        at += n * width
    expected = header_bytes + records * 3 * sum(map(int, fields["samples_per_record"]))
    if header_bytes != 256 * (n + 1) or records <= 0 or Path(path).stat().st_size != expected:
        raise ValueError("BDF header/file size mismatch")
    if len(set(fields["labels"])) != n:
        raise ValueError("Duplicate BDF channels")
    return {"header_bytes": header_bytes, "records": records, "record_seconds": duration,
            "expected_file_bytes": expected, **fields}


def measure_windows(x, clipped, fs, rate, p):
    n = int(round(p["eeg_window_seconds"] * fs))
    if abs(n / fs - p["eeg_window_seconds"]) > 1e-10:
        raise ValueError("Nonintegral window sample count")
    index = int(round(rate * n / fs))
    if abs(index * fs / n - rate) > 1e-10:
        raise ValueError("Target is not an exact spectral bin")
    offsets = np.array(p["noise_bin_offsets"], dtype=int)
    w = signal.windows.hann(n, sym=False)
    spectra, phases, amplitudes, rejects = [], [], [], []
    flags = 0
    for k in range(p["eeg_windows_per_block"]):
        part = np.asarray(x[k * n:(k + 1) * n], dtype=float)
        reason = None
        if len(part) != n:
            reason = "incomplete"
        elif not np.isfinite(part).all():
            reason = "nonfinite"
        elif np.ptp(part) <= 1e-12:
            reason = "flat"
        elif np.any(clipped[k * n:(k + 1) * n]):
            reason = "adc_clipped"
        if reason:
            rejects.append({"window": k, "reason": reason})
            continue
        flags += int(np.ptp(part) * 1e6 > p["artifact_flag_peak_to_peak_uv"])
        ft = np.fft.rfft(signal.detrend(part, type="linear") * w)
        spectra.append(abs(ft)**2 * 2 / (fs * np.sum(w**2)))
        z = ft[index] * np.exp(-2j * np.pi * rate * (p["eeg_window_start_seconds"] + k * n / fs))
        phases.append(z / abs(z) if abs(z) > 0 else 0j)
        amplitudes.append(2 * abs(ft[index]) / w.sum() * 1e6)
    base = {"valid_windows": len(spectra), "expected_windows": p["eeg_windows_per_block"],
            "rejected_windows": rejects, "large_amplitude_flag_windows": flags,
            "independent_stimulus_blocks": 1, "absolute_acoustic_phase": None,
            "cross_trial_itpc": None}
    if not spectra:
        return {**base, "status": "no_valid_windows"}
    psd = np.mean(spectra, axis=0)
    target, noise = float(psd[index]), float(np.mean(psd[index + offsets]))
    if target <= 0 or noise <= 0:
        return {**base, "status": "undefined_spectral_ratio"}
    snr = float(10 * np.log10(target / noise))
    zmean = np.mean(phases)
    phase_valid = snr >= p["phase_minimum_snr_db"] and all(abs(z) > 0 for z in phases)
    return {**base, "status": "available", "target_snr_db": snr,
            "target_psd_uv2_per_hz": target * 1e12, "noise_psd_uv2_per_hz": noise * 1e12,
            "mean_window_target_peak_amplitude_uv": float(np.mean(amplitudes)),
            "within_block_phase_consistency": float(abs(zmean)) if phase_valid else None,
            "phase_status": "marker_locked_descriptive_only" if phase_valid else "low_snr",
            "spectrum_frequency_hz": (np.fft.rfftfreq(n, 1 / fs)[(index - 12):(index + 13)]).tolist(),
            "spectrum_psd_uv2_per_hz": (psd[(index - 12):(index + 13)] * 1e12).tolist()}


def reconstruct(rate, p, gain_db):
    fs = p["source_audio_sample_rate_hz"]
    t = np.arange(int(fs * p["source_audio_duration_seconds"])) / fs
    audio = np.sin(2 * np.pi * p["carrier_hz"] * t) * (1 - np.cos(2 * np.pi * rate * t))
    n = int(fs / 100)
    ramps = 0.5 * (1 - np.cos(2 * np.pi * np.arange(2 * n) / (2 * n - 1)))
    audio[:n] *= ramps[:n]
    audio[-n:] *= ramps[n:]
    audio *= 10**(gain_db / 20) / np.sqrt(np.mean(audio**2))
    return audio


def prepare_audio(p, amendment, cache, protocol_path):
    rows = []
    for rate in p["rates_hz"]:
        original = reconstruct(rate, p, amendment["model_gain_db_rms"])
        converted = signal.resample_poly(original, 160, 147, window=("kaiser", 5.0))
        audio = converted[:int(p["render_sample_rate_hz"] * p["render_seconds"])].astype("<f4")
        path = cache / f"reference_{rate:.2f}Hz.f32"
        audio.tofile(path)
        rows.append({"rate_hz": rate, "audio_file": path.name, "audio_sha256": sha256(path),
                     "source_duration_seconds": p["source_audio_duration_seconds"],
                     "source_rms_dbfs": float(20 * np.log10(np.sqrt(np.mean(original**2)))),
                     "resampled_rms_dbfs": float(20 * np.log10(np.sqrt(np.mean(audio.astype(float)**2)))),
                     "resampled_peak": float(np.max(abs(audio))),
                     "carrier_inversion_changes_envelope": False,
                     "model_supported": rate in p["model_rates_hz"]})
    manifest = {"revision": "assr2_pilot_audio_v1", "protocol_sha256": sha256(protocol_path),
                "amendment_sha256": sha256(Path(protocol_path).with_name("metadata_amendment.json")),
                "source_gain_status": amendment["source_gain_status"], "physical_spl": None,
                "digital_gain_db_rms": amendment["model_gain_db_rms"],
                "audio_origin": "reconstructed_shape_with_fixed_engineering_level_not_original_waveform",
                "conditions": rows}
    write_json(cache / "audio_manifest.json", manifest)
    return manifest


def analyze_subject(cache, participant, p):
    import mne
    path = cache / f"assr2_{participant}.bdf"
    header = bdf_header(path)
    logs, log_hash = read_log(cache / "data_log.zip", participant, p)
    required = [p["primary_channel"], p["sensitivity_channel"], p["reference_channel"], "Status"]
    if any(c not in header["labels"] for c in required):
        raise ValueError("Required channel missing")
    raw = mne.io.read_raw_bdf(path, include=required, preload=True, verbose="ERROR")
    fs = float(raw.info["sfreq"])
    status = raw.get_data(picks=["Status"])[0]
    blocks = decode_blocks(status, fs, logs, p)
    rows = []
    reference = raw.get_data(picks=[p["reference_channel"]])[0]
    clips = {}
    for channel in required[:-1]:
        i = header["labels"].index(channel)
        if header["units"][i] not in ("uV", "µV"):
            raise ValueError("Unexpected EEG source unit")
        values = raw.get_data(picks=[channel])[0]
        lo, hi = float(header["physical_min"][i]) * 1e-6, float(header["physical_max"][i]) * 1e-6
        clips[channel] = (values <= lo) | (values >= hi)
    for block in blocks:
        for channel in required[:2]:
            row = {"participant_id": participant, "channel": channel, **block}
            if block["audio_sample"] is None or not block["visual_log_matches"]:
                rows.append({**row, "status": "invalid_timing_or_log_alignment"})
                continue
            start = block["audio_sample"] + int(round(p["eeg_window_start_seconds"] * fs))
            n = int(round(p["eeg_window_seconds"] * p["eeg_windows_per_block"] * fs))
            end = start + n
            if end > block["next_block_or_recording_end_sample"]:
                rows.append({**row, "status": "incomplete_analysis_interval"})
                continue
            x = raw.get_data(picks=[channel], start=start, stop=end)[0] - reference[start:end]
            clipped = (clips[channel] | clips[p["reference_channel"]])[start:end]
            rows.append({**row, **measure_windows(x, clipped, fs, block["rate_hz"], p)})
    info = {"participant_id": participant, "bdf_sha256": sha256(path), "log_sha256": log_hash,
            "sample_rate_hz": fs, "samples": int(raw.n_times), "duration_seconds": raw.n_times / fs,
            "channels": header["labels"], "source_unit": "uV", "internal_unit": "V",
            "reference": p["reference_channel"], "header_size_check": True,
            "bdf_bytes": path.stat().st_size, "blocks": blocks}
    raw.close()
    return info, rows


def summarize(rows, p):
    summary = []
    for participant in p["participants"]:
        for channel in (p["primary_channel"], p["sensitivity_channel"]):
            for rate in p["rates_hz"]:
                for load in ("no", "low", "high"):
                    subset = [r for r in rows if r["participant_id"] == participant and r["channel"] == channel
                              and r["rate_hz"] == rate and r["load"] == load and r["status"] == "available"]
                    power = np.mean([r["target_psd_uv2_per_hz"] for r in subset]) if subset else None
                    noise = np.mean([r["noise_psd_uv2_per_hz"] for r in subset]) if subset else None
                    summary.append({"participant_id": participant, "channel": channel, "rate_hz": rate,
                                    "load": load, "complete_condition": len(subset) == 2,
                                    "available_blocks": len(subset), "independent_participants": 1,
                                    "snr_db": float(10 * np.log10(power / noise)) if subset else None,
                                    "artifact_flag_windows": sum(r["large_amplitude_flag_windows"] for r in subset),
                                    "valid_windows": sum(r["valid_windows"] for r in subset)})
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare-audio", "analyze"])
    parser.add_argument("--protocol", type=Path, required=True)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    p, amendment = load_protocol(args.protocol)
    args.output.mkdir(parents=True, exist_ok=True)
    if args.action == "prepare-audio":
        manifest = prepare_audio(p, amendment, args.data, args.protocol)
        write_json(args.output / "audio_manifest.json", manifest)
        print("Prepared shape reconstruction; physical and participant level remain unknown", flush=True)
        return
    import mne, scipy
    started = time.monotonic()
    download = json.loads((args.data / "download_manifest.json").read_text())
    if download["protocol_sha256"] != sha256(args.protocol):
        raise ValueError("Download/protocol mismatch")
    for entry in download["files"]:
        path = args.data / entry["member"]
        if path.stat().st_size != entry["bytes"] or sha256(path) != entry["sha256"]:
            raise ValueError("Downloaded source changed")
    # Require engineering model descriptors to exist before the first EEG analysis.
    model_path = args.output / "model_descriptors.json"
    if not model_path.is_file():
        raise ValueError("Run model descriptors before EEG outcome analysis")
    model = json.loads(model_path.read_text())
    if model["protocol_sha256"] != sha256(args.protocol):
        raise ValueError("Model/protocol mismatch")
    subjects, rows = [], []
    for participant in p["participants"]:
        print(f"Analyzing {participant}", flush=True)
        info, measurements = analyze_subject(args.data, participant, p)
        subjects.append(info)
        rows.extend(measurements)
    result = {"revision": p["revision"], "scope": p["statistical_scope"],
              "protocol_sha256": sha256(args.protocol),
              "amendment_sha256": sha256(args.protocol.with_name("metadata_amendment.json")),
              "source_integrity": download, "subjects": subjects, "measurements": rows,
              "condition_summary": summarize(rows, p),
              "analysis_seconds": time.monotonic() - started,
              "versions": {"numpy": np.__version__, "scipy": scipy.__version__, "mne": mne.__version__},
              "analysis_code_sha256": sha256(__file__),
              "model_descriptors_sha256": sha256(model_path),
              "absolute_acoustic_phase": None, "confirmatory_holdout_opened": False,
              "promotion_allowed": False}
    write_json(args.output / "results.json", result)
    print(json.dumps(result["condition_summary"], indent=2), flush=True)


if __name__ == "__main__":
    main()
