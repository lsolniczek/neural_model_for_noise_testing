from __future__ import annotations

import copy
import math
import tempfile
import unittest
from pathlib import Path
from statistics import mean

from tools.calibration.build_splits import build_grouped_splits
from tools.calibration.grouped_validation import (
    fit_nested, fit_ridge, grouped_folds, paired_comparison, predict,
    summarize_predictions, validate_splits,
)
from tools.calibration.run_calibration import _aggregate_predictions, _evaluate_partition, FEATURE_FAMILIES
from tools.public_eeg_benchmarks.run_p12_validation import consume_holdout


def synthetic_rows():
    return [{"participant_id": f"p{i}", "trial_id": f"p{i}_{j}", "x": (i + j) % 5,
             "z": (2 * i + j) % 7, "y": 3 + 2 * ((i + j) % 5) - 4 * ((2 * i + j) % 7)}
            for i in range(12) for j in range(3)]


class P12StatisticsTests(unittest.TestCase):
    def test_multidimensional_signal_not_destroyed_by_feature_average(self):
        data = synthetic_rows()
        model = fit_nested(data, ["x", "z"], "y", seed=71)
        self.assertEqual(model["alpha"], 0)
        self.assertLess(max(abs(predict(model, r) - r["y"]) for r in data), 1e-9)
        self.assertEqual(model["selection"], "nested_grouped_cv")

    def test_test_values_do_not_change_training_scaler_or_fit(self):
        train = synthetic_rows()
        model = fit_ridge(train, ["x", "z"], "y", 0.1)
        original = copy.deepcopy(model)
        predict(model, {"x": 1e8, "z": -1e9})
        self.assertEqual(original, model)
        self.assertAlmostEqual(model["means"][0], mean(r["x"] for r in train))

    def test_unequal_trial_counts_do_not_change_participant_weight(self):
        rows = [{"participant_id": "a", "y": 1}, {"participant_id": "b", "y": 9}]
        m1 = fit_ridge(rows, [], "y", 0)
        m2 = fit_ridge([rows[0]] * 40 + [rows[1]], [], "y", 0)
        self.assertAlmostEqual(predict(m1, {}), 5)
        self.assertAlmostEqual(predict(m2, {}), 5)

    def test_singular_features_and_constant_outcome_are_explicit(self):
        rows = [{"participant_id": str(i), "x": i, "z": 2 * i, "y": 4} for i in range(6)]
        model = fit_ridge(rows, ["x", "z"], "y", 0)
        self.assertAlmostEqual(predict(model, {"x": 10, "z": 20}), 4)
        metrics = summarize_predictions([dict(r, y_true=4, y_pred=4) for r in rows], 1)
        self.assertIsNone(metrics["r2"])

    def test_invalid_nonfinite_values_are_not_imputed(self):
        for value in (math.nan, math.inf, -math.inf):
            with self.assertRaises(ValueError):
                fit_ridge([{"participant_id": "a", "x": value, "y": 1}], ["x"], "y", 1)

    def test_pooled_metrics_cover_all_unequal_folds_and_ci_same_estimand(self):
        records = [{"evaluation_set": "cv", "model_family": "model", "outcome": "y",
                    "participant_id": p, "fold_id": fold, "trial_id": f"{p}_{j}",
                    "y_true": 0, "y_pred": error}
                   for p, fold, error, count in (("a", "f1", 1, 12), ("b", "f2", 5, 1), ("c", "f2", 9, 2))
                   for j in range(count)]
        metrics = _aggregate_predictions(records, 7)
        self.assertEqual(len(metrics), 1)
        self.assertEqual(metrics[0]["observations"], 15)
        self.assertEqual(metrics[0]["mae"], 5)
        self.assertEqual(metrics[0]["participants"], 3)
        self.assertLessEqual(metrics[0]["mae_ci95_low"], 5)
        self.assertGreaterEqual(metrics[0]["mae_ci95_high"], 5)

    def test_paired_comparison_rejects_mismatched_support_and_duplicates(self):
        a = [{"participant_id": "p1", "trial_id": "t1", "y_true": 0, "y_pred": 1}]
        self.assertEqual(paired_comparison(a, a, 1)["mae_improvement"], 0)
        self.assertIsNone(paired_comparison(a, a, 1)["ci95_low"])
        with self.assertRaises(ValueError):
            paired_comparison(a, [], 1)
        with self.assertRaises(ValueError):
            paired_comparison(a + a, a, 1)
        with self.assertRaises(ValueError):
            paired_comparison(a, [dict(a[0], y_true=1)], 1)

    def test_paired_improvement_has_correct_direction(self):
        a = [{"participant_id": str(i), "trial_id": str(i), "y_true": 0, "y_pred": 1} for i in range(8)]
        b = [dict(r, y_pred=3) for r in a]
        m = paired_comparison(a, b, 12)
        self.assertEqual((m["mae_improvement"], m["ci95_low"], m["ci95_high"]), (2, 2, 2))

    def test_split_validation_rejects_leak_omission_repeat_holdout_and_duplicate_trials(self):
        data = synthetic_rows()
        splits = {"holdout_participants": ["p11"], "folds": grouped_folds([f"p{i}" for i in range(11)], 3, 3)}
        validate_splits(data, splits)
        for mutation in ("overlap", "holdout", "omission", "repeat"):
            bad = copy.deepcopy(splits)
            fold = bad["folds"][0]
            if mutation == "overlap":
                fold["train_participants"].append(fold["test_participants"][0])
            elif mutation == "holdout":
                fold["train_participants"].append("p11")
            elif mutation == "omission":
                fold["train_participants"].pop()
            else:
                bad["folds"].append(copy.deepcopy(fold))
            with self.assertRaises(ValueError):
                validate_splits(data, bad)
        with self.assertRaises(ValueError):
            validate_splits(data + [data[0]], splits)

    def test_split_generation_is_row_order_invariant_and_balances_small_cohorts(self):
        rows = [{"participant_id": str(i), "cohort": str(i // 2)} for i in range(12)]
        a = build_grouped_splits(rows, 4, 0, 41)
        b = build_grouped_splits(list(reversed(rows)), 4, 0, 41)
        self.assertEqual(a, b)
        self.assertEqual([len(f["test_participants"]) for f in a["folds"]], [3] * 4)
        for fraction in (-0.1, 1, math.nan):
            with self.assertRaises(ValueError):
                build_grouped_splits(rows, 4, fraction, 1)

    def test_common_support_uses_identical_training_and_test_observations(self):
        features = set(sum(FEATURE_FAMILIES.values(), []))
        rows = []
        for i in range(8):
            for j in range(2):
                row = {"participant_id": f"p{i}", "trial_id": f"p{i}_{j}", "assr_plv": i / 10}
                row.update({f: i + j / 2 for f in features})
                if j == 0:
                    row["candidate_research_v2_score"] = ""
                rows.append(row)
        splits = {"holdout_participants": [], "folds": grouped_folds([f"p{i}" for i in range(8)], 2, 1)}
        out = _evaluate_partition(rows, splits, 1, "cv")
        common = [r for r in out["fitted_models"] if r["support"] == "common"]
        for fold in splits["folds"]:
            models = [r for r in common if r["fold_id"] == fold["fold_id"]]
            self.assertEqual(len({r["model"]["training_digest"] for r in models}), 1)
        self.assertTrue(out["metrics_common_support_rows"])
        for m in out["metrics_common_support_rows"]:
            self.assertIn("mae_ci95_low", m)
            self.assertEqual(m["observations"], 8)

    def test_holdout_consumption_is_exclusive_even_if_evaluation_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            consume_holdout(Path(tmp), "frozen-hash")
            with self.assertRaises(FileExistsError):
                consume_holdout(Path(tmp), "another-hash")


if __name__ == "__main__":
    unittest.main()
