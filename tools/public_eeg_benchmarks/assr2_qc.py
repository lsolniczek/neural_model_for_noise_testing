"""ASSR2 QC: stimulus-blind detection and measurement of unchanged samples.

Intervals are half-open, in original recording samples. All amplitudes in the
detector are volts; thresholds in the protocol are microvolts. No model input.
"""
from __future__ import annotations

import collections
import copy
from pathlib import Path

import numpy as np
from scipy import ndimage, signal

from tools.public_eeg_benchmarks import assr2_pilot as pilot

RAW_CHANNELS = ("Fz", "FCz", "Nz", "Fpz", "Cheek")
REQUIRED = (*RAW_CHANNELS, "Status")
VARIANTS = ("strict", "primary", "lenient")


def default_protocol():
    return {
        "revision": "assr2_qc_v1", "participants": ["fp05", "fp06", "fp07"],
        "participant_role": "development_only_excluded_from_future_confirmatory_holdout",
        "scope": "descriptive_QC_no_model_fitting_or_promotion",
        "thresholds_uv": {"strict": {"eeg": 100., "eog": 150.},
                          "primary": {"eeg": 150., "eog": 200.},
                          "lenient": {"eeg": 200., "eog": 250.}},
        "detection_seconds": .5, "stride_seconds": .25,
        "interval_margin_seconds": .25, "flat_seconds": 1., "flat_ptp_uv": .1,
        "slow_flag_raw_ptp_uv": 150.,
        "filter": {"family": "butterworth", "N": 4, "eeg_highpass_hz": 1.,
                   "eog_bandpass_hz": [1., 10.], "method": "sosfiltfilt",
                   "padtype": "odd", "padding_seconds": 3., "guard_seconds": 5.,
                   "guard_test_relative_tolerance": .0001},
        "minimum_clean_windows": 9, "required_blocks_per_condition": 2,
        "review_seed": 20260922, "review_examples_per_group": 5,
        "review_stream": "numpy_SeedSequence_review_seed_then_numeric_participant_id",
        "window_policy": "18_original_6.25s_windows_starting_2s_after_recorded_audio_edge",
        "measurement_policy": "original_samples_Nz_reference_linear_detrend_periodic_Hann",
        "comparison_policy": "all_three_rates_complete_in_same_person_and_load",
        "mask_policy": "common_Fz_FCz_union_including_reference_and_auxiliary_failures",
        "threshold_selection": "fixed_before_new_QC_outcomes_no_search",
        "confirmatory_holdout_opened": False, "promotion_allowed": False,
    }


class SourceUnavailable(ValueError):
    """A source cannot provide trustworthy QC, rather than a clean recording."""


def read_source(path):
    """Validate the BDF header before MNE can normalize units or resample channels."""
    import mne
    h = pilot.bdf_header(Path(path))
    if not np.isfinite(h["record_seconds"]) or h["record_seconds"] <= 0:
        raise SourceUnavailable("invalid_record_duration")
    if any(h["labels"].count(c) != 1 for c in REQUIRED):
        raise SourceUnavailable("missing_or_duplicate_required_channel")
    rates, ranges = [], {}
    for c in REQUIRED:
        i = h["labels"].index(c)
        rates.append(int(h["samples_per_record"][i]) / h["record_seconds"])
        if c != "Status":
            if h["units"][i] not in ("uV", "µV"):
                raise SourceUnavailable(f"unexpected_source_unit:{c}")
            lo, hi = float(h["physical_min"][i]) * 1e-6, float(h["physical_max"][i]) * 1e-6
            if not np.isfinite([lo, hi]).all() or lo >= hi:
                raise SourceUnavailable(f"invalid_ADC_range:{c}")
            if int(h["digital_min"][i]) >= int(h["digital_max"][i]):
                raise SourceUnavailable(f"invalid_digital_range:{c}")
            ranges[c] = (lo, hi)
    if len(set(rates)) != 1 or rates[0] <= 2 * 81.92:
        raise SourceUnavailable("invalid_or_mismatched_sample_rates")
    raw = mne.io.read_raw_bdf(path, include=list(REQUIRED), preload=True, verbose="ERROR")
    # One owned matrix, then views: do not keep both preload and get_data copies.
    data = raw.get_data(picks=list(REQUIRED))
    fs = float(raw.info["sfreq"])
    raw.close()
    if fs != rates[0] or data.shape[1] != h["records"] * int(fs * h["record_seconds"]):
        raise SourceUnavailable("missing_samples_or_resampling")
    return {c: data[i] for i, c in enumerate(REQUIRED)}, fs, ranges, h


def runs(mask):
    edges = np.diff(np.r_[False, np.asarray(mask, dtype=bool), False].astype(np.int8))
    return list(zip(np.flatnonzero(edges == 1).tolist(), np.flatnonzero(edges == -1).tolist()))


def union_intervals(intervals):
    result = []
    for start, stop in sorted(intervals):
        if stop <= start:
            continue
        if result and start <= result[-1][1]:
            result[-1][1] = max(stop, result[-1][1])
        else:
            result.append([int(start), int(stop)])
    return result


def merge_causes(events):
    """Merge only equal causes; overlapping different causes retain their extent."""
    groups = collections.defaultdict(list)
    for e in events:
        groups[(e["reason"], e["channel"], e["qc_unavailable"])].append((e["start"], e["stop"]))
    result = []
    for (reason, channel, unavailable), spans in sorted(groups.items()):
        result.extend({"start": a, "stop": b, "reason": reason, "channel": channel,
                       "qc_unavailable": unavailable} for a, b in union_intervals(spans))
    return sorted(result, key=lambda e: (e["start"], e["stop"], e["reason"], e["channel"]))


def filter_spec(fs, config):
    f = config["filter"]
    eeg = signal.butter(f["N"], f["eeg_highpass_hz"], btype="highpass", fs=fs, output="sos")
    eog = signal.butter(f["N"], f["eog_bandpass_hz"], btype="bandpass", fs=fs, output="sos")
    return {"eeg_sos": eeg.tolist(), "eog_sos": eog.tolist(), "sample_rate_hz": fs,
            "N": f["N"], "eeg_single_pass_order": f["N"],
            "eeg_forward_backward_order": 2 * f["N"],
            "eog_single_pass_order": 2 * f["N"], "eog_forward_backward_order": 4 * f["N"],
            "padtype": f["padtype"], "padlen_samples": round(fs * f["padding_seconds"]),
            "guard_samples": round(fs * f["guard_seconds"])}


def guard_evidence(fs, config):
    """Quantify impulse/step tails of the exact two-pass filters before freezing."""
    spec = filter_spec(fs, config)
    n = round(fs * 40)
    center, guard = n // 2, spec["guard_samples"]
    tails = {}
    for name in ("eeg", "eog"):
        for kind in ("impulse", "step"):
            x = np.zeros(n)
            if kind == "impulse":
                x[center] = 1
            else:
                x[center:] = 1
            y = signal.sosfiltfilt(spec[name + "_sos"], x,
                                 padtype=spec["padtype"], padlen=spec["padlen_samples"])
            outside = np.r_[y[:center - guard], y[center + guard:]]
            tails[name + "_" + kind] = float(np.max(abs(outside)))
    tolerance = config["filter"]["guard_test_relative_tolerance"]
    return {"unit_input_maximum_absolute_tail": tails, "tolerance": tolerance,
            "passed": all(t <= tolerance for t in tails.values()),
            "interpretation": "relative_to_unit_input_not_a_guarantee_for_arbitrary_signal_amplitudes"}


def flat_intervals(x, fs, config):
    n = round(fs * config["flat_seconds"])
    if len(x) < n:
        return []
    # Causal sliding extrema, O(samples), includes flat spans off the 0.25s grid.
    finite = np.isfinite(x)
    hi = ndimage.maximum_filter1d(np.where(finite, x, np.inf), n,
                                 origin=(n - 1) // 2, mode="constant", cval=np.inf)
    lo = ndimage.minimum_filter1d(np.where(finite, x, -np.inf), n,
                                 origin=(n - 1) // 2, mode="constant", cval=-np.inf)
    hit = hi - lo <= config["flat_ptp_uv"] * 1e-6
    return union_intervals((a - n + 1, b) for a, b in runs(hit))


def detect_artifacts(channels, fs, ranges, config):
    """No block labels, frequency, SNR or model arguments are accepted here."""
    if any(c not in channels or c not in ranges for c in RAW_CHANNELS):
        raise SourceUnavailable("missing_detector_channel_or_range")
    lengths = {len(channels[c]) for c in RAW_CHANNELS}
    if len(lengths) != 1:
        raise SourceUnavailable("missing_channel_samples")
    size = lengths.pop()
    margin = round(config["interval_margin_seconds"] * fs)
    base = []

    def append(target, start, stop, reason, channel, unavailable=False, expand=margin):
        target.append({"start": max(0, int(start) - expand), "stop": min(size, int(stop) + expand),
                       "reason": reason, "channel": channel, "qc_unavailable": unavailable})

    invalid = np.zeros(size, dtype=bool)
    for c in RAW_CHANNELS:
        x = channels[c]
        lo, hi = ranges[c]
        masks = {"nonfinite": ~np.isfinite(x), "adc_clipped": (x <= lo) | (x >= hi)}
        for reason, mask in masks.items():
            for a, b in runs(mask):
                append(base, a, b, reason, c, True)
        for a, b in flat_intervals(x, fs, config):
            append(base, a, b, "flat_signal", c, True)
    for e in base:
        invalid[e["start"]:e["stop"]] = True
    spec = filter_spec(fs, config)
    good_segments = runs(~invalid)
    guard = spec["guard_samples"]
    for a, b in good_segments:
        append(base, a, min(a + guard, b), "filter_boundary", "all", True, expand=0)
        append(base, max(a, b - guard), b, "filter_boundary", "all", True, expand=0)
    width, stride = round(fs * config["detection_seconds"]), round(fs * config["stride_seconds"])
    starts = np.arange(0, max(0, size - width + 1), stride, dtype=np.int64)
    qc_ptp = {}
    # Only one filtered full-recording copy at a time.
    for name, first, second, kind in (("Fz", "Fz", "Nz", "eeg"),
                                       ("FCz", "FCz", "Nz", "eeg"),
                                       ("EOG_proxy", "Fpz", "Cheek", "eog")):
        filtered = np.full(size, np.nan)
        for a, b in good_segments:
            if b - a <= max(spec["padlen_samples"], 2 * guard):
                continue
            filtered[a:b] = signal.sosfiltfilt(
                spec[kind + "_sos"], channels[first][a:b] - channels[second][a:b],
                padtype=spec["padtype"], padlen=spec["padlen_samples"])
        views = np.lib.stride_tricks.sliding_window_view(filtered, width)[::stride] if size >= width else np.empty((0, width))
        qc_ptp[name] = np.ptp(views, axis=1) * 1e6
        del filtered, views
    variants = {}
    for variant, thresholds in config["thresholds_uv"].items():
        events = copy.deepcopy(base)
        for name, values in qc_ptp.items():
            kind = "eog" if name == "EOG_proxy" else "eeg"
            for a, b in runs(values > thresholds[kind]):
                append(events, starts[a], starts[b - 1] + width, kind + "_ptp", name)
        variants[variant] = merge_causes(events)
    return {"intervals": variants, "filter_spec": spec, "samples": size,
            "detection_starts": starts, "qc_ptp_uv": qc_ptp, "sample_rate_hz": fs}


def intersections(events, start, stop):
    return [e for e in events if e["start"] < stop and e["stop"] > start]


def window_decisions(participant, blocks, channels, fs, detected, p, config):
    """Join condition metadata only after the stimulus-blind detector finished."""
    rows = []
    width = round(p["eeg_window_seconds"] * fs)
    for block in blocks:
        onset = block["audio_sample"]
        timing_ok = onset is not None and block["visual_log_matches"]
        for index in range(p["eeg_windows_per_block"]):
            start = (onset + round(p["eeg_window_start_seconds"] * fs) + index * width) if onset is not None else None
            stop = start + width if start is not None else None
            complete = timing_ok and stop <= block["next_block_or_recording_end_sample"] and stop <= detected["samples"]
            decisions = {}
            raw_ptp = {c: float(np.ptp(channels[c][start:stop] - channels["Nz"][start:stop]) * 1e6)
                       if complete and np.isfinite(channels[c][start:stop]).all()
                       and np.isfinite(channels["Nz"][start:stop]).all() else None for c in ("Fz", "FCz")}
            for variant in VARIANTS:
                hits = intersections(detected["intervals"][variant], start, stop) if complete else []
                reasons = sorted({(e["reason"], e["channel"], e["qc_unavailable"]) for e in hits})
                if not complete:
                    reasons.append(("invalid_timing_or_missing_samples", "all", True))
                # The raw flag is measured on the same 6.25s grid as the original pilot.
                # It is descriptive and never enters the rejection mask.
                slow = [c for c in ("Fz", "FCz") if not reasons and raw_ptp[c] is not None
                        and raw_ptp[c] > config["slow_flag_raw_ptp_uv"]]
                decisions[variant] = {"keep": not reasons, "qc_unavailable": any(r[2] for r in reasons),
                                      "reasons": [{"reason": r, "channel": c, "qc_unavailable": u} for r, c, u in reasons],
                                      "slow_variation_flag_channels": slow}
            rows.append({"window_id": f"{participant}_b{block['block']:02d}_w{index:02d}",
                         "participant_id": participant, "block": block["block"], "window": index,
                         "rate_hz": block["rate_hz"], "load": block["load"],
                         "start_sample": start, "stop_sample": stop,
                         "raw_ptp_uv": raw_ptp, "variants": decisions})
    return rows


def window_spectra(x, clipped, fs, rate, p):
    """Compute each original window once. Never concatenate retained samples."""
    n = round(p["eeg_window_seconds"] * fs)
    index = round(rate * n / fs)
    if not np.isclose(index * fs / n, rate, atol=1e-9, rtol=0):
        raise ValueError("Target is not an exact spectral bin")
    offsets = np.asarray(p["noise_bin_offsets"])
    w = signal.windows.hann(n, sym=False)
    rows = []
    for k in range(p["eeg_windows_per_block"]):
        part = x[k * n:(k + 1) * n]
        valid = (len(part) == n and np.isfinite(part).all() and np.ptp(part) > 1e-12
                 and not clipped[k * n:(k + 1) * n].any())
        if not valid:
            rows.append(None)
            continue
        ft = np.fft.rfft(signal.detrend(part, type="linear") * w)
        power = abs(ft)**2 * 2 / (fs * np.sum(w**2))
        z = ft[index] * np.exp(-2j * np.pi * rate * (p["eeg_window_start_seconds"] + k * n / fs))
        rows.append({"target": float(power[index] * 1e12),
                     "noise": float(np.mean(power[index + offsets]) * 1e12),
                     "phase": z / abs(z) if abs(z) else 0j,
                     "amplitude": float(2 * abs(ft[index]) / w.sum() * 1e6)})
    return rows


def aggregate_windows(spectra, keep, minimum, phase_minimum=6.):
    if len(spectra) != len(keep):
        raise ValueError("Spectrum/mask window count mismatch")
    chosen = [s for s, k in zip(spectra, keep) if k and s is not None]
    result = {"valid_windows": len(chosen), "independent_stimulus_blocks": 1,
              "target_psd_uv2_per_hz": None, "noise_psd_uv2_per_hz": None, "target_snr_db": None,
              "within_block_phase_consistency": None, "mean_window_target_peak_amplitude_uv": None,
              "absolute_acoustic_phase": None, "cross_trial_itpc": None,
              "status": "insufficient_clean_data"}
    if len(chosen) < minimum:
        return result
    target, noise = (float(np.mean([s[key] for s in chosen])) for key in ("target", "noise"))
    if target <= 0 or noise <= 0:
        result["status"] = "undefined_spectral_ratio"
        return result
    snr = float(10 * np.log10(target / noise))
    phases = [s["phase"] for s in chosen]
    result.update(status="available", target_psd_uv2_per_hz=target, noise_psd_uv2_per_hz=noise,
                  target_snr_db=snr, mean_window_target_peak_amplitude_uv=float(np.mean([s["amplitude"] for s in chosen])),
                  within_block_phase_consistency=float(abs(np.mean(phases))) if snr >= phase_minimum and all(abs(z) > 0 for z in phases) else None)
    return result


def summarize_conditions(rows, p, config):
    result = []
    for variant in ("original_all", *VARIANTS):
        for participant in p["participants"]:
            for channel in ("Fz", "FCz"):
                for rate in p["rates_hz"]:
                    for load in ("no", "low", "high"):
                        subset = [r for r in rows if (r["variant"], r["participant_id"], r["channel"], r["rate_hz"], r["load"]) == (variant, participant, channel, rate, load)]
                        good = [r for r in subset if r["status"] == "available"]
                        complete = len(good) == config["required_blocks_per_condition"] and len({r["block"] for r in good}) == len(good)
                        target = float(np.mean([r["target_psd_uv2_per_hz"] for r in good])) if complete else None
                        noise = float(np.mean([r["noise_psd_uv2_per_hz"] for r in good])) if complete else None
                        result.append({"variant": variant, "participant_id": participant, "channel": channel,
                                       "rate_hz": rate, "load": load, "complete_condition": complete,
                                       "available_blocks": len(good), "expected_blocks": 2,
                                       "valid_windows": sum(r["valid_windows"] for r in subset),
                                       "target_psd_uv2_per_hz": target, "noise_psd_uv2_per_hz": noise,
                                       "snr_db": float(10 * np.log10(target / noise)) if complete else None,
                                       "status": "available" if complete else "insufficient_clean_data"})
    return result


def matched_comparisons(conditions, p):
    """Equal person weights, same people/rates in original and each QC variant."""
    result = []
    for variant in VARIANTS:
        for channel in ("Fz", "FCz"):
            for load in ("no", "low", "high"):
                included = [person for person in p["participants"] if all(any(
                    r["variant"] == v and r["participant_id"] == person and r["channel"] == channel
                    and r["load"] == load and r["rate_hz"] == rate and r["complete_condition"]
                    for r in conditions) for v in (variant, "original_all") for rate in p["rates_hz"])]
                values = []
                for v in ("original_all", variant):
                    for rate in p["rates_hz"]:
                        subset = [r for r in conditions if r["variant"] == v and r["participant_id"] in included
                                  and r["channel"] == channel and r["load"] == load and r["rate_hz"] == rate]
                        values.append({"variant": v, "rate_hz": rate,
                                       "equal_person_mean_snr_db": float(np.mean([r["snr_db"] for r in subset])) if subset else None})
                result.append({"variant": variant, "channel": channel, "load": load,
                               "included_participants": included,
                               "excluded_participants": [s for s in p["participants"] if s not in included],
                               "status": "descriptive_only" if included else "insufficient_clean_data", "values": values})
    return result
