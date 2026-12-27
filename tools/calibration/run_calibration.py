#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterable, List
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.calibration.grouped_validation import (
    feature_vector, fit_nested, predict, summarize_predictions, validate_splits,
)


OUTCOMES = [
    "aperiodic_exponent",
    "aperiodic_offset",
    "envelope_plv",
    "assr_plv",
    "alpha_peak_frequency_hz",
    "alpha_asymmetry",
    "vigilance_accuracy",
    "reaction_time_ms",
    "reaction_time_variability_ms",
    "comfort_rating",
    "irritation_rating",
    "masking_effectiveness_rating",
]

FEATURE_FAMILIES = {
    "acoustic_only": ["product_acoustic_score", "spl_db_a"],
    "modulation_only": [
        "candidate_total_modulation_power",
        "candidate_mod_slow_0p5_4_hz",
        "candidate_mod_theta_4_8_hz",
        "candidate_mod_alpha_8_13_hz",
        "candidate_mod_beta_13_30_hz",
        "candidate_mod_gamma_30_50_hz",
    ],
    "legacy_v1": ["legacy_v1_neural_score", "legacy_v1_fused_score"],
    "candidate_v2": [
        "candidate_research_v2_score",
        "candidate_gamma_response_strength",
        "candidate_modulation_responsiveness_index",
        "candidate_total_modulation_power",
    ],
}

FAILURE_THRESHOLDS = {
    "aperiodic_exponent": 0.25,
    "aperiodic_offset": 0.20,
    "envelope_plv": 0.12,
    "assr_plv": 0.12,
    "alpha_peak_frequency_hz": 1.0,
    "alpha_asymmetry": 0.08,
    "vigilance_accuracy": 0.10,
    "reaction_time_ms": 50.0,
    "reaction_time_variability_ms": 25.0,
    "comfort_rating": 1.0,
    "irritation_rating": 1.0,
    "masking_effectiveness_rating": 1.0,
}


def _load_csv(path: Path) -> List[Dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _load_split(path: Path) -> Dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _rows_by_participants(rows: List[Dict[str, str]], participants: Iterable[str]) -> List[Dict[str, str]]:
    ids = set(participants)
    return [r for r in rows if r["participant_id"] in ids]


def _eligible_rows(rows, features, outcome):
    keep, missing_x, missing_y = [], 0, 0
    for row in rows:
        y = feature_vector(row, [outcome])
        if y is None:
            missing_y += 1
        elif feature_vector(row, features) is None:
            missing_x += 1
        else:
            keep.append(row)
    return keep, missing_x, missing_y


def _aggregate_predictions(predictions, seed):
    groups = {}
    for row in predictions:
        key = (row["evaluation_set"], row["model_family"], row["outcome"])
        groups.setdefault(key, []).append(row)
    return [{"evaluation_set": key[0], "model_family": key[1], "outcome": key[2],
             **summarize_predictions(rows, seed)} for key, rows in sorted(groups.items())]


def _evaluate_partition(trials, split_manifest, seed, mode):
    validate_splits(trials, split_manifest)
    if mode not in ("cv", "holdout"):
        raise ValueError("Unknown evaluation partition")
    folds = split_manifest["folds"] if mode == "cv" else [{
        "fold_id": "locked_holdout",
        "train_participants": sorted({r["participant_id"] for r in trials}
                                     - set(split_manifest.get("holdout_participants", []))),
        "test_participants": split_manifest.get("holdout_participants", [])}]
    predictions, common_predictions, missingness, fits = [], [], [], []
    for outcome in OUTCOMES:
        for fold in folds:
            if not fold["test_participants"]:
                continue
            train = _rows_by_participants(trials, fold["train_participants"])
            test = _rows_by_participants(trials, fold["test_participants"])
            eligible = {}
            for family, features in FEATURE_FAMILIES.items():
                tr, tx, ty = _eligible_rows(train, features, outcome)
                te, ex, ey = _eligible_rows(test, features, outcome)
                eligible[family] = (tr, te)
                missingness.append({"evaluation_set": mode, "fold_id": fold["fold_id"],
                    "model_family": family, "outcome": outcome,
                    "train_rows_total": len(train), "train_rows_kept": len(tr),
                    "train_dropped_missing_feature": tx, "train_dropped_missing_outcome": ty,
                    "test_rows_total": len(test), "test_rows_kept": len(te),
                    "test_dropped_missing_feature": ex, "test_dropped_missing_outcome": ey})
            shared_train = set.intersection(*({r["trial_id"] for r in tr} for tr, _ in eligible.values()))
            shared_test = set.intersection(*({r["trial_id"] for r in te} for _, te in eligible.values()))
            for row in missingness[-len(FEATURE_FAMILIES):]:
                row["train_rows_common_support"] = len(shared_train)
                row["test_rows_common_support"] = len(shared_test)
            for family, features in FEATURE_FAMILIES.items():
                tr, te = eligible[family]
                for support, train_rows, test_rows, destination in (
                    ("family_specific", tr, te, predictions),
                    ("common", [r for r in tr if r["trial_id"] in shared_train],
                     [r for r in te if r["trial_id"] in shared_test], common_predictions)):
                    if not train_rows or not test_rows:
                        continue
                    model = fit_nested(train_rows, features, outcome, seed=seed)
                    fits.append({"evaluation_set": mode, "fold_id": fold["fold_id"],
                                 "model_family": family, "outcome": outcome, "support": support,
                                 "model": model})
                    for row in test_rows:
                        y, pred = float(row[outcome]), predict(model, row)
                        destination.append({"evaluation_set": mode, "model_family": family,
                            "outcome": outcome, "fold_id": fold["fold_id"],
                            "participant_id": row["participant_id"], "trial_id": row["trial_id"],
                            "y_true": y, "y_pred": pred, "abs_error": abs(pred - y)})
    def failures(rows):
        return [dict(r, failure_threshold=FAILURE_THRESHOLDS[r["outcome"]]) for r in rows
                if r["abs_error"] > FAILURE_THRESHOLDS[r["outcome"]]]
    return {"metrics_rows": _aggregate_predictions(predictions, seed),
            "metrics_common_support_rows": _aggregate_predictions(common_predictions, seed),
            "prediction_rows": predictions, "prediction_common_support_rows": common_predictions,
            "failure_rows": failures(predictions), "failure_common_support_rows": failures(common_predictions),
            "missingness_rows": missingness, "fitted_models": fits}


def _write_csv(path: Path, rows: List[Dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    fieldnames = list(rows[0].keys())
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run offline Stage 8 calibration against grouped splits.")
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--trials", type=Path, required=True)
    parser.add_argument("--peaks", type=Path, required=True)
    parser.add_argument("--splits", type=Path, required=True)
    parser.add_argument("--artifacts-root", type=Path, default=Path("calibration/artifacts"))
    parser.add_argument("--seed", type=int, default=1234)
    parser.add_argument("--evaluate-holdout", action="store_true",
                        help="Explicit final evaluation; default leaves the participant holdout closed")
    args = parser.parse_args()

    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    trials = _load_csv(args.trials)
    _ = _load_csv(args.peaks)  # kept for contract symmetry; peaks are available for later models.
    splits = _load_split(args.splits)

    dataset_id = manifest["dataset_id"]
    run_id = datetime.now(timezone.utc).strftime("run_%Y%m%dT%H%M%SZ")
    run_dir = args.artifacts_root / dataset_id / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    cv_out = _evaluate_partition(trials, splits, args.seed, mode="cv")
    holdout_out = (_evaluate_partition(trials, splits, args.seed, mode="holdout")
                   if args.evaluate_holdout else {key: [] for key in cv_out})
    _write_csv(run_dir / "metrics_cv.csv", cv_out["metrics_rows"])
    _write_csv(run_dir / "metrics_holdout.csv", holdout_out["metrics_rows"])
    _write_csv(run_dir / "metrics_cv_common_support.csv", cv_out["metrics_common_support_rows"])
    _write_csv(run_dir / "metrics_holdout_common_support.csv", holdout_out["metrics_common_support_rows"])
    _write_csv(run_dir / "metrics_by_model.csv", cv_out["metrics_rows"])
    _write_csv(run_dir / "metrics_by_outcome.csv", sorted(cv_out["metrics_rows"], key=lambda r: (r["outcome"], r["model_family"])))
    _write_csv(run_dir / "predictions_cv.csv", cv_out["prediction_rows"])
    _write_csv(run_dir / "predictions_holdout.csv", holdout_out["prediction_rows"])
    _write_csv(run_dir / "predictions_cv_common_support.csv", cv_out["prediction_common_support_rows"])
    _write_csv(run_dir / "predictions_holdout_common_support.csv", holdout_out["prediction_common_support_rows"])
    _write_csv(run_dir / "failure_cases_cv.csv", cv_out["failure_rows"])
    _write_csv(run_dir / "failure_cases_holdout.csv", holdout_out["failure_rows"])
    _write_csv(run_dir / "failure_cases_cv_common_support.csv", cv_out["failure_common_support_rows"])
    _write_csv(run_dir / "failure_cases_holdout_common_support.csv", holdout_out["failure_common_support_rows"])
    _write_csv(run_dir / "missingness_cv.csv", cv_out["missingness_rows"])
    _write_csv(run_dir / "missingness_holdout.csv", holdout_out["missingness_rows"])

    (run_dir / "fitted_models.json").write_text(json.dumps(cv_out["fitted_models"] + holdout_out["fitted_models"], indent=2, allow_nan=False) + "\n", encoding="utf-8")
    digest = hashlib.sha256(args.trials.read_bytes()).hexdigest()
    run_manifest = {
        "calibration_revision": "p12_nested_ridge_v1",
        "holdout_evaluated": args.evaluate_holdout,
        "estimand": "equal_participant",
        "ci_scope": "participant_bootstrap_conditional_on_fitted_models",
        "dataset_id": dataset_id,
        "schema_version": manifest.get("schema_version"),
        "run_id": run_id,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "split_manifest": str(args.splits),
        "feature_families": FEATURE_FAMILIES,
        "outcomes": OUTCOMES,
        "failure_thresholds": FAILURE_THRESHOLDS,
        "holdout_available": bool(splits.get("holdout_participants")),
        "trials_sha256": digest,
    }
    (run_dir / "split_manifest.json").write_text(json.dumps(splits, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (run_dir / "calibration_run_manifest.json").write_text(json.dumps(run_manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(run_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
