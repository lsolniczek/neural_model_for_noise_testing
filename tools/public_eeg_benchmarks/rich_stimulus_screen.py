"""Bounded engineering design screen. No human EEG and no neural parameter fitting."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
from scipy import signal

from tools.public_eeg_benchmarks.exploratory_screen import linear_response, load_trace
from tools.public_eeg_benchmarks.kv2tm import grouped_predictions, write_json

REVISION = "p12_rich_stimulus_screen_v1"
PHASES = ("development", "confirmation")
CARRIERS = ("tone", "white", "pink")
RATES = (4., 8., 16., 24., 40., 64.)
DEPTHS = (.25, 1.)
NAMES = ("constant_mean", "acoustic_envelope", "linear_filter", "candidate")


def protocol():
    return {
        "revision": REVISION, "scope": "engineering_design_not_human_validation",
        "simulation": {"rates_hz": list(RATES), "depths": list(DEPTHS), "carriers": list(CARRIERS),
            "carrier_hz": 500., "noise_band_hz": [200., 6000.], "seconds": 15.,
            "audio_sample_rate_hz": 48000, "model_sample_rate_hz": 1000, "fade_seconds": .01,
            "rms_dbfs": -30.2, "noise_std": .015, "noisy_replicas": 4,
            "noise_realizations_per_phase": 2, "phases": list(PHASES), "run_seed": 2026092204,
            "audio_count": 130, "ear_simulations": 650, "with_replay": 1300, "hard_limit": 1500},
        "measurement": {"start_seconds": 2., "end_seconds": 14., "window": "rectangular",
            "feature": "10_log10_power_of_mean_complex_amplitude", "remove_mean": True,
            "average_carrier_realizations_before_power": True, "average_neural_replicas_before_power": True},
        "linear_baseline": {"lowpass_tau_seconds": [.0025, .005, .01, .02, .04], "orders": [1, 2],
            "resonance_hz": [10., 20., 40., 60.], "quality_factors": [.5, 1., 2.],
            "resonator": "scipy.signal.iirpeak", "selection": "training_MSE_only"},
        "recovery": {"runs": 100, "people": 3, "noise_sd": [0., .1, .3, .6], "target_noise": .3,
            "person_intercept_sd": .5, "log_person_gain_sd": .15, "condition_noise_fraction": .1,
            "seed": 2026092205, "minimum_NMM_recovery": .8, "maximum_false_NMM": .2,
            "folds": "leave_one_person_and_entire_modulation_rate_out",
            "predictors": "development_zero_neural_noise_only", "readout": "shared_intercept_nonnegative_gain",
            "panel_order": ["tone_12", "noise_24", "all_36"], "tie_tolerance": 1e-10},
        "physical_spl": None, "level_profile": "virtual-reference-v1",
        "EEG_dataset_qualified": False, "additional_human_subjects_to_open": [],
        "neural_parameter_fitting": False, "holdout_release_allowed": False, "promotion_allowed": False}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def address_seed(*parts):
    address = json.dumps([REVISION, *parts], separators=(",", ":")).encode()
    return int.from_bytes(hashlib.sha256(address).digest()[:8], "little")


def grid():
    rows = []
    for phase in PHASES:
        for carrier in CARRIERS:
            for realization in range(1 if carrier == "tone" else 2):
                seed = address_seed("carrier", phase, carrier, realization)
                for rate, depth in [(r, d) for r in RATES for d in DEPTHS] + [(0., 0.)]:
                    rows.append({"condition_id": f"c{len(rows):03d}", "phase": phase, "carrier": carrier,
                        "realization": realization, "carrier_seed": seed, "rate_hz": rate,
                        "depth": depth, "control": depth == 0.})
    return rows


def carrier_wave(kind, seed, fs=48000, seconds=15.):
    n = round(fs * seconds)
    if kind == "tone":
        return np.sin(2 * np.pi * 500 * np.arange(n) / fs)
    if kind not in ("white", "pink"):
        raise ValueError("Unsupported carrier")
    spectrum = np.fft.rfft(np.random.default_rng(seed).normal(size=n))
    frequency = np.fft.rfftfreq(n, 1 / fs)
    keep = (frequency >= 200) & (frequency <= 6000)
    spectrum[~keep] = 0
    if kind == "pink":
        spectrum[keep] /= np.sqrt(frequency[keep])
    return np.fft.irfft(spectrum, n=n)


def render(row, carrier):
    s = protocol()["simulation"]
    n, fs = len(carrier), s["audio_sample_rate_hz"]
    if n != round(s["seconds"] * fs):
        raise ValueError("Wrong carrier duration")
    t = np.arange(n) / fs
    ramp = np.minimum(1., np.minimum(np.arange(n), np.arange(n)[::-1]) / (fs * s["fade_seconds"]))
    x = carrier * (1 + row["depth"] * np.cos(2 * np.pi * row["rate_hz"] * t)) * ramp
    x *= 10 ** (s["rms_dbfs"] / 20) / np.sqrt(np.mean(x*x))
    x = x.astype("<f4")
    if not np.isfinite(x).all() or np.max(abs(x)) >= 1:
        raise ValueError("Invalid or clipped audio")
    return x


def make_audio(directory, protocol_hash):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=False)
    rows, carriers = [], {}
    for row in grid():
        key = (row["carrier"], row["carrier_seed"])
        if key not in carriers:
            carriers[key] = carrier_wave(*key)
        x = render(row, carriers[key])
        data = x.tobytes()
        name = row["condition_id"] + ".f32"
        (directory / name).write_bytes(data)
        rows.append({**row, "file": name, "samples": len(x), "sha256": digest(data),
            "rms_dbfs": float(20*np.log10(np.sqrt(np.mean(x.astype(float)**2)))), "peak": float(max(abs(x)))})
    manifest = {"revision": REVISION, "protocol_sha256": protocol_hash, "conditions": rows}
    write_json(directory / "manifest.json", manifest)
    return manifest


def coefficient(x, rate, fs=1000):
    x = np.asarray(x, float)
    if x.ndim != 1 or not np.isfinite(x).all() or fs <= 0 or rate not in RATES:
        raise ValueError("Invalid trace or off-grid frequency")
    a, b = round(2*fs), round(14*fs)
    if len(x) < b:
        raise ValueError("Incomplete measurement interval")
    part = x[a:b] - np.mean(x[a:b])
    k = round(rate * len(part) / fs)
    return 2 * np.fft.rfft(part)[k] / len(part)


def log_power(values):
    values = np.asarray(values, complex)
    if not values.size or not np.isfinite(values).all():
        raise ValueError("Finite nonempty complex coefficients required")
    power = abs(np.mean(values))**2
    # Floor is explicit for exact cancellation and checked controls, never a missing value.
    return float(10*np.log10(max(power, 1e-30)))


def filter_bank(x):
    p = protocol()["linear_baseline"]
    result = {f"lp_o{o}_tau{t:g}": linear_response(x, 1000, t, o)
              for o in p["orders"] for t in p["lowpass_tau_seconds"]}
    for f in p["resonance_hz"]:
        for q in p["quality_factors"]:
            b, a = signal.iirpeak(f, q, fs=1000)
            result[f"res_f{f:g}_q{q:g}"] = signal.lfilter(b, a, x)
    return result


def extract_features(cache, manifest, audio, expected_hash):
    if manifest["protocol_sha256"] != expected_hash or audio["protocol_sha256"] != expected_hash:
        raise ValueError("Protocol mismatch")
    expected = grid()
    if len(manifest["conditions"]) != len(expected) or len(audio["conditions"]) != len(expected):
        raise ValueError("Incomplete stimulus grid")
    coefficients, seed_set = [], set()
    for row, stimulus, original in zip(manifest["conditions"], audio["conditions"], expected):
        if any(row[k] != v or stimulus[k] != v for k, v in original.items()):
            raise ValueError("Reordered or corrupted stimulus grid")
        if row["audio_sha256"] != stimulus["sha256"] or abs(stimulus["rms_dbfs"] + 30.2) > 1e-6:
            raise ValueError("Audio identity/level mismatch")
        x, clean = load_trace(cache, row["input"]), load_trace(cache, row["candidate_zero_noise"])
        replicas = row["candidate_noisy"]
        if [r["replica"] for r in replicas] != list(range(4)):
            raise ValueError("Four ordered replicas required")
        noisy = []
        for replica in replicas:
            seed = replica["seed_hex"]
            if len(seed) != 64 or seed in seed_set:
                raise ValueError("Invalid or reused neural seed")
            seed_set.add(seed)
            noisy.append(load_trace(cache, replica["trace"]))
        if any(len(v) != 15000 for v in [x, clean, *noisy]):
            raise ValueError("Unexpected trace duration")
        traces = {"acoustic_envelope": x, "candidate": clean, **filter_bank(x)}
        for rate in RATES if row["control"] else [row["rate_hz"]]:
            coefficients.append({**original, "rate_hz": rate,
                "variants": {k: coefficient(v, rate) for k, v in traces.items()},
                "candidate_noisy": [coefficient(v, rate) for v in noisy]})
    output, controls = [], []
    for phase in PHASES:
        for carrier in CARRIERS:
            for rate in RATES:
                for depth in (*DEPTHS, 0.):
                    group = [r for r in coefficients if (r["phase"], r["carrier"], r["rate_hz"], r["depth"])
                             == (phase, carrier, rate, depth)]
                    if len(group) != (1 if carrier == "tone" else 2):
                        raise ValueError("Missing independent carrier realization")
                    body = {"phase": phase, "carrier": carrier, "rate_hz": rate, "depth": depth,
                        "variants": {k: log_power([r["variants"][k] for r in group]) for k in group[0]["variants"]},
                        "candidate_noisy": log_power([c for r in group for c in r["candidate_noisy"]]),
                        "candidate_noisy_per_realization": [log_power(r["candidate_noisy"]) for r in group]}
                    (controls if depth == 0 else output).append(body)
    return {"conditions": output, "controls": controls, "unique_neural_seeds": len(seed_set),
            "measurement": protocol()["measurement"]}


def matrices(rows):
    keys = [k for k in rows[0]["variants"] if k.startswith(("lp_", "res_"))]
    get = lambda names: np.asarray([[r["variants"][k] for r in rows] for k in names])
    return {"constant_mean": np.ones((1, len(rows))), "acoustic_envelope": get(["acoustic_envelope"]),
            "linear_filter": get(keys), "candidate": get(["candidate"])}, keys


def wilson(successes, n):
    z = 1.959963984540054
    p, den = successes/n, 1 + z*z/n
    center = (p + z*z/(2*n))/den
    half = z*np.sqrt(p*(1-p)/n + z*z/(4*n*n))/den
    return [max(0., float(center-half)), min(1., float(center+half))]


def gate(rows):
    p = protocol()["recovery"]
    target = [r for r in rows if r["noise_sd"] == p["target_noise"]]
    expected_sources = {"constant_mean", "acoustic_envelope", "candidate", *filter_bank(np.zeros(1))}
    if len(target) != 2*len(expected_sources) or {(r["phase"], r["source"]) for r in target} != {
            (phase, source) for phase in PHASES for source in expected_sources}:
        raise ValueError("Gate requires every source in both independent phases")
    return all(r["NMM_fraction"] >= p["minimum_NMM_recovery"] if r["source"] == "candidate"
               else r["NMM_fraction"] <= p["maximum_false_NMM"] for r in target)


def recover(development, confirmation, panel_index):
    p = protocol()["recovery"]
    features, linear_names = matrices(development)
    output = []
    for phase_index, (phase, rows) in enumerate(zip(PHASES, (development, confirmation))):
        sources = {"constant_mean": np.zeros(len(rows)),
            **{k: np.asarray([r["variants"][k] for r in rows]) for k in ["acoustic_envelope", *linear_names]},
            "candidate": np.asarray([r["candidate_noisy"] for r in rows])}
        for si, (source, curve) in enumerate(sources.items()):
            truth = (curve - curve.mean()) / curve.std() if curve.std() > 1e-12 else np.zeros(len(curve))
            for ni, noise in enumerate(p["noise_sd"]):
                rng = np.random.default_rng(np.random.SeedSequence([p["seed"], panel_index, phase_index, si, ni]))
                shape = (p["runs"], p["people"], 1)
                offset = rng.normal(0, p["person_intercept_sd"], shape)
                gain = np.exp(rng.normal(0, p["log_person_gain_sd"], shape))
                shared = rng.normal(0, noise*p["condition_noise_fraction"], (p["runs"], 1, len(rows)))
                y = gain*truth[None, None, :] + offset + shared + rng.normal(0, noise, (p["runs"], p["people"], len(rows)))
                predictions = grouped_predictions(features, y, [r["rate_hz"] for r in rows])
                mae = np.column_stack([np.mean(abs(predictions[k]-y), axis=(1, 2)) for k in NAMES])
                wins = mae <= mae.min(axis=1, keepdims=True) + p["tie_tolerance"]
                unique = wins.sum(axis=1) == 1
                counts = {k: int(np.sum(unique & wins[:, i])) for i, k in enumerate(NAMES)}
                counts["tie"] = int(np.sum(~unique))
                output.append({"phase": phase, "source": source, "noise_sd": noise, "runs": p["runs"],
                    "selection_counts": counts, "NMM_fraction": counts["candidate"]/p["runs"],
                    "NMM_fraction_wilson_95": wilson(counts["candidate"], p["runs"]),
                    "mean_MAE": {k: float(mae[:, i].mean()) for i, k in enumerate(NAMES)}})
    return {"rows": output, "engineering_discrimination_passed": gate(output),
        "conditions": len(development), "interpretation": "synthetic_source_discrimination_not_probability_of_truth"}


def design(features):
    subsets = {"tone_12": ("tone",), "noise_24": ("white", "pink"), "all_36": CARRIERS}
    panels = {}
    for index, (name, carriers) in enumerate(subsets.items()):
        args = [[r for r in features["conditions"] if r["phase"] == phase and r["carrier"] in carriers] for phase in PHASES]
        panels[name] = recover(*args, index)
    selected = next((k for k, v in panels.items() if v["engineering_discrimination_passed"]), None)
    return {"panels": panels, "selected_engineering_panel": selected, "EEG_dataset_qualified": False,
            "proceed_to_human_comparison": False, "promotion_allowed": False,
            "next_step": "qualify_exact_EEG_source" if selected else "audit_dynamics_and_measurement_before_more_screening"}
