"""Small, falsifiable model-design screen, not a fit to human EEG."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from scipy import signal

from tools.public_eeg_benchmarks import assr2_pilot as pilot
from tools.public_eeg_benchmarks.assr2_identifiability import audit_spaces


def protocol():
    return {
        "revision": "p12_exploratory_screen_v1", "scope": "exploratory_design_not_biological_validation",
        "simulation": {
            "rates_hz": [10.24, 20.48, 30.72, 40.96, 61.44, 76.8], "depths": [.25, 1.],
            "carrier_hz": 500., "rms_dbfs": -30.2, "seconds": 15.,
            "audio_sample_rate_hz": 48000, "model_sample_rate_hz": 1000,
            "fade_seconds": .01, "noisy_replicas": 8, "noise_std": .015, "run_seed": 20260922},
        "measurement": {"start_seconds": 2., "window_seconds": 6.25, "windows": 2,
                        "detrend": "linear", "window": "periodic_Hann", "scaling": "one_sided_PSD",
                        "noise_bin_offsets": [-10,-9,-8,-7,-6,-5,-4,-3,3,4,5,6,7,8,9,10],
                        "primary_feature": "10_log10_mean_target_PSD",
                        "model_SNR_is_not_EEG_SNR": True},
        "linear_baseline": {"tau_seconds": [.0025,.005,.01,.02,.04], "cascade_orders": [1,2],
                            "fit": "choose_variant_by_training_MSE_only_average_tied_predictions"},
        "recovery": {"simulated_people": 8, "runs_per_source": 100, "seed": 20260924,
                     "noise_sd_in_signal_sd": [0.,.1,.3,.6], "person_intercept_sd": .5,
                     "log_person_gain_sd": .15, "condition_noise_sd": .1,
                     "folds": "leave_one_person_and_one_modulation_rate_out",
                     "readout": "one_intercept_one_unrestricted_gain_per_family_shared_across_conditions",
                     "metric": "MAE_equal_people_equal_rates", "tie_tolerance": 1e-10,
                     "panels": ["all_12", "full_depth_6"],
                     "engineering_target": {"noise_sd": .3, "minimum_family_recovery": .8,
                         "meaning": "fraction_of_synthetic_experiments_not_80_percent_truth_or_human_accuracy"}},
        "max_noisy_neural_simulations": 104, "max_zero_noise_neural_simulations": 13,
        "additional_human_subjects_to_open": [], "human_model_ranking_allowed": False,
        "confirmatory_holdout_release_allowed": False, "promotion_allowed": False,
    }


def measure(x, fs, rate, config):
    x = np.asarray(x, dtype=float)
    if x.ndim != 1 or not np.isfinite(x).all() or not np.isfinite(fs) or fs <= 0:
        raise ValueError("Expected finite samples and positive sample rate")
    n = round(config["window_seconds"] * fs)
    start = round(config["start_seconds"] * fs)
    if abs(n/fs-config["window_seconds"]) > 1e-10 or abs(start/fs-config["start_seconds"]) > 1e-10:
        raise ValueError("Nonintegral sample boundary")
    if not np.isfinite(rate) or not 2 <= rate <= 78.4:
        raise ValueError("Target or neighbor bins outside screen domain")
    index = round(rate*n/fs)
    if abs(index*fs/n-rate) > 1e-9:
        raise ValueError("Frequency must be an exact spectral bin; do not round")
    offsets = np.asarray(config["noise_bin_offsets"], dtype=int)
    if index+offsets.min() < 1 or index+offsets.max() >= n//2:
        raise ValueError("Noise bins outside positive sub-Nyquist range")
    if len(x) < start+n*config["windows"]:
        raise ValueError("Incomplete measurement interval")
    w = signal.windows.hann(n,sym=False)
    powers = []
    for k in range(config["windows"]):
        part = x[start+k*n:start+(k+1)*n]
        ft = np.fft.rfft(signal.detrend(part,type="linear")*w)
        psd = abs(ft)**2/(fs*np.sum(w*w))
        psd[1:-1 if n%2 == 0 else None] *= 2
        powers.append(psd)
    psd = np.mean(powers,axis=0)
    target, noise = float(psd[index]), float(np.mean(psd[index+offsets]))
    return {"target_psd": target, "neighbor_noise_psd": noise,
            "target_log_power_db": float(10*np.log10(target)) if target > 0 else None,
            "snr_db_diagnostic_only": float(10*np.log10(target/noise)) if min(target,noise) > 0 else None,
            "window_target_psd": [float(p[index]) for p in powers],
            "windows_are_not_independent_people": True}


def linear_response(x, fs, tau, order):
    if tau <= 0 or not np.isfinite(tau) or order not in (1,2):
        raise ValueError("Invalid linear filter")
    decay = np.exp(-1/(fs*tau))
    y = np.asarray(x,dtype=float)
    for _ in range(order):
        # Previous-state readout, identical convention to the original pilot.
        y = signal.lfilter([0.,1-decay],[1.,-decay],y)
    return y


def load_trace(base, descriptor):
    base = Path(base).resolve()
    path = (base/descriptor["file"]).resolve()
    if not path.is_relative_to(base) or descriptor["dtype"] != "float64_le":
        raise ValueError("Unsafe or unsupported trace descriptor")
    if not path.is_file() or pilot.sha256(path) != descriptor["sha256"]:
        raise ValueError("Trace hash mismatch")
    if path.stat().st_size != descriptor["samples"]*8:
        raise ValueError("Trace size mismatch")
    x = np.fromfile(path,dtype="<f8")
    if not np.isfinite(x).all():
        raise ValueError("Nonfinite model trace")
    return x


def extract_features(cache, config, expected_protocol_hash):
    manifest = json.loads((Path(cache)/"manifest.json").read_text())
    if manifest["protocol_sha256"] != expected_protocol_hash or manifest["simulation"] != config["simulation"]:
        raise ValueError("Bridge protocol mismatch")
    sim, m = config["simulation"], config["measurement"]
    expected = {(r,d) for r in sim["rates_hz"] for d in sim["depths"]} | {(0.,0.)}
    keys = [(r["rate_hz"],r["depth"]) for r in manifest["conditions"]]
    if len(keys) != len(expected) or set(keys) != expected:
        raise ValueError("Incomplete, duplicated or unexpected stimulus grid")
    features, controls = [], []
    for row in manifest["conditions"]:
        if row["control"] != (row["depth"] == 0.) or abs(row["measured_rms_dbfs"]-sim["rms_dbfs"]) > 1e-6:
            raise ValueError("Control identity or acoustic level mismatch")
        x = load_trace(cache,row["input"])
        zero = load_trace(cache,row["candidate_zero_noise"])
        if len(row["candidate_noisy"]) != 8 or [r["replica"] for r in row["candidate_noisy"]] != list(range(8)):
            raise ValueError("Expected eight ordered independent noise replicas")
        noisy = []
        for rep in row["candidate_noisy"]:
            if rep["panel"] != ("development" if rep["replica"] < 4 else "confirmation"):
                raise ValueError("Noise panel mismatch")
            noisy.append(load_trace(cache,rep["trace"]))
        rates = sim["rates_hz"] if row["control"] else [row["rate_hz"]]
        linear = {f"o{o}_tau{tau:g}": linear_response(x,sim["model_sample_rate_hz"],tau,o)
                  for o in config["linear_baseline"]["cascade_orders"] for tau in config["linear_baseline"]["tau_seconds"]}
        for rate in rates:
            measure_at = lambda a: measure(a,sim["model_sample_rate_hz"],rate,m)
            variants = {"acoustic_envelope":measure_at(x),"candidate":measure_at(zero),
                        **{k:measure_at(v) for k,v in linear.items()}}
            rep_powers = [measure_at(y)["target_psd"] for y in noisy]
            result = {"condition_id":row["condition_id"],"rate_hz":rate,"depth":row["depth"],
                      "audio_rms_dbfs":row["measured_rms_dbfs"],"variants":variants,
                      "candidate_noisy_target_psd":rep_powers,
                      "candidate_development_log_power_db":float(10*np.log10(np.mean(rep_powers[:4]))),
                      "candidate_confirmation_log_power_db":float(10*np.log10(np.mean(rep_powers[4:]))) }
            if not row["control"] and any(v["target_log_power_db"] is None for v in variants.values()):
                raise ValueError("A modulated stimulus produced no measurable target power")
            (controls if row["control"] else features).append(result)
    return {"conditions":features,"unmodulated_control_diagnostics":controls,
            "common_estimator_applied_to_all_traces":True,
            "log_power_not_direct_EEG_SNR_prediction":True}


def matrices(rows):
    linear_names = [k for k in rows[0]["variants"] if k.startswith("o")]
    values = lambda keys: np.asarray([[r["variants"][k]["target_log_power_db"] for r in rows] for k in keys])
    return {"constant_mean":np.ones((1,len(rows))),"acoustic_envelope":values(["acoustic_envelope"]),
            "linear_filter":values(linear_names),"candidate":values(["candidate"])}, linear_names


def fitted_predictions(variants, train_y, train_indices, test_indices):
    """Batched training-only least squares; average nonidentifiable variant ties.

    train_y: experiments x training condition means (equal-person average).
    Returns experiments x held-out conditions. Test outcomes never enter here.
    """
    x = np.asarray(variants,dtype=float)
    y = np.asarray(train_y,dtype=float)
    if x.ndim != 2 or y.ndim != 2 or not np.isfinite(x).all() or not np.isfinite(y).all():
        raise ValueError("Finite variant and outcome matrices required")
    if set(train_indices) & set(test_indices) or not len(train_indices) or not len(test_indices):
        raise ValueError("Disjoint nonempty condition splits required")
    train = x[:,train_indices]
    xmean, ymean = train.mean(axis=1),y.mean(axis=1)
    centered = train-xmean[:,None]
    den = np.sum(centered**2,axis=1)
    beta = np.divide((y-ymean[:,None])@centered.T,den[None,:],
                     out=np.zeros((len(y),len(x))),where=den[None,:]>1e-24)
    alpha = ymean[:,None]-beta*xmean[None,:]
    residual = y[:,None,:]-(alpha[:,:,None]+beta[:,:,None]*train[None,:,:])
    mse = np.mean(residual**2,axis=2)
    tied = mse <= mse.min(axis=1,keepdims=True)+1e-12
    test = alpha[:,:,None]+beta[:,:,None]*x[None,:,test_indices]
    return np.sum(test*tied[:,:,None],axis=1)/tied.sum(axis=1)[:,None]


def grouped_errors(features, y, rates):
    y = np.asarray(y,dtype=float)
    rates = np.asarray(rates)
    if y.ndim != 3 or y.shape[1] < 2 or y.shape[2] != len(rates) or len(set(rates)) < 3:
        raise ValueError("Need experiments x people x conditions, at least three distinct rates")
    if not np.isfinite(y).all() or any(v.shape[1] != len(rates) for v in features.values()):
        raise ValueError("Mismatched or nonfinite observations")
    errors = {k:np.zeros(y.shape[0]) for k in features}
    unique = np.unique(rates)
    for rate in unique:
        train,test = np.flatnonzero(rates!=rate),np.flatnonzero(rates==rate)
        for held in range(y.shape[1]):
            # Entire person's outcomes and both depths of the held-out rate are excluded.
            train_y = y[:,np.arange(y.shape[1])!=held,:][:,:,train].mean(axis=1)
            for name,variants in features.items():
                pred = fitted_predictions(variants,train_y,train,test)
                errors[name] += np.mean(abs(y[:,held,:][:,test]-pred),axis=1)/(len(unique)*y.shape[1])
    return errors


def recovery(features, rates, confirmation, config):
    c = config["recovery"]
    names = list(features)
    sources = {"constant_mean":("constant_mean",np.zeros(len(rates))),
               "acoustic_envelope":("acoustic_envelope",features["acoustic_envelope"][0]),
               "candidate":("candidate",features["candidate"][0]),
               "candidate_seed_confirmation":("candidate",np.asarray(confirmation))}
    for i in (0,2,7,9):
        sources[f"linear_variant_{i}"] = ("linear_filter",features["linear_filter"][i])
    results = []
    # Every source/noise cell has its own deterministic stream, independent of panel order.
    for source_index,(source,(family,truth)) in enumerate(sources.items()):
        if np.std(truth)>0:
            truth = (truth-np.mean(truth))/np.std(truth)
        for noise_index,noise in enumerate(c["noise_sd_in_signal_sd"]):
            rng = np.random.default_rng(np.random.SeedSequence([c["seed"],source_index,noise_index]))
            runs,people = c["runs_per_source"],c["simulated_people"]
            offset = rng.normal(0,c["person_intercept_sd"],(runs,people,1))
            gain = np.exp(rng.normal(0,c["log_person_gain_sd"],(runs,people,1)))
            # Condition noise shared by people makes this harder than independent windows.
            shared = rng.normal(0,c["condition_noise_sd"]*noise,(runs,1,len(rates)))
            y = gain*truth[None,None,:]+offset+shared+rng.normal(0,noise,(runs,people,len(rates)))
            errors = grouped_errors(features,y,rates)
            mae = np.column_stack([errors[k] for k in names])
            winner_mask = mae <= mae.min(axis=1,keepdims=True)+c["tie_tolerance"]
            unique = winner_mask.sum(axis=1)==1
            counts = {name:int(np.sum(unique & winner_mask[:,j])) for j,name in enumerate(names)}
            counts["tie"] = int(np.sum(~unique))
            best_baseline = np.min(mae[:,:names.index("candidate")],axis=1)
            results.append({"source":source,"family":family,"noise_sd_in_signal_sd":noise,
                            "runs":runs,"selection_counts":counts,"correct_recovery_fraction":counts[family]/runs,
                            "mean_MAE":{k:float(errors[k].mean()) for k in names},
                            "mean_candidate_advantage_over_best_baseline":float(np.mean(best_baseline-errors["candidate"]))})
    target = c["engineering_target"]
    required = [r for r in results if r["noise_sd_in_signal_sd"]==target["noise_sd"] and r["family"]!="constant_mean"]
    return {"rows":results,"engineering_target":target,
            "all_nonconstant_sources_meet_target":all(r["correct_recovery_fraction"]>=target["minimum_family_recovery"] for r in required),
            "worst_source_recovery_at_target_noise":min(r["correct_recovery_fraction"] for r in required),
            "scope":"synthetic_operating_characteristics_not_human_accuracy_confidence_or_power"}


def analyze(features, config):
    panels = {}
    for panel in config["recovery"]["panels"]:
        rows = [r for r in features["conditions"] if panel=="all_12" or r["depth"]==1.]
        arrays,linear_names = matrices(rows)
        curves = {"candidate":arrays["candidate"][0],"acoustic_envelope":arrays["acoustic_envelope"][0],
                  **{name:arrays["linear_filter"][i] for i,name in enumerate(linear_names)}}
        geometry = audit_spaces(curves)
        # Descriptive best affine approximation over the entire panel, not a test error.
        target = arrays["candidate"][0]
        residuals = []
        for name,x in curves.items():
            if name=="candidate":
                continue
            pred = np.column_stack([np.ones(len(x)),x])
            fit = pred@np.linalg.lstsq(pred,target,rcond=None)[0]
            residuals.append({"baseline":name,"relative_RMSE":float(np.sqrt(np.mean((target-fit)**2))/np.std(target))})
        panels[panel] = {"conditions":[r["condition_id"] for r in rows],"geometry":geometry,
                         "closest_baseline_full_panel_diagnostic":min(residuals,key=lambda r:r["relative_RMSE"]),
                         "recovery":recovery(arrays,[r["rate_hz"] for r in rows],
                                             [r["candidate_confirmation_log_power_db"] for r in rows],config)}
    passing = [p for p in panels if panels[p]["recovery"]["all_nonconstant_sources_meet_target"]]
    selected = min(passing,key=lambda p:len(panels[p]["conditions"])) if passing else None
    return {"panels":panels,"selected_panel":selected,
            "decision":"qualify_matching_EEG_next" if selected else "do_not_claim_robust_model_discrimination",
            "engineering_recovery_passed":bool(passing),"human_validation_passed":False,
            "human_accuracy":None,"confidence_model_is_correct":None,
            "additional_human_subjects_opened":[],"confirmatory_holdout_opened":False,"promotion_allowed":False}
