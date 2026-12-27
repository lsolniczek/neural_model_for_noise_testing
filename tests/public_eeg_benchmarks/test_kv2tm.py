import copy
import gzip
import hashlib
import io
import json
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from scipy import signal

from tools.public_eeg_benchmarks import kv2tm as k, kv2tm_source as s, kv2tm_eeg as eeg
from tools.public_eeg_benchmarks import run_kv2tm_pilot as runner


class Response(io.BytesIO):
    def __init__(self, body, status=200, headers=None):
        super().__init__(body)
        self.status = status
        self.headers = headers or {}


class SourceTests(unittest.TestCase):
    def item(self, body=b"source"):
        return {"name": "S1.tar", "download": "https://example.invalid/data", "bytes": len(body),
                "hashes": {"sha256": hashlib.sha256(body).hexdigest()}}

    def test_resume_and_pinned_digest(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "S1.tar.part").write_bytes(b"sou")
            calls = []
            def opener(request, **kwargs):
                calls.append(request.get_header("Range"))
                return Response(b"rce", 206, {"Content-Range": "bytes 3-5/6"})
            result = s.download(self.item(), root, opener=opener)
            self.assertEqual(calls, ["bytes=3-5"])
            self.assertEqual((root / "S1.tar").read_bytes(), b"source")
            self.assertTrue(result["verified"])

    def test_full_response_cannot_be_appended_to_partial(self):
        with tempfile.TemporaryDirectory() as d:
            part = Path(d) / "S1.tar.part"
            part.write_bytes(b"sou")
            with self.assertRaisesRegex(s.SourceError, "resume"):
                s.download(self.item(), d, opener=lambda *a, **kw: Response(b"source"))
            self.assertEqual(part.read_bytes(), b"sou")

    def test_truncated_download_resumes_and_bad_hash_never_publishes(self):
        with tempfile.TemporaryDirectory() as d:
            replies = [Response(b"sou"), Response(b"rce", 206, {"Content-Range": "bytes 3-5/6"})]
            s.download(self.item(), d, opener=lambda *a, **kw: replies.pop(0), sleeper=lambda _: None)
            self.assertEqual((Path(d) / "S1.tar").read_bytes(), b"source")
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(s.SourceError, "SHA"):
                s.download(self.item(), d, opener=lambda *a, **kw: Response(b"badbad"))
            self.assertFalse((Path(d) / "S1.tar").exists())

    def test_no_unselected_person_or_individual_summary_download(self):
        for name in ("S4.tar", "SNRdata.csv", "binauralSSVEPdata.RData"):
            with self.assertRaises(s.SourceError): s.record(name)

    def archive(self, path, bad=None):
        with tarfile.open(path, "w") as t:
            for i in range(5):
                name = f"S1/20160301_{1200+i:04}.csv.gz"
                member = tarfile.TarInfo(name); member.size = 0
                t.addfile(member, io.BytesIO())
            lines = ["Block,Trigger,Time,Condition,Level,TargetSide"]
            for b in range(1, 6):
                for j in range(3): lines.append(f"{b},{len(lines)},{j*.15},0,0,0")
                j = 0
                for c in range(1,7):
                    for l in range(1,6):
                        for _ in range(2):
                            lines.append(f"{b},{len(lines)},{1.5+j*14.1},{c},{l},{j%2}"); j += 1
            table = "\n".join(lines)+"\n"
            if bad == "mapping": table = table.replace(",1.5,1,1,0", ",1.5,7,1,0", 1)
            data = table.encode()
            member = tarfile.TarInfo("S1/S1triggertimes.csv"); member.size = len(data)
            t.addfile(member, io.BytesIO(data))
            if bad in ("path", "link", "duplicate"):
                member = tarfile.TarInfo("../bad" if bad == "path" else "S1/20160301_1200.csv.gz")
                if bad == "link": member.type = tarfile.SYMTYPE; member.linkname = "/tmp/target"
                t.addfile(member, io.BytesIO())

    def test_metadata_is_complete_and_reads_no_EEG_payload(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "S1.tar"; self.archive(path)
            m = s.metadata(path, "S1")
            self.assertEqual(len(m["trials"]), 315)
            self.assertEqual(m["synchronization_markers"], 15)
            self.assertEqual(len(m["blocks"]), 5)
            self.assertIn("not_verified", m["amplitude_unit"])

    def test_invalid_mapping_and_unsafe_archives_are_rejected(self):
        for bad in ("mapping", "path", "link", "duplicate"):
            with tempfile.TemporaryDirectory() as d:
                path = Path(d) / "S1.tar"; self.archive(path, bad)
                with self.assertRaises(s.SourceError): s.metadata(path, "S1")

    def block(self, times, missing=False, eog=False):
        names = [*s.ROI, *[f"X{i}" for i in range(55)]]
        if missing: names[0] = "notFz"
        if eog: names += ["HEOG", "VEOG"]
        lines = [",".join(["Time", "Trigger", *names])]
        for t in times:
            lines.append(",".join(map(str, [t, 1 if t == 2 else 0, *[float(t+c) for c in range(len(names))]])))
        return io.BytesIO(gzip.compress(("\n".join(lines) + "\n").encode()))

    def test_streaming_reader_preserves_samples_and_cross_chunk_time(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "block.f64"
            meta = s.read_block(self.block(range(20)), path, chunk_rows=3)
            data = np.fromfile(path, dtype="<f8").reshape(-1, 11)
            self.assertEqual(meta["samples"], 20)
            np.testing.assert_array_equal(data[:, 2], np.arange(20))
            np.testing.assert_array_equal(data[:, 1], np.arange(20) == 2)

    def test_actual_source_EOG_columns_do_not_shift_ROI(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "block.f64"
            info = s.read_block(self.block(range(20), eog=True), path)
            x = np.fromfile(path, dtype="<f8").reshape(-1, 11)
            self.assertEqual(info["source_auxiliary_channels_not_used_for_QC"], ["HEOG", "VEOG"])
            np.testing.assert_array_equal(x[:, 10], np.arange(20) + 8)

    def test_reader_rejects_missing_time_channels_or_corrupt_gzip(self):
        for block in (self.block([0, 1, 3]), self.block(range(5), missing=True), io.BytesIO(b"invalid gzip")):
            with tempfile.TemporaryDirectory() as d:
                with self.assertRaises(s.SourceError):
                    s.read_block(block, Path(d) / "block.f64", chunk_rows=2)

    def test_trigger_width_unknown_codes_and_count_are_not_guessed(self):
        data = np.zeros((30000, 11)); data[[10, 14010], 1] = 1
        np.testing.assert_array_equal(s.trigger_samples(data, 2), [10, 14010])
        for index, value in ((11, 1), (50, 2)):
            broken = data.copy(); broken[index, 1] = value
            with self.assertRaises(s.SourceError): s.trigger_samples(broken, 2)

    def test_sync_markers_and_separate_clock_do_not_change_EEG_times(self):
        logged = np.r_[0., .15, .30, 1.5 + 14.1 * np.arange(60)]
        observed = logged.copy(); observed[3:] = .99986 * logged[3:] - .050
        positions = np.round(1000 * observed).astype(int) + 100
        data = np.zeros((positions[-1] + 12000, 2)); data[positions, 1] = 1
        before = data.copy()
        mapping = [{"log_time_seconds": t, "synchronization": i < 3} for i, t in enumerate(logged)]
        found, audit = s.align_triggers(data, mapping)
        np.testing.assert_array_equal(found, positions)
        np.testing.assert_array_equal(data, before)
        self.assertLess(audit["max_affine_clock_residual_ms"], 1.)
        broken = copy.deepcopy(mapping); broken[20]["log_time_seconds"] += .05
        with self.assertRaises(s.SourceError): s.align_triggers(data, broken)
        broken = copy.deepcopy(mapping); broken[1]["synchronization"] = False
        with self.assertRaises(s.SourceError): s.align_triggers(data, broken)


class MeasurementTests(unittest.TestCase):
    def test_audio_phase_rms_sidebands_and_no_normalization(self):
        fs = 44100; carrier_rms = .5 / np.sqrt(2)
        for rate in k.FREQUENCIES:
            for depth in k.DEPTHS:
                x = k.render(rate, depth)
                self.assertEqual(len(x), 14 * fs)
                self.assertTrue(np.all(x[11 * fs:] == 0))
                self.assertAlmostEqual(np.sqrt(np.mean(x[:11 * fs]**2)), carrier_rms * np.sqrt(1 + depth**2 / 2), places=12)
                ft = np.fft.rfft(x[fs:11*fs]) / (10 * fs)
                self.assertAlmostEqual(abs(ft[int((1000-rate)*10)])/abs(ft[10000]), depth/2, places=10)
        self.assertEqual(k.render(40., 1.)[0], 0.)
        self.assertGreater(np.max(abs(k.render(40., 1.))), np.max(abs(k.render(40., .0625))))

    def test_polyphase_resampling_matches_analytic_interior(self):
        x = signal.resample_poly(k.render(35., .5), 160, 147, window=("kaiser", 8.6))
        expected = k.render(35., .5, fs=48000)
        self.assertEqual(len(x), len(expected))
        error = np.sqrt(np.mean((x[48000:480000]-expected[48000:480000])**2)) / np.sqrt(np.mean(expected[48000:480000]**2))
        self.assertLess(error, 1e-4)

    def test_common_coefficient_and_power_match_independent_dft(self):
        t = np.arange(10000) / 1000
        x = 3*np.cos(2*np.pi*40*t+.7)+.3*np.sin(2*np.pi*39.9*t)
        z = k.coefficients(x)
        oracle = np.mean(x * np.exp(-2j*np.pi*40*t))
        np.testing.assert_allclose(z[16], oracle, atol=1e-12)
        r = k.measurement(z[None, None, :], 40.)
        self.assertAlmostEqual(r["target_coherent_power"], 2.25, places=10)
        self.assertAlmostEqual(r["author_amplitude_SNR"], 100., places=8)

    def test_coherent_mean_precedes_power_channels_and_log(self):
        z = np.zeros((2, 2, 22), complex)
        z[:, :, :] = .1
        z[:, 0, 16] = [2, -2]
        z[:, 1, 16] = [4, 4]
        r = k.measurement(z, 40.)
        self.assertEqual(r["target_coherent_power"], 8.)
        self.assertAlmostEqual(r["target_log_power"], 10*np.log10(8))
        self.assertAlmostEqual(r["author_amplitude_SNR"], 20.)
        self.assertNotEqual(r["target_coherent_power"], np.mean(abs(z[:, :, 16])**2))

    def test_zero_power_and_bad_inputs_are_not_replaced_by_one(self):
        result = k.measurement(np.zeros((2, 1, 22), complex), 35.)
        self.assertIsNone(result["target_log_power"])
        self.assertIsNone(result["author_amplitude_SNR"])
        for x in (np.zeros(9999), np.full(10000, np.nan)):
            with self.assertRaises(ValueError): k.coefficients(x)


class QualityTests(unittest.TestCase):
    def test_qc_is_scale_invariant_and_does_not_modify_samples(self):
        rng = np.random.default_rng(14)
        x = rng.normal(size=(20000, 9)); x[5000, 2] = 1000
        before = x.copy()
        a = s.qc_intervals(x); b = s.qc_intervals(x*1000+300)
        np.testing.assert_array_equal(a["amplitude"], b["amplitude"])
        self.assertTrue(s.overlaps(4000, 6000, a, "amplitude"))
        self.assertFalse(s.overlaps(10000, 11000, a, "amplitude"))
        np.testing.assert_array_equal(before, x)

    def test_unaligned_exact_one_second_flat_is_detected(self):
        x = np.random.default_rng(2).normal(size=(6000, 9))
        x[1237:2237, 4] = 8.
        q = s.qc_intervals(x)
        self.assertTrue(s.overlaps(1300, 1400, q, "technical"))
        self.assertFalse(s.overlaps(3000, 4000, q, "technical"))

    def test_nonfinite_and_interval_boundaries(self):
        x = np.random.default_rng(2).normal(size=(6000, 9)); x[2000, 4] = np.nan
        q = s.qc_intervals(x)
        self.assertTrue(s.overlaps(2000, 2100, q, "technical"))
        manual = {"starts": np.array([10]), "stops": np.array([20]), "technical": np.array([True])}
        self.assertFalse(s.overlaps(0, 10, manual, "technical"))
        self.assertFalse(s.overlaps(20, 30, manual, "technical"))


class ComparisonTests(unittest.TestCase):
    def test_recovery_detects_identical_curves_and_recovers_distinct_noiseless_truth(self):
        p = k.protocol()
        p["recovery"].update(runs=8, noise_sd=[0., .3], person_intercept_sd=0., log_person_gain_sd=0.)
        for distinct in (False, True):
            rows = []
            for i in range(10):
                variants = {name: {"target_log_power": float(i)} for name in ["acoustic_envelope", *[f"o{j}" for j in range(10)], "candidate"]}
                if distinct: variants["candidate"]["target_log_power"] = float(i*i)
                rows.append({"variants": variants, "candidate_confirmation": variants["candidate"], "depth": i%5, "level_db": 80.})
            with patch.object(k, "protocol", return_value=p):
                result = k.recovery(rows)
                self.assertEqual(result, k.recovery(rows))
            candidate = [r for r in result["rows"] if r["source_is_NMM"] and r["noise_sd"] == 0.]
            self.assertTrue(all(r["NMM_fraction"] == int(distinct) for r in candidate))
            if not distinct:
                self.assertTrue(all(r["selection_counts"]["tie"] == 8 for r in candidate))
                self.assertFalse(result["engineering_discrimination_passed"])

    def test_trial_aggregation_keeps_six_trial_threshold_and_technical_variant(self):
        trials = [{"condition": c, "level": l, "technical_valid": True, "primary_valid": i < (5 if l == 1 else 6)}
                  for c in range(1,7) for l in range(1,6) for i in range(10)]
        z = np.ones((300,9,22), complex)
        rows = eeg.aggregate(trials, z)
        self.assertEqual(len(rows), 120)
        self.assertTrue(all(r["available_trials"] == 10 and r["complete"] for r in rows if r["variant"] == "technical_only"))
        self.assertTrue(all(r["complete"] == (r["level"] != 1) for r in rows if r["variant"] == "primary"))
        self.assertEqual(sum(r["primary_stimulus"] and r["variant"] == "primary" for r in rows), 10)

    def test_nonnegative_gain_and_constant_collapse(self):
        x = np.array([[0., 1., 2., 3.]])
        pred = k.fit_predict(x, np.array([[3., 2., 1.]]), [0, 1, 2], [3])
        np.testing.assert_allclose(pred, [[2.]])

    def test_variant_selection_uses_training_only_and_averages_ties(self):
        x = np.array([[0., 1., 3.], [0., 1., 9.]])
        np.testing.assert_allclose(k.fit_predict(x, np.array([[0., 1.]]), [0, 1], [2]), [[6.]])
        changed = x.copy(); changed[:, 2] += 100
        np.testing.assert_allclose(k.fit_predict(changed, np.array([[0., 1.]]), [0, 1], [2]), [[106.]])
        with self.assertRaises(ValueError): k.fit_predict(x, np.array([[0., 1.]]), [0, 1], [1])

    def test_held_person_and_both_rates_of_depth_do_not_enter_fit(self):
        features = {"a": np.array([[0., 1., 2., 3., 4., 5.]])}
        depths = [1, 2, 3, 1, 2, 3]
        y = np.broadcast_to(np.arange(6.)[None, None, :], (1, 3, 6)).copy()
        before = k.grouped_predictions(features, y, depths)["a"]
        changed = y.copy(); changed[:, 0, :] += 100; changed[:, 1:, [0, 3]] += 200
        after = k.grouped_predictions(features, changed, depths)["a"]
        np.testing.assert_allclose(before[:, 0, [0, 3]], after[:, 0, [0, 3]], atol=1e-12)

    def test_known_distinct_shapes_predict_held_conditions(self):
        x = np.arange(10.)
        features = {"truth": np.array([x*x]), "wrong": np.array([x])}
        y = np.broadcast_to((2+3*x*x)[None, None, :], (1, 3, 10))
        predictions = k.grouped_predictions(features, y, [0,1,2,3,4]*2)
        np.testing.assert_allclose(predictions["truth"], y, atol=1e-12)
        self.assertGreater(np.mean(abs(predictions["wrong"]-y)), 1.)

    def test_incomplete_pilot_is_descriptive_without_imputation(self):
        result = eeg.compare([], {}, {})
        self.assertEqual(result["status"], "descriptive_incomplete_people_or_conditions")
        self.assertIsNone(result["model_winner"])

    def test_existing_experiments_and_repository_cache_are_protected(self):
        for p in runner.PROTECTED:
            with self.assertRaises(ValueError): runner.paths(p / "new", Path("/tmp/cache"))
            with self.assertRaises(ValueError): runner.paths(p.parent, Path("/tmp/cache"))
        with self.assertRaises(ValueError): runner.paths(Path("/tmp/report"), runner.ROOT / "raw_EEG")
        with self.assertRaises(ValueError): runner.paths(Path("/tmp/shared"), Path("/tmp/shared/cache"))


if __name__ == "__main__":
    unittest.main()
