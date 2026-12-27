"""Participant-grouped, train-only ridge calibration. No scientific dependencies.

The estimand gives each participant equal weight, regardless of trial count.
Bootstrap intervals are conditional on the fitted models, not uncertainty from
retraining the full nested procedure. Repeated windows never become participants.
"""
from __future__ import annotations

import hashlib
import json
import math
import random
from collections import Counter, defaultdict
from statistics import mean


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False,
                                     separators=(",", ":")).encode()).hexdigest()


def grouped_folds(participants, count, seed):
    ids = sorted(set(participants))
    if count < 2 or len(ids) < 2:
        raise ValueError("At least two participants and folds are required")
    random.Random(seed).shuffle(ids)
    count = min(count, len(ids))
    return [{"fold_id": f"fold_{i}", "train_participants": sorted(set(ids) - set(ids[i::count])),
             "test_participants": sorted(ids[i::count])} for i in range(count)]


def validate_splits(rows, splits):
    ids = [r["trial_id"] for r in rows]
    if len(ids) != len(set(ids)) or any(not t for t in ids):
        raise ValueError("Duplicate or empty trial_id")
    people = {r["participant_id"] for r in rows}
    if not people or "" in people:
        raise ValueError("Missing participant_id")
    held = splits.get("holdout_participants", [])
    if len(held) != len(set(held)) or not set(held) <= people:
        raise ValueError("Invalid holdout participants")
    dev = people - set(held)
    seen = []
    fold_ids = set()
    if len(splits["folds"]) < 2:
        raise ValueError("At least two outer folds are required")
    for f in splits["folds"]:
        train, test = f["train_participants"], f["test_participants"]
        if f["fold_id"] in fold_ids:
            raise ValueError("Duplicate fold_id")
        fold_ids.add(f["fold_id"])
        if (not train or not test or len(train) != len(set(train)) or len(test) != len(set(test))
                or set(train) & set(test) or set(train) | set(test) != dev):
            raise ValueError("Fold leaks participants, includes holdout, or omits development participants")
        seen.extend(test)
    if Counter(seen) != Counter({p: 1 for p in dev}):
        raise ValueError("Each development participant must appear in exactly one outer test fold")


def feature_vector(row, names):
    values = []
    for name in names:
        value = row.get(name)
        if value is None or value == "":
            return None
        value = float(value)
        if not math.isfinite(value):
            raise ValueError(f"Non-finite value in {name}")
        values.append(value)
    return values


def _weights(rows):
    counts = Counter(r["participant_id"] for r in rows)
    return [1.0 / counts[r["participant_id"]] for r in rows]


def _solve(a, b):
    """Gauss-Jordan with deterministic free coefficients for singular OLS."""
    m = [list(row) + [v] for row, v in zip(a, b)]
    n, pivots, rank = len(b), [], 0
    for col in range(n):
        pivot = max(range(rank, n), key=lambda i: abs(m[i][col]))
        if abs(m[pivot][col]) < 1e-12:
            continue
        m[rank], m[pivot] = m[pivot], m[rank]
        divisor = m[rank][col]
        m[rank] = [v / divisor for v in m[rank]]
        for i in range(n):
            if i != rank:
                factor = m[i][col]
                m[i] = [x - factor * y for x, y in zip(m[i], m[rank])]
        pivots.append(col)
        rank += 1
        if rank == n:
            break
    out = [0.0] * n
    for row, col in enumerate(pivots):
        out[col] = m[row][-1]
    return out


def fit_ridge(rows, features, outcome, alpha):
    if not rows or not math.isfinite(alpha) or alpha < 0:
        raise ValueError("Nonempty training data and nonnegative finite alpha required")
    xs = [feature_vector(r, features) for r in rows]
    ys = [feature_vector(r, [outcome]) for r in rows]
    if any(x is None for x in xs) or any(y is None for y in ys):
        raise ValueError("Missing training feature/outcome")
    y = [v[0] for v in ys]
    w = _weights(rows)
    sw = sum(w)
    means = [sum(ww * x[j] for ww, x in zip(w, xs)) / sw for j in range(len(features))]
    scales = [math.sqrt(sum(ww * (x[j] - means[j]) ** 2 for ww, x in zip(w, xs)) / sw)
              for j in range(len(features))]
    scales = [s if s > 1e-12 else 1.0 for s in scales]
    z = [[1.0] + [(v - mu) / s for v, mu, s in zip(x, means, scales)] for x in xs]
    d = len(features) + 1
    a = [[sum(ww * x[i] * x[j] for ww, x in zip(w, z)) / sw
          + (alpha if i == j and i > 0 else 0) for j in range(d)] for i in range(d)]
    b = [sum(ww * x[j] * yy for ww, x, yy in zip(w, z, y)) / sw for j in range(d)]
    return {"features": list(features), "outcome": outcome, "alpha": alpha,
            "means": means, "scales": scales, "coefficients": _solve(a, b),
            "training_participants": sorted({r["participant_id"] for r in rows}),
            "training_digest": digest(rows), "weighting": "equal_participant"}


def predict(model, row):
    x = feature_vector(row, model["features"])
    if x is None:
        raise ValueError("Missing prediction feature")
    return model["coefficients"][0] + sum(
        c * (v - mu) / s for c, v, mu, s in
        zip(model["coefficients"][1:], x, model["means"], model["scales"]))


def participant_mae(records):
    groups = defaultdict(list)
    for r in records:
        groups[r["participant_id"]].append(abs(r["y_pred"] - r["y_true"]))
    return mean(mean(v) for v in groups.values())


def fit_nested(rows, features, outcome, alphas=(0.0, 0.1, 1.0, 10.0, 100.0), folds=3, seed=1205):
    if not alphas or any(not math.isfinite(a) or a < 0 for a in alphas):
        raise ValueError("Invalid ridge alpha grid")
    ids = {r["participant_id"] for r in rows}
    scores = []
    if len(ids) >= 3 and features:
        for alpha in alphas:
            preds = []
            for f in grouped_folds(ids, folds, seed):
                train = [r for r in rows if r["participant_id"] in f["train_participants"]]
                model = fit_ridge(train, features, outcome, alpha)
                for r in rows:
                    if r["participant_id"] in f["test_participants"]:
                        preds.append({"participant_id": r["participant_id"], "y_true": float(r[outcome]),
                                      "y_pred": predict(model, r)})
            scores.append({"alpha": alpha, "mae": participant_mae(preds)})
        alpha = min(scores, key=lambda r: (round(r["mae"], 12), -r["alpha"]))["alpha"]
        status = "nested_grouped_cv"
    else:
        alpha = 1.0 if features else 0.0
        status = "fixed_penalty_insufficient_inner_participants" if features else "intercept_only"
    model = fit_ridge(rows, features, outcome, alpha)
    model.update({"selection": status, "inner_scores": scores, "inner_seed": seed})
    return model


def bootstrap_mean(values, seed, count=2000):
    if not values:
        return None, None
    if len(values) < 2:
        return None, None
    if count < 100:
        raise ValueError("At least 100 bootstrap draws required")
    rng = random.Random(seed)
    draws = sorted(mean(rng.choices(values, k=len(values))) for _ in range(count))
    return draws[int(0.025 * (count - 1))], draws[int(0.975 * (count - 1))]


def summarize_predictions(records, seed, count=2000):
    if not records:
        raise ValueError("No predictions")
    groups = defaultdict(list)
    for r in records:
        groups[r["participant_id"]].append(r)
    maes = [mean(abs(r["y_pred"] - r["y_true"]) for r in groups[p]) for p in sorted(groups)]
    mse = mean(mean((r["y_pred"] - r["y_true"]) ** 2 for r in g) for g in groups.values())
    mu = mean(mean(r["y_true"] for r in g) for g in groups.values())
    var = mean(mean((r["y_true"] - mu) ** 2 for r in g) for g in groups.values())
    lo, hi = bootstrap_mean(maes, seed, count)
    return {"mae": mean(maes), "rmse": math.sqrt(mse), "r2": 1 - mse / var if var > 1e-12 else None,
            "mae_ci95_low": lo, "mae_ci95_high": hi, "participants": len(groups),
            "observations": len(records), "estimand": "equal_participant",
            "ci_scope": "participant_bootstrap_conditional_on_fitted_models"}


def paired_comparison(candidate, baseline, seed, count=2000):
    def index(rows):
        keys = [(r["participant_id"], r["trial_id"]) for r in rows]
        if len(keys) != len(set(keys)):
            raise ValueError("Duplicate paired observations")
        return dict(zip(keys, rows))
    a, b = index(candidate), index(baseline)
    if not a or a.keys() != b.keys():
        raise ValueError("Paired comparison requires identical nonempty observation support")
    groups = defaultdict(list)
    for key in sorted(a):
        if a[key]["y_true"] != b[key]["y_true"]:
            raise ValueError("Paired outcomes differ")
        groups[key[0]].append(abs(b[key]["y_pred"] - b[key]["y_true"])
                              - abs(a[key]["y_pred"] - a[key]["y_true"]))
    vals = [mean(v) for v in groups.values()]
    lo, hi = bootstrap_mean(vals, seed, count)
    return {"mae_improvement": mean(vals), "ci95_low": lo, "ci95_high": hi,
            "participants": len(vals), "positive_means": "candidate_lower_error",
            "ci_scope": "paired_participant_bootstrap_conditional_on_fitted_models"}
