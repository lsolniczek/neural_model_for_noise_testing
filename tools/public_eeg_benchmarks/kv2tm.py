"""Predeclared KV2TM stimuli, common coherent readout and grouped comparisons."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from scipy import signal

from tools.public_eeg_benchmarks import kv2tm_source as source
from tools.public_eeg_benchmarks.exploratory_screen import linear_response, load_trace
from tools.public_eeg_benchmarks.assr2_identifiability import audit_spaces

DEPTHS = [.0625, .125, .25, .5, 1.]
FREQUENCIES = [35., 40.]
BINS = np.r_[np.arange(345, 356), np.arange(395, 406)]


def protocol():
    return {
        "revision": "p12_kv2tm_pilot_v1", "participants": list(source.PARTICIPANTS),
        "participant_role": "development_only", "unopened_people": [f"S{i}" for i in range(4, 13)],
        "condition_names": ["mon", "bin", "dich", "cross-mon", "cross-bin", "cross-dich"],
        "primary_conditions": {"1": 40., "4": 35.}, "depths": DEPTHS,
        "source_events": {"markers_per_block": 63, "leading_sync_markers": 3,
            "stimuli_per_block": 60, "sync_condition_and_level": 0,
            "clock_audit": "fixed_ordered_correspondence_separate_software_clock_no_EEG_time_warp",
            "maximum_clock_drift_ppm": 1000, "maximum_software_offset_ms": 250,
            "maximum_clock_residual_ms": 5, "maximum_sync_residual_ms": 2,
            "absolute_phase_not_qualified_by_log_alignment": True},
        "simulation": {"carrier_hz": 1000., "rates_hz": FREQUENCIES, "depths": DEPTHS,
            "source_sample_rate_hz": 44100, "audio_sample_rate_hz": 48000, "model_sample_rate_hz": 1000,
            "active_seconds": 11., "silence_seconds": 3., "amplitude": .5,
            "modulation_phase_radians": float(np.pi), "ramps": False, "normalize_RMS": False,
            "resampling": "scipy_resample_poly_160_147_kaiser_8.6", "nominal_carrier_levels_db": [77., 80., 83.],
            "primary_level_db": 80., "level_status": "virtual_assumption_not_measured_headphone_calibration",
            "noisy_replicas": 20, "development_replicas": 10, "noise_std": .015,
            "run_seed": 20260925, "maximum_ear_simulations": 1500,
            "ear_combination": "existing_independent_monaural_populations_mean_L_R"},
        "measurement": {"sample_rate_hz": 1000, "start_seconds": 1., "seconds": 10.,
            "window": "rectangular", "detrend": "none", "roi": list(source.ROI),
            "primary": "10log10_mean_ROI_power_of_trial_mean_complex_FFT_coefficient",
            "author_snr": "mean_ROI_abs_trial_mean_target_over_mean_abs_trial_mean_10_neighbors",
            "absolute_acoustic_phase": "unavailable", "model_SNR_is_not_EEG_SNR": True},
        "qc": {"window_samples": 1000, "stride_samples": 500, "ptp_scaled_MAD_multiplier": 8.,
            "minimum_trials": 6, "expected_trials": 10, "reference": "source_whole_head_average",
            "unit": "source_native_not_assumed_microvolts", "variant": "primary_and_technical_only",
            "mask": "union_over_fixed_ROI_whole_trials_no_interpolation"},
        "linear_baseline": {"tau_seconds": [.0025, .005, .01, .02, .04], "orders": [1, 2]},
        "comparison": {"folds": "leave_one_person_and_one_depth_out_both_frequencies",
            "readout": "shared_intercept_nonnegative_gain_training_only", "metric": "MAE_equal_people_conditions",
            "linear_selection": "training_MSE_average_tied_predictions", "tie_tolerance": 1e-10,
            "require_complete_people": 3, "fit_neural_parameters": False},
        "recovery": {"runs": 100, "people": 3, "noise_sd": [0., .1, .3, .6], "seed": 20260926,
            "person_intercept_sd": .5, "log_person_gain_sd": .15, "condition_noise_fraction": .1,
            "target_noise": .3, "minimum_NMM_recovery": .8, "maximum_false_NMM": .2,
            "weak_discrimination_action": "continue_descriptive_pilot_no_winner"},
        "additional_EEG_datasets_opened": [], "confirmatory_holdout_opened": False,
        "promotion_allowed": False, "parameter_search_allowed": False,
    }


def write_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2, allow_nan=False, ensure_ascii=False) + "\n")


def render(rate, depth, fs=44100):
    if rate not in (0., 35., 40.) or depth not in [0., *DEPTHS] or (rate == 0) != (depth == 0):
        raise ValueError("Unsupported stimulus")
    t = np.arange(11 * fs, dtype=float) / fs
    active = .5 * (1 + depth * np.cos(2 * np.pi * rate * t + np.pi)) * np.sin(2 * np.pi * 1000 * t)
    return np.r_[active, np.zeros(3 * fs)]


def make_audio(directory, protocol_hash):
    directory = Path(directory)
    if directory.exists():
        raise ValueError("New audio directory required")
    directory.mkdir(parents=True)
    rows = []
    for rate, depth in [(r, d) for r in FREQUENCIES for d in DEPTHS] + [(0., 0.)]:
        original = render(rate, depth)
        converted = signal.resample_poly(original, 160, 147, window=("kaiser", 8.6)).astype("<f4")
        if len(converted) != 672000 or not np.isfinite(converted).all() or np.max(abs(converted)) >= 1:
            raise ValueError("Invalid resampled stimulus")
        name = f"c{len(rows):02}.f32"
        converted.tofile(directory / name)
        active = converted[:528000].astype(float)
        rows.append({"condition_id": f"c{len(rows):02}", "rate_hz": rate, "depth": depth,
                     "control": depth == 0., "file": name, "samples": len(converted),
                     "sha256": source.sha256(directory / name), "active_rms": float(np.sqrt(np.mean(active**2))),
                     "peak": float(np.max(abs(converted))),
                     "source_44100_sha256": __import__("hashlib").sha256(original.astype("<f8").tobytes()).hexdigest()})
    result = {"revision": "kv2tm_audio_v1", "protocol_sha256": protocol_hash, "conditions": rows,
              "unmodulated_right_channel": "c10", "symmetry": "ear_order_does_not_change_fixed_symmetric_deterministic_model",
              "physical_SPL_calibration_available": False}
    write_json(directory / "manifest.json", result)
    return result


def coefficients(epoch):
    """Last dimension is the exact source 10-second interval at 1 kHz."""
    x = np.asarray(epoch, dtype=float)
    if x.shape[-1] != 10000 or not np.isfinite(x).all():
        raise ValueError("Expected 10000 finite samples")
    return (np.fft.rfft(x, axis=-1) / 10000)[..., BINS]


def measurement(trial_coefficients, rate):
    z = np.asarray(trial_coefficients, dtype=complex)
    if z.ndim != 3 or z.shape[-1] != 22 or z.shape[0] == 0 or not np.isfinite(z).all() or rate not in FREQUENCIES:
        raise ValueError("Expected trials x channels x 22 finite complex coefficients")
    mean = np.mean(z, axis=0)
    block = mean[:, :11] if rate == 35. else mean[:, 11:]
    amplitude = abs(block)
    power = float(np.mean(amplitude[:, 5]**2))
    noise = np.mean(amplitude[:, np.r_[0:5, 6:11]], axis=1)
    snr = float(np.mean(amplitude[:, 5] / noise)) if np.all(noise > 0) else None
    return {"target_coherent_power": power, "target_log_power": float(10 * np.log10(power)) if power > 0 else None,
            "author_amplitude_SNR": snr, "trials": len(z), "channels": z.shape[1],
            "source_power_units": "native_units_squared", "windows_are_not_people": True}


def trace_coefficients(trace):
    return coefficients(trace[1000:11000])[None, :]


def extract_model(cache, expected_protocol_hash):
    cache = Path(cache)
    def checked_trace(descriptor):
        trace = load_trace(cache, descriptor)
        if trace.shape != (14000,):
            raise ValueError("Expected a complete 14-second model trace")
        return trace
    model = json.loads((cache / "manifest.json").read_text())
    if model["protocol_sha256"] != expected_protocol_hash or model["ear_simulations"] != 1386:
        raise ValueError("Model run disagrees with bounded protocol")
    p = protocol()
    rows, controls = [], []
    for row in model["conditions"]:
        rate, depth = row["rate_hz"], row["depth"]
        inputs = [checked_trace(row[k]) for k in ("input_left", "input_right")]
        x = (inputs[0] + inputs[1]) / 2
        variants = {"acoustic_envelope": trace_coefficients(x)}
        for order in p["linear_baseline"]["orders"]:
            for tau in p["linear_baseline"]["tau_seconds"]:
                variants[f"o{order}_tau{tau:g}"] = trace_coefficients(linear_response(x, 1000, tau, order))
        replicas = row["candidate_noisy"]
        if [r["replica"] for r in replicas] != list(range(20)) or [r["panel"] for r in replicas] != ["development"] * 10 + ["confirmation"] * 10:
            raise ValueError("Expected 20 ordered independent replicas")
        noisy = np.asarray([trace_coefficients(checked_trace(r["trace"])) for r in replicas])
        clean = trace_coefficients(checked_trace(row["candidate_zero_noise"]))
        for f in FREQUENCIES if row["control"] else [rate]:
            values = {name: measurement(z[None, ...], f) for name, z in variants.items()}
            values["candidate"] = measurement(noisy[:10], f)
            item = {"condition_id": row["condition_id"], "rate_hz": f, "depth": depth,
                    "level_db": row["level_db"], "variants": values,
                    "candidate_confirmation": measurement(noisy[10:], f),
                    "candidate_zero_noise": measurement(clean[None, ...], f)}
            (controls if row["control"] else rows).append(item)
    expected = {(level, rate, depth) for level in (77., 80., 83.) for rate in FREQUENCIES for depth in DEPTHS}
    if len(rows) != 30 or {(r["level_db"], r["rate_hz"], r["depth"]) for r in rows} != expected:
        raise ValueError("Incomplete or duplicate model grid")
    if len(controls) != 6 or {(r["level_db"], r["rate_hz"], r["depth"]) for r in controls} != {(l, f, 0.) for l in (77., 80., 83.) for f in FREQUENCIES}:
        raise ValueError("Incomplete unmodulated controls")
    if any(v["target_log_power"] is None for r in rows for v in r["variants"].values()):
        raise ValueError("Unmeasurable model response")
    return {"conditions": rows, "controls": controls, "primary_level_db": 80.}


def matrices(rows):
    linear = [k for k in rows[0]["variants"] if k.startswith("o")]
    get = lambda keys: np.asarray([[r["variants"][k]["target_log_power"] for r in rows] for k in keys])
    return {"constant_mean": np.ones((1, len(rows))), "acoustic_envelope": get(["acoustic_envelope"]),
            "linear_filter": get(linear), "candidate": get(["candidate"])}, linear


def fit_predict(variants, train_y, train, test):
    x, y = np.asarray(variants, float), np.asarray(train_y, float)
    if x.ndim != 2 or y.ndim != 2 or not np.isfinite(x).all() or not np.isfinite(y).all():
        raise ValueError("Finite predictor and response matrices required")
    if set(train) & set(test) or not len(train) or not len(test) or y.shape[1] != len(train):
        raise ValueError("Invalid or overlapping split")
    xt = x[:, train]
    xm, ym = xt.mean(axis=1), y.mean(axis=1)
    xc = xt - xm[:, None]
    den = np.sum(xc**2, axis=1)
    slope = np.maximum(0., np.divide((y - ym[:, None]) @ xc.T, den[None, :],
                        out=np.zeros((len(y), len(x))), where=den[None, :] > 1e-24))
    intercept = ym[:, None] - slope * xm[None, :]
    fitted = intercept[:, :, None] + slope[:, :, None] * xt[None, :, :]
    errors = np.mean((fitted - y[:, None, :])**2, axis=2)
    tied = errors <= errors.min(axis=1, keepdims=True) + 1e-12
    predictions = intercept[:, :, None] + slope[:, :, None] * x[:, test][None, :, :]
    return np.sum(predictions * tied[:, :, None], axis=1) / tied.sum(axis=1)[:, None]


def grouped_predictions(features, y, depths):
    y = np.asarray(y, float)
    if y.ndim != 3 or y.shape[1] < 2 or not np.isfinite(y).all() or len(depths) != y.shape[2]:
        raise ValueError("Need complete experiments x people x conditions")
    depths = np.asarray(depths)
    predictions = {k: np.full_like(y, np.nan) for k in features}
    for held in range(y.shape[1]):
        people = np.arange(y.shape[1]) != held
        for depth in sorted(set(depths)):
            test, train = np.flatnonzero(depths == depth), np.flatnonzero(depths != depth)
            training_y = y[:, people, :].mean(axis=1)[:, train]
            for name, variants in features.items():
                predictions[name][:, held, test] = fit_predict(variants, training_y, train, test)
    return predictions


def recovery(rows):
    p = protocol()["recovery"]
    features, linear_names = matrices(rows)
    sources = {"constant_mean": (False, np.zeros(len(rows))),
               "acoustic_envelope": (False, features["acoustic_envelope"][0]),
               **{name: (False, features["linear_filter"][i]) for i, name in enumerate(linear_names)},
               "candidate": (True, features["candidate"][0]),
               "candidate_confirmation": (True, np.asarray([r["candidate_confirmation"]["target_log_power"] for r in rows]))}
    output = []
    names = list(features)
    for si, (name, (is_nmm, truth)) in enumerate(sources.items()):
        truth = np.asarray(truth)
        if truth.std() > 0:
            truth = (truth - truth.mean()) / truth.std()
        for ni, noise in enumerate(p["noise_sd"]):
            rng = np.random.default_rng(np.random.SeedSequence([p["seed"], si, ni]))
            shape = (p["runs"], p["people"], 1)
            intercept = rng.normal(0, p["person_intercept_sd"], shape)
            gain = np.exp(rng.normal(0, p["log_person_gain_sd"], shape))
            shared = rng.normal(0, noise * p["condition_noise_fraction"], (p["runs"], 1, len(rows)))
            y = gain * truth[None, None, :] + intercept + shared + rng.normal(0, noise, (p["runs"], p["people"], len(rows)))
            pred = grouped_predictions(features, y, [r["depth"] for r in rows])
            mae = np.column_stack([np.mean(abs(pred[k] - y), axis=(1, 2)) for k in names])
            winners = mae <= mae.min(axis=1, keepdims=True) + 1e-10
            unique = winners.sum(axis=1) == 1
            counts = {k: int(np.sum(unique & winners[:, i])) for i, k in enumerate(names)}
            counts["tie"] = int(np.sum(~unique))
            output.append({"source": name, "source_is_NMM": is_nmm, "noise_sd": noise,
                           "runs": p["runs"], "selection_counts": counts,
                           "NMM_fraction": counts["candidate"] / p["runs"]})
    target = [r for r in output if r["noise_sd"] == p["target_noise"]]
    passed = all(r["NMM_fraction"] >= p["minimum_NMM_recovery"] if r["source_is_NMM"]
                 else r["NMM_fraction"] <= p["maximum_false_NMM"] for r in target)
    curves = {k: v[0] for k, v in features.items()}
    curves.update({name: features["linear_filter"][i] for i, name in enumerate(linear_names)})
    return {"rows": output, "engineering_discrimination_passed": passed, "geometry": audit_spaces(curves),
            "scope": "synthetic_design_not_human_accuracy", "primary_level_db": rows[0]["level_db"]}


def model_design(features):
    return {"levels": {str(int(level)): recovery([r for r in features["conditions"] if r["level_db"] == level])
                       for level in (77., 80., 83.)}, "level_selection_allowed": False,
            "primary_level_db": 80., "fit_neural_parameters": False}
