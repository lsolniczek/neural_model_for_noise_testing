"""Design audit of frozen ASSR2 descriptors; never fits or reads human EEG outcomes.

The audit concerns affine observation/readout models, not the identifiability of
every parameter of Wilson-Cowan dynamics. Standardizing columns does not create
new stimulus conditions. Repeated loads/people/blocks do not create new inputs.
"""
from __future__ import annotations

import itertools

import numpy as np


def descriptor_table(model):
    rows = sorted(model["conditions"], key=lambda r: r["rate_hz"])
    rates = [r["rate_hz"] for r in rows]
    if rates != [20.48, 40.96]:
        raise ValueError("Expected both supported exact rates, without duplicates")
    fields = {"acoustic_envelope": "pooled_target_power", "linear": "linear_target_power",
              "candidate": "candidate_target_power", "acoustic_energy_diagnostic": "acoustic_mean_square"}
    values = {}
    for name, field in fields.items():
        array = np.asarray([r[field] for r in rows], dtype=float)
        if not np.isfinite(array).all() or (array <= 0).any():
            raise ValueError("Descriptor power must be finite and positive")
        values[name] = array
    return rates, values


def standardized_design(values):
    x = np.asarray(values, dtype=float)
    if x.ndim != 1 or len(x) < 2 or not np.isfinite(x).all():
        raise ValueError("Expected a finite one-dimensional condition vector")
    scale = np.ptp(x)
    if scale == 0:
        return np.ones((len(x), 1))
    z = (x - np.mean(x)) / scale
    return np.column_stack([np.ones(len(x)), z])


def projection(design):
    u, s, _ = np.linalg.svd(design, full_matrices=False)
    rank = int(np.sum(s > max(design.shape) * s[0] * np.finfo(float).eps))
    basis = u[:, :rank]
    return basis @ basis.T, rank


def audit_spaces(features, repeat_count=1):
    if not isinstance(repeat_count, int) or repeat_count < 1:
        raise ValueError("Positive integer repeat count required")
    sizes = {len(x) for x in features.values()}
    if len(sizes) != 1:
        raise ValueError("All families must use the same conditions")
    projections, families = {}, {}
    for name, values in features.items():
        original = standardized_design(values)
        repeated = np.repeat(original, repeat_count, axis=0)
        proj, rank = projection(repeated)
        projections[name] = proj
        families[name] = {"unique_conditions": len(values), "observations": len(repeated),
                          "readout_rank": rank, "unfitted_condition_dimensions": len(values) - rank,
                          "standardized_condition_design": original.tolist()}
    pairs = []
    for a, b in itertools.combinations(features, 2):
        delta = float(np.linalg.norm(projections[a] - projections[b], ord="fro"))
        pairs.append({"a": a, "b": b, "projection_distance": delta,
                      "equivalent_prediction_spaces": delta < 1e-10})
    return {"families": families, "pairs": pairs,
            "all_families_equivalent": all(p["equivalent_prediction_spaces"] for p in pairs)}


def synthetic_recovery(features, seed=20260923, repetitions=100):
    """LOPO model recovery with correlated repeated loads; ties stay ties.

    Noise settings are dimensionless engineering probes, not estimated EEG noise,
    sample-size recommendations, p-values, or population confidence intervals.
    """
    rng = np.random.default_rng(seed)
    names = list(features)
    conditions = len(next(iter(features.values())))
    design = {k: standardized_design(v) for k, v in features.items()}
    people, loads = 8, 3
    outcomes = []
    for source in names:
        counts = {"tie": 0, **{name: 0 for name in names}}
        largest_gap = 0.
        truth = design[source][:, -1]
        for _ in range(repetitions):
            subject_offset = rng.normal(0, .5, (people, 1, 1))
            load_offset = rng.normal(0, .2, (people, loads, 1))
            y = truth[None, None, :] + subject_offset + load_offset + rng.normal(0, .25, (people, loads, conditions))
            errors = {k: [] for k in names}
            for held_out in range(people):
                train = y[np.arange(people) != held_out].reshape(-1)
                for name in names:
                    x = np.tile(design[name], (len(train) // conditions, 1))
                    beta = np.linalg.lstsq(x, train, rcond=None)[0]
                    predicted = design[name] @ beta
                    errors[name].append(float(np.mean(abs(y[held_out] - predicted))))
            mae = np.asarray([np.mean(errors[k]) for k in names])
            largest_gap = max(largest_gap, float(np.ptp(mae)))
            winners = np.flatnonzero(mae <= mae.min() + 1e-10)
            counts["tie" if len(winners) > 1 else names[winners[0]]] += 1
        outcomes.append({"generating_family": source, "runs": repetitions,
                         "selection_counts": counts, "max_mae_gap": largest_gap})
    return {"seed": seed, "simulated_people": people, "repeated_loads": loads,
            "scope": "synthetic_counterexample_no_human_outcomes_no_power_calculation",
            "rows": outcomes}


def audit_model(model):
    rates, values = descriptor_table(model)
    core = {name: values[name] for name in ("acoustic_envelope", "linear", "candidate")}
    log_values = {k: 10 * np.log10(v) for k, v in core.items()}
    raw = audit_spaces(core)
    logarithmic = audit_spaces(log_values)
    repeated = audit_spaces(log_values, repeat_count=18)
    control = audit_spaces({"constant_mean": np.ones(2), "candidate": core["candidate"]})
    slopes = []
    for a, b in itertools.combinations(core, 2):
        slope = float((core[b][1] - core[b][0]) / (core[a][1] - core[a][0]))
        slopes.append({"from": a, "to": b, "positive_affine_mapping_exists": slope > 0,
                       "slope": slope, "intercept": float(core[b][0] - slope * core[a][0])})
    return {"status": "not_identifiable_under_affine_readout", "supported_rates_hz": rates,
            "unavailable_model_rates_hz": [81.92], "raw_power_descriptors": {k: v.tolist() for k, v in values.items()},
            "raw_space_audit": raw, "log_power_space_audit": logarithmic,
            "repeated_observation_audit": repeated, "positive_affine_maps": slopes,
            "constant_control_audit": control, "recovery": synthetic_recovery(log_values),
            "estimator_compatibility": {
                "existing_model_descriptor": "16s_periodic_Hann_mean_removal_target_demodulation_power",
                "existing_model_P05_snr": "separate_P05_0.5s_window_estimator",
                "EEG": "mean_6.25s_periodic_Hann_linear_detrend_periodograms_neighbor_noise",
                "direct_numeric_SNR_comparison_allowed": False,
                "reason": "different_estimators_and_unvalidated_model_noise_to_EEG_mapping",
                "existing_power_descriptor_used_only_for_design_rank": True},
            "decision": "do_not_rank_models_or_expand_human_cohort_for_this_affine_comparison",
            "model_ranking_allowed": False, "confirmatory_holdout_opened": False,
            "promotion_allowed": False}
