import copy
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

import numpy as np

from tools.public_eeg_benchmarks import assr2_identifiability as ident
from tools.public_eeg_benchmarks import assr2_external_review as review
from tools.public_eeg_benchmarks import assr2_pilot as pilot
from tools.public_eeg_benchmarks import run_assr2_validation_design as run


def sampling_frame():
    # Deliberately unequal rejection prevalence and participant sizes.
    rows = []
    for person, kept, rejected in (("p1", 18, 2), ("p2", 6, 6)):
        for keep, count in ((True, kept), (False, rejected)):
            for i in range(count):
                rows.append({"participant_id": person, "window_id": f"{person}_{keep}_{i}",
                             "start_sample": 128, "stop_sample": 928,
                             "variants": {"primary": {"keep": keep}},
                             "rate_hz": 40.96, "snr_db": 12345, "load": "high"})
    return rows


def rated(selection, rater):
    document = review.blank_ratings(review.blind_manifest(selection))
    document.update(reviewer_id=rater, independent_blind_review=True)
    for r in document["ratings"]:
        r["label"] = "usable"
    return document


class IdentifiabilityTests(unittest.TestCase):
    def test_two_nonconstant_conditions_equivalent_despite_shape_scale_and_sign(self):
        result = ident.audit_spaces({"a": [1, 3], "b": [100, -9], "c": [1e-30, 2e-30]})
        self.assertTrue(result["all_families_equivalent"])
        self.assertTrue(all(f["readout_rank"] == 2 for f in result["families"].values()))

    def test_three_conditions_can_separate_non_affine_predictions(self):
        self.assertFalse(ident.audit_spaces({"linear": [1, 2, 3], "nonlinear": [1, 4, 9]})["all_families_equivalent"])

    def test_three_conditions_do_not_automatically_separate_affine_predictions(self):
        self.assertTrue(ident.audit_spaces({"a": [1, 2, 3], "b": [-1, 3, 7]})["all_families_equivalent"])

    def test_constant_baseline_is_distinct_and_rank_one(self):
        result = ident.audit_spaces({"mean": [1, 1], "model": [1, 3]}, repeat_count=9)
        self.assertFalse(result["all_families_equivalent"])
        self.assertEqual(result["families"]["mean"]["readout_rank"], 1)

    def test_repeated_people_loads_and_blocks_do_not_add_condition_information(self):
        result = ident.audit_spaces({"a": [1, 3], "b": [8, 2]}, repeat_count=18)
        self.assertTrue(result["all_families_equivalent"])
        self.assertEqual(result["families"]["a"]["observations"], 36)
        self.assertEqual(result["families"]["a"]["unique_conditions"], 2)

    def test_model_recovery_preserves_ties_and_reproducibility(self):
        features = {"first": [1, 2], "second": [9, 3], "third": [.1, .3]}
        a = ident.synthetic_recovery(features, repetitions=5)
        b = ident.synthetic_recovery(features, repetitions=5)
        self.assertEqual(a, b)
        for row in a["rows"]:
            self.assertEqual(row["selection_counts"]["tie"], 5)
            self.assertEqual(sum(row["selection_counts"][k] for k in features), 0)

    def test_invalid_features_are_not_silently_coerced_to_valid_design(self):
        for values in ([1, np.nan], [1, np.inf], [[1, 2]], [1]):
            with self.subTest(values=values), self.assertRaises(ValueError):
                ident.standardized_design(values)
        with self.assertRaises(ValueError):
            ident.audit_spaces({"a": [1, 2], "b": [1, 2, 3]})
        with self.assertRaises(ValueError):
            ident.audit_spaces({"a": [1, 2]}, repeat_count=0)

    def test_descriptor_domain_duplicates_and_nonpositive_power_rejected(self):
        model = {"conditions": [{"rate_hz": rate, "pooled_target_power": 1. / rate,
                                  "linear_target_power": 2. / rate, "candidate_target_power": 3. / rate,
                                  "acoustic_mean_square": 4. / rate} for rate in (20.48, 40.96)]}
        self.assertEqual(ident.descriptor_table(model)[0], [20.48, 40.96])
        for rate in (20.48, 81.92):
            changed = copy.deepcopy(model)
            changed["conditions"][1]["rate_hz"] = rate
            with self.assertRaises(ValueError):
                ident.descriptor_table(changed)
        model["conditions"][1]["candidate_target_power"] = 0
        with self.assertRaises(ValueError):
            ident.descriptor_table(model)


class IndependentReviewTests(unittest.TestCase):
    def setUp(self):
        self.rows = sampling_frame()
        self.selection = review.select_windows(self.rows, ["p1", "p2"], per_stratum=2)

    def test_sampling_is_deterministic_balanced_and_outcome_blind(self):
        other = copy.deepcopy(self.rows)
        for row in other:
            row.update(snr_db=-99999, rate_hz=81.92, load="no")
        self.assertEqual(self.selection, review.select_windows(list(reversed(other)), ["p2", "p1"], per_stratum=2))
        self.assertEqual(len(self.selection["examples"]), 8)
        for person in ("p1", "p2"):
            for keep in (True, False):
                self.assertEqual(sum(r["participant_id"] == person and r["automatic_keep"] == keep
                                     for r in self.selection["examples"]), 2)

    def test_small_stratum_uses_all_without_duplicate_windows(self):
        selection = review.select_windows(self.rows, ["p1", "p2"], per_stratum=12)
        records = selection["examples"]
        self.assertEqual(len(records), len({r["window_id"] for r in records}))
        self.assertEqual(sum(r["inverse_inclusion_weight"] for r in records), len(self.rows))

    def test_duplicate_missing_and_wrong_person_sources_rejected(self):
        for rows in (self.rows + [self.rows[0]], [dict(r, start_sample=None) for r in self.rows],
                     [r for r in self.rows if r["participant_id"] == "p1"]):
            with self.assertRaises(ValueError):
                review.select_windows(rows, ["p1", "p2"])

    def test_blind_packet_has_no_coordinator_labels_or_outcomes(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            reviewer = root / "reviewer"
            review.write_reviewer_files(reviewer, self.selection)
            (root / "coordinator.json").write_text(json.dumps(self.selection))
            review.zip_reviewer(reviewer, root / "review.zip")
            with zipfile.ZipFile(root / "review.zip") as z:
                self.assertFalse(any("coordinator" in n for n in z.namelist()))
                for name in ("reviewer/index.html", "reviewer/manifest.json", "reviewer/ratings_blank.json"):
                    content = z.read(name).decode()
                    for token in ("__REVIEW_DATA__", "automatic_keep", "participant_id", "snr_db", "start_sample", "40.96"):
                        self.assertNotIn(token, content)
                    for row in self.rows:
                        self.assertNotIn(row["window_id"], content)

    def test_zip_rejects_unexpected_key_or_symlink(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            reviewer = root / "reviewer"
            review.write_reviewer_files(reviewer, self.selection)
            (reviewer / "secret.json").write_text("{}")
            with self.assertRaises(ValueError):
                review.zip_reviewer(reviewer, root / "invalid.zip")
            (reviewer / "secret.json").unlink()
            (root / "secret").write_text("{}")
            (reviewer / "secret.json").symlink_to(root / "secret")
            with self.assertRaises(ValueError):
                review.zip_reviewer(reviewer, root / "invalid2.zip")

    def test_population_weighting_and_equal_person_weight_are_not_naive_sample_mean(self):
        a, b = rated(self.selection, "A"), rated(self.selection, "B")
        result = review.evaluate(self.selection, a, b)
        # All windows expert-usable: p1 has 90% kept, p2 50%; equal-person = 70%.
        matrix = result["pooled_equal_person"]["confusion_population_fractions"]
        self.assertAlmostEqual(matrix["keep_usable"], .7)
        self.assertAlmostEqual(matrix["reject_usable"], .3)
        self.assertEqual(result["weighted_agreement"], 1.)
        self.assertFalse(result["independent_qc_validated"])

    def test_uncertainty_and_disagreement_stay_unresolved(self):
        a, b = rated(self.selection, "A"), rated(self.selection, "B")
        for row in a["ratings"]:
            row["label"] = "uncertain"
        result = review.evaluate(self.selection, a, b)
        self.assertEqual(result["pooled_equal_person"]["unresolved_population_fraction"], 1.)
        self.assertIsNone(result["pooled_equal_person"]["unusable_fraction_among_definite_kept"])
        self.assertEqual(result["weighted_agreement"], 0.)
        for row in b["ratings"]:
            row["label"] = "uncertain"
        result = review.evaluate(self.selection, a, b)
        self.assertEqual(result["weighted_agreement"], 1.)
        self.assertEqual(result["pooled_equal_person"]["unresolved_population_fraction"], 1.)

    def test_partial_reviews_or_missing_declaration_never_pass(self):
        a, b = rated(self.selection, "A"), rated(self.selection, "B")
        for field, value in (("reviewer_id", ""), ("independent_blind_review", False)):
            changed = dict(a, **{field: value})
            result = review.evaluate(self.selection, changed, b)
            self.assertEqual(result["status"], "awaiting_independent_review")
            self.assertIsNone(result["pooled_equal_person"])
        a["ratings"][0]["label"] = ""
        self.assertEqual(review.evaluate(self.selection, a, b)["status"], "awaiting_independent_review")

    def test_mismatched_duplicate_unknown_ids_and_bad_labels_rejected(self):
        a, b = rated(self.selection, "A"), rated(self.selection, "B")
        for change in ("duplicate", "unknown", "missing", "label", "revision", "same_reviewer", "declaration"):
            c = copy.deepcopy(a)
            if change == "duplicate":
                c["ratings"][0] = c["ratings"][1]
            elif change == "unknown":
                c["ratings"][0]["example_id"] = "unknown"
            elif change == "missing":
                c["ratings"].pop()
            elif change == "label":
                c["ratings"][0]["label"] = "clean"
            elif change == "revision":
                c["revision"] = "another"
            elif change == "same_reviewer":
                c["reviewer_id"] = " B "
            else:
                c["independent_blind_review"] = "true"
            with self.subTest(change=change), self.assertRaises(ValueError):
                review.evaluate(self.selection, c, b)

    def test_invalid_weights_rejected(self):
        selection = copy.deepcopy(self.selection)
        selection["examples"][0]["inverse_inclusion_weight"] = .01
        with self.assertRaises(ValueError):
            review.evaluate(selection, rated(selection, "A"), rated(selection, "B"))

    def test_plot_uses_raw_samples_without_modifying_input(self):
        fs = 128
        x = np.sin(np.arange(1056) / fs) * 1e-5
        channels = {k: x.copy() for k in ("Fz", "FCz", "Nz", "Fpz", "Cheek")}
        channels["Fpz"][400] = 700e-6
        before = {k: v.tobytes() for k, v in channels.items()}
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "image.png"
            review.plot_window(channels, fs, self.selection["examples"][0], p)
            self.assertTrue(p.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertEqual(before, {k: v.tobytes() for k, v in channels.items()})

    def test_existing_pilot_qc_and_design_outputs_cannot_be_overwritten(self):
        for path in (run.PILOT, run.QC, run.PILOT.parent, run.QC / "new"):
            with self.assertRaises(ValueError):
                run.fresh_output(path)
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "existing").write_text("keep")
            with self.assertRaises(ValueError):
                run.fresh_output(root)
            with self.assertRaises(ValueError):
                run.fresh_output(root / "new", extra_protected=(root,))

    def test_evaluation_checks_seal_before_writing_and_supports_pending_review(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            design = root / "design"
            (design / "coordinator").mkdir(parents=True)
            selection_path = design / "coordinator/selection.json"
            pilot.write_json(selection_path, self.selection)
            pilot.write_json(design / "design_seal.json", {
                "artifacts_sha256": {"coordinator/selection.json": pilot.sha256(selection_path)},
                "code_sha256": {}, "protected_sha256": {}})
            blank = root / "blank.json"
            pilot.write_json(blank, review.blank_ratings(review.blind_manifest(self.selection)))
            run.evaluate_reviews(design, blank, blank, root / "pending")
            result = json.loads((root / "pending/review_evaluation.json").read_text())
            self.assertEqual(result["status"], "awaiting_independent_review")
            selection_path.write_text("{}")
            with self.assertRaisesRegex(ValueError, "Hash mismatch"):
                run.evaluate_reviews(design, blank, blank, root / "must_not_exist")
            self.assertFalse((root / "must_not_exist").exists())


if __name__ == "__main__":
    unittest.main()
