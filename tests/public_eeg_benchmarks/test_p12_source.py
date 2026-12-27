from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.public_eeg_benchmarks.p12_source import (
    audit_subject, extract_subject, measure_epoch, phase_summary, read_set, sha256, verify_annex,
)
from tools.public_eeg_benchmarks.run_p12_validation import (
    condition_design, extract, main, model_features, promotion_decision, source_code_hashes, verify_frozen_lock,
)
from tools.calibration.grouped_validation import digest

ROOT = Path(__file__).resolve().parents[2]
PROTOCOL = json.loads((ROOT / "benchmarks/p12/protocol.json").read_text())
HAS_SCIENCE = all(importlib.util.find_spec(p) for p in ("numpy", "scipy", "h5py"))


class P12ProvenanceTests(unittest.TestCase):
    def test_freeze_and_holdout_predict_with_frozen_models_then_refuse_reuse(self):
        from tools.calibration.grouped_validation import grouped_folds
        protocol_path = ROOT / "benchmarks/p12/protocol.json"
        features = {c: {"acoustic_power": value, "linear_power": value * 2, "candidate_power": value * 3}
                    for c, value in (("Rest", 0.0), ("Stimulus", 1.0))}
        splits = {"development_participants": ["a", "b", "c"], "holdout_participants": ["d", "e"],
                  "folds": grouped_folds(["a", "b", "c"], 3, 1)}
        prep = {"protocol": "frozen"}
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            modelpath = work / "model.json"
            modelpath.write_text(json.dumps({"conditions": [{"condition": c, "assr": {"rates": [{"status": "available"}]}}
                                                           for c in features]}))
            (work / "development.json").write_text(json.dumps({"model_features_sha256": sha256(modelpath),
                "preparation_digest": digest(prep), "source_code_hashes": source_code_hashes()}))
            reads = []
            def fake_extract(root, work, ids, protocol, features):
                reads.append(list(ids))
                data = [{"participant_id": pid, "trial_id": f"{pid}_{ch}_{cond}", "pair_id": f"{pid}_{ch}",
                         "channel": ch, "condition": cond, "target_snr_db": i + (2 if cond == "Stimulus" else 0),
                         **features[cond]} for i, pid in enumerate(ids) for ch in ("Fz", "Cz") for cond in features]
                return data, [], []
            def invoke(action):
                with patch("sys.argv", ["runner", action, "--source-root", str(work), "--protocol", str(protocol_path),
                                        "--work-dir", str(work), "--model-features", str(modelpath)]), \
                     patch("tools.public_eeg_benchmarks.run_p12_validation.verify_preparation", return_value=(PROTOCOL, prep, splits)), \
                     patch("tools.public_eeg_benchmarks.run_p12_validation.model_features", return_value=features), \
                     patch("tools.public_eeg_benchmarks.run_p12_validation.extract", side_effect=fake_extract):
                    return main()
            self.assertEqual(invoke("freeze"), 0)
            self.assertEqual(reads, [["a", "b", "c"]])
            self.assertEqual(invoke("holdout"), 0)
            self.assertEqual(reads[-1], ["d", "e"])
            held = json.loads((work / "holdout.json").read_text())
            self.assertFalse(held["fits"])
            self.assertEqual({r["participant_id"] for r in held["predictions"]}, {"d", "e"})
            self.assertFalse(held["promotion_decision"]["promoted"])
            with self.assertRaises(FileExistsError): invoke("holdout")
            self.assertEqual(len(reads), 2)

    def test_two_condition_design_does_not_identify_mechanism(self):
        d = condition_design({"Rest": {"acoustic_power": 0, "linear_power": 2, "candidate_power": 10},
                              "Stimulus": {"acoustic_power": 1, "linear_power": 5, "candidate_power": 8}})
        self.assertTrue(d["affine_readouts_have_equivalent_condition_span"])
        self.assertEqual(d["maximum_design_rank_including_intercept"], 2)
        self.assertFalse(d["individual_predictors_available"])

    def test_frozen_lock_rejects_mutated_models_reports_or_evaluator(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            (work / "development.json").write_text('{}')
            prep = {"protocol": "hash"}
            lock = {"preparation_digest": digest(prep), "model_features_sha256": "modelhash",
                    "source_code_hashes": source_code_hashes(),
                    "development_sha256": sha256(work / "development.json"), "models": {}}
            path = work / "frozen_model.json"
            path.write_text(json.dumps(lock))
            (work / "frozen_model.sha256").write_text(sha256(path))
            self.assertEqual(verify_frozen_lock(work, prep, "modelhash"), lock)
            with self.assertRaises(ValueError): verify_frozen_lock(work, prep, "different-model")
            (work / "development.json").write_text('{"changed":true}')
            with self.assertRaises(ValueError): verify_frozen_lock(work, prep, "modelhash")
            (work / "development.json").write_text('{}')
            path.write_text(json.dumps(dict(lock, models={"tampered": True})))
            with self.assertRaises(ValueError): verify_frozen_lock(work, prep, "modelhash")

    def test_annex_hash_checks_full_content_and_size(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "signal.fdt"
            p.write_bytes(b"0123456789")
            key = f"../SHA256E-s10--{sha256(p)}.fdt/file"
            self.assertEqual(verify_annex(p, key), sha256(p))
            p.write_bytes(b"0123456780")
            with self.assertRaises(ValueError):
                verify_annex(p, key)
            p.unlink()
            with self.assertRaises(ValueError):
                verify_annex(p, key)

    def test_development_extractor_never_reads_holdout_outcomes(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            (work / "source_audit.json").write_text(json.dumps([
                {"participant_id": "dev"}, {"participant_id": "held"}]))
            def fake(root, audit, protocol):
                self.assertEqual(audit["participant_id"], "dev")
                return [{"participant_id": "dev", "condition": "Stimulus"}], [], []
            with patch("tools.public_eeg_benchmarks.run_p12_validation.extract_subject", side_effect=fake) as reader:
                extract(work, work, ["dev"], PROTOCOL, {"Stimulus": {"feature": 2}})
                self.assertEqual(reader.call_count, 1)

    def test_fixture_or_development_advantage_cannot_promote_component(self):
        report = {"evaluation_set": "development_cv", "model_comparisons": {"Fz": {
            b: {"ci95_low": 5} for b in ("acoustic_only", "linear_response")}}}
        decision = promotion_decision(report, PROTOCOL)
        self.assertTrue(decision["candidate_superiority"])
        self.assertFalse(decision["promoted"])
        report["evaluation_set"] = "locked_holdout"
        self.assertFalse(promotion_decision(report, PROTOCOL)["promoted"])

    def test_model_features_require_protocol_revision_and_finite_descriptors(self):
        value = {"revision": "p12_reconstructed_audio_bridge_v1",
                 "protocol_sha256": sha256(ROOT / "benchmarks/p12/protocol.json"),
                 "candidate_snapshot": {"revision": "candidate_wc_ei_v1"},
                 "conditions": [{"condition": c, "features": {k: 1 for k in
                     ("acoustic_power", "linear_power", "candidate_power")}} for c in ("Stimulus", "Rest")]}
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "model.json"
            for mutation in ("ok", "hash", "revision", "nan", "duplicate"):
                v = copy.deepcopy(value)
                if mutation == "hash": v["protocol_sha256"] = "incorrect"
                if mutation == "revision": v["candidate_snapshot"]["revision"] = "old_proxy"
                if mutation == "nan": v["conditions"][0]["features"]["candidate_power"] = float("nan")
                if mutation == "duplicate": v["conditions"][1]["condition"] = "Stimulus"
                p.write_text(json.dumps(v))
                if mutation == "ok":
                    self.assertEqual(len(model_features(p, ROOT / "benchmarks/p12/protocol.json")), 2)
                else:
                    with self.assertRaises(ValueError):
                        model_features(p, ROOT / "benchmarks/p12/protocol.json")


@unittest.skipUnless(HAS_SCIENCE, "Install requirements-p12.txt for raw EEG tests")
class P12RawEegTests(unittest.TestCase):
    def make_source(self, root):
        import numpy as np
        from scipy.io import savemat
        folder = root / "sub-test/eeg"
        folder.mkdir(parents=True)
        stem = folder / "sub-test_task-40HzAuditoryEntrainment"
        fs, n = 250, 10000
        t = np.arange(n) / fs
        signal = np.column_stack((np.sin(2 * np.pi * 40 * t), 2 * np.sin(2 * np.pi * 40 * t)))
        signal += np.random.default_rng(42).normal(0, 0.1, signal.shape)
        Path(str(stem) + "_eeg.fdt").write_bytes(signal.astype("<f4").tobytes())
        data = {"nbchan": 2, "pnts": n, "trials": 1, "srate": fs,
                "data": stem.name + "_eeg.fdt",
                "chanlocs": [{"labels": "Fz"}, {"labels": "Cz"}],
                "event": [{"latency": 1, "type": 2}, {"latency": 5001, "type": 1}]}
        savemat(str(stem) + "_eeg.set", data)
        Path(str(stem) + "_eeg.json").write_text(json.dumps({"SamplingFrequency": fs, "RecordingDuration": n / fs}))
        Path(str(stem) + "_channels.tsv").write_text("name\ttype\tunits\nFz\tn/a\tn/a\nCz\tn/a\tn/a\n")
        Path(str(stem) + "_events.tsv").write_text("onset\tduration\tsample\tvalue\ttrial_type\n0\t20\t1\t2\tStimulus\n20\t20\t5001\t1\tRest\n")
        return stem, data

    def test_semantic_source_order_scale_and_truncation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            stem, _ = self.make_source(root)
            audit = audit_subject(root, "sub-test", PROTOCOL)
            measured, excluded, phase = extract_subject(root, audit, PROTOCOL)
            self.assertEqual((len(measured), len(excluded)), (4, 0))
            fz, cz = measured[0], measured[2]
            self.assertAlmostEqual(cz["target_power_source_units_squared"] / fz["target_power_source_units_squared"], 4, delta=0.1)
            self.assertTrue(all(r["status"] == "insufficient_physical_blocks" for r in phase))
            path = Path(str(stem) + "_eeg.fdt")
            path.write_bytes(path.read_bytes()[:-4])
            with self.assertRaises(ValueError):
                audit_subject(root, "sub-test", PROTOCOL)

    def test_source_channel_and_sampling_rate_mismatches_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            stem, data = self.make_source(root)
            path = Path(str(stem) + "_channels.tsv")
            original = path.read_text()
            path.write_text("name\nCz\nFz\n")
            with self.assertRaises(ValueError): audit_subject(root, "sub-test", PROTOCOL)
            path.write_text(original)
            Path(str(stem) + "_eeg.json").write_text('{"SamplingFrequency": 500, "RecordingDuration": 40}')
            with self.assertRaises(ValueError): audit_subject(root, "sub-test", PROTOCOL)

    def test_marker_disagreement_gates_phase_and_large_error_fails(self):
        from scipy.io import savemat
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            stem, data = self.make_source(root)
            data["event"][1]["latency"] = 5000
            savemat(str(stem) + "_eeg.set", data)
            audit = audit_subject(root, "sub-test", PROTOCOL)
            _, _, phase = extract_subject(root, audit, PROTOCOL)
            self.assertTrue(all(r["status"] == "marker_disagreement" and r["event_locked_itpc"] is None for r in phase))
            data["event"][1]["latency"] = 4999
            savemat(str(stem) + "_eeg.set", data)
            with self.assertRaises(ValueError): audit_subject(root, "sub-test", PROTOCOL)

    def test_known_snr_and_power_preserve_scale(self):
        import numpy as np
        t = np.arange(4000) / 250
        rng = np.random.default_rng(19)
        x = np.sin(2 * np.pi * 40 * t) + 0.3 * rng.normal(size=len(t))
        a, b = measure_epoch(x, PROTOCOL), measure_epoch(3 * x, PROTOCOL)
        self.assertGreater(a["target_snr_db"], 20)
        self.assertAlmostEqual(a["target_snr_db"], b["target_snr_db"], places=10)
        self.assertAlmostEqual(b["target_power_source_units_squared"] / a["target_power_source_units_squared"], 9)
        self.assertEqual(a["welch_windows"], 8)
        with self.assertRaises(ValueError): measure_epoch(np.zeros(4000), PROTOCOL)
        with self.assertRaises(ValueError): measure_epoch(np.full(4000, np.nan), PROTOCOL)

    def test_phases_use_blocks_not_windows_and_random_phase_control(self):
        import numpy as np
        base = {"phase_real": 1, "phase_imag": 0, "target_snr_db": 20, "welch_windows": 100}
        six = phase_summary([base] * 6, PROTOCOL)
        self.assertIsNone(six["event_locked_itpc"])
        self.assertEqual(six["physical_blocks"], 6)
        locked = phase_summary([base] * 10, PROTOCOL)
        self.assertAlmostEqual(locked["event_locked_itpc"], 1)
        random = phase_summary([dict(base, phase_real=float(np.cos(p)), phase_imag=float(np.sin(p)))
                                for p in np.arange(10) * 2 * np.pi / 10], PROTOCOL)
        self.assertLess(random["event_locked_itpc"], 1e-12)
        self.assertAlmostEqual(random["event_locked_ppc"], -1 / 9)
        low = phase_summary([dict(base, target_snr_db=0)] * 10, PROTOCOL)
        self.assertIsNone(low["event_locked_itpc"])

    def test_incomplete_epoch_is_logged_not_padded(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.make_source(root)
            audit = audit_subject(root, "sub-test", PROTOCOL)
            audit["events"][1]["duration"] = "5"
            measured, excluded, _ = extract_subject(root, audit, PROTOCOL)
            self.assertEqual(len(measured), 2)
            self.assertEqual(len(excluded), 2)
            self.assertTrue(all(r["reason"] == "incomplete_epoch" for r in excluded))


if __name__ == "__main__":
    unittest.main()
