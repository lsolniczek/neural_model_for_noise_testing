"""Offline QC tests: known defects, untouched samples, coverage and provenance."""
import copy
import inspect
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import numpy as np
from scipy import signal

from tools.public_eeg_benchmarks import assr2_pilot as pilot
from tools.public_eeg_benchmarks import assr2_qc as qc
from tools.public_eeg_benchmarks import report_assr2_qc as report
from tools.public_eeg_benchmarks import run_assr2_qc as runner

P = json.loads((runner.PILOT / "protocol.json").read_text())


def synthetic(fs=256, seconds=140, rate=40.96):
    rng = np.random.default_rng(622)
    t = np.arange(round(fs * seconds)) / fs
    channels = {c: rng.normal(0, 1e-6, len(t)) for c in qc.RAW_CHANNELS}
    for c in ("Fz", "FCz"):
        channels[c] += 8e-6 * np.sin(2 * np.pi * rate * t)
    channels["Status"] = np.zeros(len(t))
    return channels, {c: (-.262144, .262143) for c in qc.RAW_CHANNELS}


def blocks(fs=256):
    return [{"block": 1, "rate_hz": 40.96, "load": "no", "audio_sample": 8 * fs,
             "visual_log_matches": True, "next_block_or_recording_end_sample": 140 * fs}]


def write_bdf(path, channels, fs=256, bad_unit=None, omit=None):
    """Tiny 24-bit BDF writer; independent of MNE and no external EEG export lib."""
    labels = [c for c in qc.REQUIRED if c != omit]
    records = len(channels[labels[0]]) // fs
    field = lambda v, width: str(v).encode("ascii").ljust(width)[:width]
    header = b"\xffBIOSEMI" + field("synthetic", 80) + field("QC fixture", 80)
    header += field("01.01.26", 8) + field("00.00.00", 8) + field(256 * (len(labels) + 1), 8)
    header += field("24BIT", 44) + field(records, 8) + field(1, 8) + field(len(labels), 4)
    fields = [([c for c in labels], 16), (["" for c in labels], 80),
              (["Boolean" if c == "Status" else "mV" if c == bad_unit else "uV" for c in labels], 8),
              ([-8388608 if c == "Status" else -262144 for c in labels], 8),
              ([8388607 if c == "Status" else 262143 for c in labels], 8),
              ([-8388608 for c in labels], 8), ([8388607 for c in labels], 8),
              (["" for c in labels], 80), ([fs for c in labels], 8), (["" for c in labels], 32)]
    for values, width in fields:
        header += b"".join(field(v, width) for v in values)
    with path.open("wb") as out:
        out.write(header)
        for record in range(records):
            for c in labels:
                values = channels[c][record * fs:(record + 1) * fs]
                digital = np.rint(values if c == "Status" else (values * 1e6 + 262144) / 524287 * 16777215 - 8388608)
                digital = np.clip(digital, -8388608, 8388607).astype(np.int32)
                packed = np.column_stack([(digital >> shift) & 255 for shift in (0, 8, 16)]).astype(np.uint8)
                out.write(packed.tobytes())


class DetectorTests(unittest.TestCase):
    def setUp(self):
        self.c = qc.default_protocol()
        self.fs = 256

    def test_clean_three_rates_are_not_rejected_and_inputs_are_unchanged(self):
        for rate in P["rates_hz"]:
            x, ranges = synthetic(rate=rate)
            before = {k: a.tobytes() for k, a in x.items()}
            found = qc.detect_artifacts(x, self.fs, ranges, self.c)
            rows = qc.window_decisions("fp05", blocks(), x, self.fs, found, P, self.c)
            self.assertTrue(all(r["variants"][v]["keep"] for r in rows for v in qc.VARIANTS))
            self.assertEqual(before, {k: a.tobytes() for k, a in x.items()})

    def test_slow_drift_flag_does_not_reject(self):
        x, ranges = synthetic()
        t = np.arange(len(x["Fz"])) / self.fs
        x["Fz"] += 800e-6 * np.sin(2 * np.pi * .03 * t)
        found = qc.detect_artifacts(x, self.fs, ranges, self.c)
        rows = qc.window_decisions("fp05", blocks(), x, self.fs, found, P, self.c)
        self.assertGreater(sum(bool(r["variants"]["primary"]["slow_variation_flag_channels"]) for r in rows), 10)
        self.assertTrue(all(r["variants"]["primary"]["keep"] for r in rows))

    def test_blink_union_and_margin_reject_both_adjacent_windows(self):
        x, ranges = synthetic()
        t = np.arange(len(x["Fpz"])) / self.fs
        # Boundary between measurement windows 1 and 2: 10 + 2*6.25 s.
        x["Fpz"] += 700e-6 * np.exp(-.5 * ((t - 22.5) / .06)**2)
        found = qc.detect_artifacts(x, self.fs, ranges, self.c)
        events = [e for e in found["intervals"]["primary"] if e["reason"] == "eog_ptp"]
        self.assertTrue(events)
        self.assertTrue(any(e["start"] < 22.25 * self.fs and e["stop"] > 22.75 * self.fs for e in events))
        rows = qc.window_decisions("fp05", blocks(), x, self.fs, found, P, self.c)
        for index in (1, 2):
            self.assertFalse(rows[index]["variants"]["primary"]["keep"])
            self.assertIn("EOG_proxy", [r["channel"] for r in rows[index]["variants"]["primary"]["reasons"]])

    def test_electrode_step_and_overlapping_causes_keep_channel_identity(self):
        x, ranges = synthetic()
        x["FCz"][20 * self.fs:] += 600e-6
        x["Fpz"][20 * self.fs:20 * self.fs + 20] += 700e-6
        detected = qc.detect_artifacts(x, self.fs, ranges, self.c)
        hits = qc.intersections(detected["intervals"]["primary"], 19 * self.fs, 21 * self.fs)
        self.assertIn(("eeg_ptp", "FCz"), [(e["reason"], e["channel"]) for e in hits])
        self.assertIn(("eog_ptp", "EOG_proxy"), [(e["reason"], e["channel"]) for e in hits])

    def test_flat_exact_one_second_off_grid_and_status_is_not_flat_eeg(self):
        x, ranges = synthetic()
        start = 20 * self.fs + 7
        x["Cheek"][start:start + self.fs] = 0
        self.assertEqual(qc.flat_intervals(x["Cheek"], self.fs, self.c), [[start, start + self.fs]])
        found = qc.detect_artifacts(x, self.fs, ranges, self.c)
        flat = [e for e in found["intervals"]["primary"] if e["reason"] == "flat_signal"]
        self.assertEqual([e["channel"] for e in flat], ["Cheek"])
        self.assertTrue(flat[0]["qc_unavailable"])
        self.assertEqual(flat[0]["start"], start - self.fs // 4)

    def test_nonfinite_clipping_main_reference_and_aux_are_local(self):
        for channel in qc.RAW_CHANNELS:
            for value, reason in ((np.nan, "nonfinite"), (np.inf, "nonfinite"), (.262143, "adc_clipped")):
                with self.subTest(channel=channel, reason=reason):
                    x, ranges = synthetic(seconds=60)
                    x[channel][20 * self.fs] = value
                    found = qc.detect_artifacts(x, self.fs, ranges, self.c)
                    self.assertTrue(any(e["channel"] == channel and e["reason"] == reason and e["qc_unavailable"]
                                        for e in found["intervals"]["primary"]))
                    self.assertFalse(qc.intersections(found["intervals"]["primary"], 35 * self.fs, 40 * self.fs))
                    self.assertTrue(all(np.isfinite(v[-30:]).all() for v in found["qc_ptp_uv"].values()))

    def test_recording_edges_short_segments_and_filter_guard(self):
        for fs in (256, 2048):
            evidence = qc.guard_evidence(fs, self.c)
            self.assertTrue(evidence["passed"])
            spec = qc.filter_spec(fs, self.c)
            self.assertEqual((spec["eeg_forward_backward_order"], spec["eog_forward_backward_order"]), (8, 16))
        x, ranges = synthetic(seconds=8)
        found = qc.detect_artifacts(x, self.fs, ranges, self.c)
        spans = qc.union_intervals((e["start"], e["stop"]) for e in found["intervals"]["primary"])
        self.assertEqual(spans, [[0, len(x["Fz"])]])

    def test_missing_channel_or_samples_is_unavailable(self):
        for issue in ("missing", "short"):
            x, ranges = synthetic(seconds=15)
            if issue == "missing":
                del x["Fpz"]
            else:
                x["Fpz"] = x["Fpz"][:-1]
            with self.assertRaises(qc.SourceUnavailable):
                qc.detect_artifacts(x, self.fs, ranges, self.c)

    def test_mask_is_deterministic_monotonic_and_label_independent(self):
        x, ranges = synthetic()
        x["Fz"][50 * self.fs:] += 160e-6
        one = qc.detect_artifacts(x, self.fs, ranges, self.c)
        two = qc.detect_artifacts(x, self.fs, ranges, self.c)
        self.assertEqual(one["intervals"], two["intervals"])
        original = blocks()
        changed = copy.deepcopy(original)
        changed[0].update(rate_hz=81.92, load="high", snr_db=9999)
        a = qc.window_decisions("fp05", original, x, self.fs, one, P, self.c)
        b = qc.window_decisions("fp05", changed, x, self.fs, two, P, self.c)
        self.assertEqual([r["variants"] for r in a], [r["variants"] for r in b])
        self.assertEqual(list(inspect.signature(qc.detect_artifacts).parameters), ["channels", "fs", "ranges", "config"])
        for row in a:
            keeps = [row["variants"][v]["keep"] for v in qc.VARIANTS]
            self.assertEqual(keeps, sorted(keeps))

    def test_half_open_intervals_do_not_reject_nonintersecting_window(self):
        events = [{"start": 5, "stop": 10, "reason": "eeg_ptp", "channel": "Fz", "qc_unavailable": False}]
        self.assertFalse(qc.intersections(events, 10, 15))
        self.assertTrue(qc.intersections(events, 9, 15))


class MeasurementTests(unittest.TestCase):
    def fixture(self, rate=40.96):
        fs = 256
        t = 2 + np.arange(round(112.5 * fs)) / fs
        x = 10e-6 * np.sin(2 * np.pi * rate * t + .7) + np.random.default_rng(11).normal(0, 2e-6, len(t))
        return x, np.zeros(len(t), dtype=bool), fs

    def test_all_keep_matches_original_power_snr_phase_for_three_rates(self):
        for rate in P["rates_hz"]:
            x, clip, fs = self.fixture(rate)
            expected = pilot.measure_windows(x, clip, fs, rate, P)
            actual = qc.aggregate_windows(qc.window_spectra(x, clip, fs, rate, P), [True] * 18, 9)
            for key in ("target_psd_uv2_per_hz", "noise_psd_uv2_per_hz", "target_snr_db", "within_block_phase_consistency"):
                self.assertAlmostEqual(expected[key], actual[key], places=10)

    def test_kept_sample_oracle_and_phase_use_original_index(self):
        x, clip, fs = self.fixture()
        n = round(6.25 * fs)
        # Independent DFT oracle with explicit original sample times for alternating windows.
        keep = [i % 2 == 0 for i in range(18)]
        spectra = qc.window_spectra(x, clip, fs, 40.96, P)
        actual = qc.aggregate_windows(spectra, keep, 9)
        w = signal.windows.hann(n, sym=False)
        phases = []
        targets, noises = [], []
        for i in range(18):
            if not keep[i]:
                continue
            part = signal.detrend(x[i * n:(i + 1) * n]) * w
            t = 2 + (i * n + np.arange(n)) / fs
            z = np.sum(part * np.exp(-2j * np.pi * 40.96 * t))
            phases.append(z / abs(z))
            targets.append(abs(z)**2 * 2 / (fs * (w*w).sum()) * 1e12)
            noises.append(np.mean([abs(np.sum(part * np.exp(-2j*np.pi*(40.96 + offset / 6.25)*t)))**2
                                   for offset in P["noise_bin_offsets"]]) * 2 / (fs * (w*w).sum()) * 1e12)
        self.assertAlmostEqual(actual["target_psd_uv2_per_hz"], np.mean(targets), places=9)
        self.assertAlmostEqual(actual["noise_psd_uv2_per_hz"], np.mean(noises), places=9)
        self.assertAlmostEqual(actual["within_block_phase_consistency"], abs(np.mean(phases)), places=10)
        masked_clip = clip.copy()
        for i, k in enumerate(keep):
            if not k:
                masked_clip[i*n:(i+1)*n] = True
        old = pilot.measure_windows(x, masked_clip, fs, 40.96, P)
        self.assertAlmostEqual(old["target_snr_db"], actual["target_snr_db"], places=10)
        self.assertEqual(actual["independent_stimulus_blocks"], 1)
        self.assertIsNone(actual["cross_trial_itpc"])

    def test_eight_nine_and_undefined_ratio_are_explicit(self):
        x, clip, fs = self.fixture()
        spectra = qc.window_spectra(x, clip, fs, 40.96, P)
        for count, status in ((8, "insufficient_clean_data"), (9, "available")):
            actual = qc.aggregate_windows(spectra, [i < count for i in range(18)], 9)
            self.assertEqual(actual["status"], status)
            self.assertEqual(actual["valid_windows"], count)
            if count == 8:
                self.assertIsNone(actual["target_snr_db"])
        for s in spectra:
            s["noise"] = 0
        self.assertEqual(qc.aggregate_windows(spectra, [True]*18, 9)["status"], "undefined_spectral_ratio")

    def test_two_blocks_equal_weight_despite_unequal_windows(self):
        rows = [{"participant_id": "fp05", "channel": "Fz", "rate_hz": 40.96, "load": "no",
                 "variant": "primary", "status": "available", "block": i+1, "valid_windows": n,
                 "target_psd_uv2_per_hz": target, "noise_psd_uv2_per_hz": 1.}
                for i, (n, target) in enumerate(((9, 10.), (18, 100.)))]
        find = lambda rs: next(r for r in qc.summarize_conditions(rs, P, qc.default_protocol())
                               if r["participant_id"] == "fp05" and r["channel"] == "Fz" and r["rate_hz"] == 40.96
                               and r["load"] == "no" and r["variant"] == "primary")
        self.assertAlmostEqual(find(rows)["target_psd_uv2_per_hz"], 55.)
        self.assertAlmostEqual(find(rows)["snr_db"], 10 * np.log10(55.))
        self.assertIsNone(find(rows[:1])["snr_db"])
        self.assertFalse(find([rows[0], rows[0]])["complete_condition"])

    def test_comparison_requires_common_rates_and_equal_person_weight(self):
        conditions = []
        for v in ("original_all", *qc.VARIANTS):
            for person, snr, windows in (("fp05", 2., 18), ("fp06", 10., 36), ("fp07", 100., 36)):
                for rate in P["rates_hz"]:
                    conditions.append({"variant": v, "participant_id": person, "channel": "Fz", "load": "no",
                                       "rate_hz": rate, "snr_db": snr, "valid_windows": windows,
                                       "complete_condition": not (person == "fp07" and rate == 81.92 and v == "primary")})
        result = next(r for r in qc.matched_comparisons(conditions, P) if r["variant"] == "primary" and r["channel"] == "Fz" and r["load"] == "no")
        self.assertEqual(result["included_participants"], ["fp05", "fp06"])
        self.assertTrue(all(r["equal_person_mean_snr_db"] == 6. for r in result["values"]))


class SourceAndProvenanceTests(unittest.TestCase):
    def test_audit_freeze_analyze_lifecycle_with_synthetic_bdf_only(self):
        # Three short, low-rate BDF fixtures cover all 54 blocks. No network,
        # outcome-dependent thresholds, or changes to the historical report.
        fs = 256
        x, _ = synthetic(seconds=18 * 125 + 20)
        logs = []
        visual_code = {"no": 1, "low": 2, "high": 4}
        for i, (rate, load) in enumerate((r, l) for r in P["rates_hz"] for l in ("no", "low", "high") for repeat in range(2)):
            a = (8 + i * 125) * fs
            ttl = next(ttl for ttl, r in pilot.BLOCK_TTL.items() if r == rate)
            x["Status"][a:a+5] = ttl << 10
            x["Status"][a+36:a+120*fs] += 16
            x["Status"][a+37:a+120*fs] += 32
            for offset in (fs, 3*fs):
                x["Status"][a+offset:a+offset+5] += visual_code[load] << 10
            logs.append({"block": i+1, "rate_hz": rate, "load": load, "carrier_inverted": False,
                         "visual_trials": [{"trigger": str((~visual_code[load]) & 255), "trial_start": str(t)} for t in (1., 3.)]})
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            data, old, output = root / "data", root / "old", root / "new"
            data.mkdir(); old.mkdir()
            measurements, subjects, files = [], [], []
            for person in P["participants"]:
                path = data / f"assr2_{person}.bdf"
                write_bdf(path, x, fs)
                channels, _, _, _ = qc.read_source(path)
                decoded = pilot.decode_blocks(channels["Status"], fs, logs, P)
                subjects.append({"participant_id": person, "blocks": decoded})
                files.append({"member": path.name, "sha256": pilot.sha256(path)})
                for b in decoded:
                    a = b["audio_sample"] + 2*fs
                    stop = a + round(112.5*fs)
                    for channel in ("Fz", "FCz"):
                        measured = pilot.measure_windows(channels[channel][a:stop] - channels["Nz"][a:stop],
                                                         np.zeros(stop-a, bool), fs, b["rate_hz"], P)
                        measurements.append({"participant_id": person, "channel": channel, **b, **measured})
            pilot.write_json(old / "results.json", {"source_integrity": {"files": files}, "subjects": subjects, "measurements": measurements})
            pilot.write_json(old / "protocol.json", P)
            def completed_tests(out):
                result = {"tests_run": 1, "passed": True, "fixture_only": True}
                pilot.write_json(out / "test_verification.json", result)
                return result
            with mock.patch.object(runner, "PILOT", old), mock.patch.object(runner, "protected_manifest", return_value={}), \
                 mock.patch.object(pilot, "load_protocol", return_value=(P, {})), \
                 mock.patch.object(pilot, "read_log", return_value=(logs, "synthetic-log")), \
                 mock.patch.object(report, "diagnostic_plots", return_value=[]), \
                 mock.patch.object(runner, "run_tests", side_effect=completed_tests), \
                 mock.patch.object(report, "final_report"), mock.patch("builtins.print"):
                runner.audit(data, output)
                self.assertFalse((output / "results.json").exists())
                with self.assertRaisesRegex(ValueError, "review"):
                    runner.freeze(data, output)
                pilot.write_json(output / "visual_review.json", {"status": "reviewed", "reviewed_files": [], "notes": ["synthetic test; rendering tested separately"]})
                runner.freeze(data, output)
                runner.analyze(data, output)
                result = runner.read_json(output / "results.json")
                self.assertEqual(result["oracle"]["compared_channel_blocks"], 108)
                self.assertEqual(len(result["measurements"]), 432)
                self.assertTrue(all(r["complete_condition"] for r in result["condition_summary"]))
                self.assertTrue(all(r["valid_windows"] == 18 for r in result["measurements"]))
                runner.verify_freeze(data, output)
                with self.assertRaisesRegex(ValueError, "Already frozen"):
                    runner.freeze(data, output)

    def test_small_bdf_full_signal_path_without_network(self):
        fs = 256
        x, _ = synthetic(seconds=270)
        logs = []
        for number, second in enumerate((8, 140), 1):
            a = second * fs
            x["Status"][a:a+5] = 61 << 10
            edge = a + 36
            x["Status"][edge:edge + 120*fs] += 16
            x["Status"][edge+1:edge + 120*fs] += 32
            for offset in (256, 768):
                x["Status"][a+offset:a+offset+5] += 1 << 10
            logs.append({"block": number, "rate_hz": 40.96, "load": "no", "carrier_inverted": False,
                         "visual_trials": [{"trigger": "254", "trial_start": str(t)} for t in (1., 3.)]})
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "fixture.bdf"
            write_bdf(path, x)
            channels, actual_fs, ranges, _ = qc.read_source(path)
            self.assertEqual(fs, actual_fs)
            np.testing.assert_array_equal(channels["Status"], x["Status"])
            for c in qc.RAW_CHANNELS:
                np.testing.assert_allclose(channels[c], x[c], atol=.016e-6, rtol=0)
            np.testing.assert_allclose(channels["Fpz"] - channels["Cheek"], x["Fpz"] - x["Cheek"], atol=.032e-6, rtol=0)
            decoded = pilot.decode_blocks(channels["Status"], fs, logs, P)
            self.assertTrue(all(b["visual_log_matches"] for b in decoded))
            self.assertEqual(decoded[0]["audio_sample"], 8*fs + 36)
            config = qc.default_protocol()
            detected = qc.detect_artifacts(channels, fs, ranges, config)
            decisions = qc.window_decisions("fp05", decoded, channels, fs, detected, P, config)
            self.assertEqual(len(decisions), 36)
            self.assertTrue(all(r["variants"]["primary"]["keep"] for r in decisions))
            for block in decoded:
                rows = [r for r in decisions if r["block"] == block["block"]]
                a, b = rows[0]["start_sample"], rows[-1]["stop_sample"]
                original = channels["Fz"][a:b] - channels["Nz"][a:b]
                spectra = qc.window_spectra(original, np.zeros(b-a, bool), fs, 40.96, P)
                result = qc.aggregate_windows(spectra, [r["variants"]["primary"]["keep"] for r in rows], 9)
                self.assertEqual(result["status"], "available")
                self.assertGreater(result["target_snr_db"], 30)

    def test_bdf_bad_units_missing_channel_and_truncation_fail_closed(self):
        x, _ = synthetic(seconds=2)
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "fixture.bdf"
            for kwargs in ({"bad_unit": "Fpz"}, {"omit": "Cheek"}):
                write_bdf(path, x, **kwargs)
                with self.assertRaises(qc.SourceUnavailable):
                    qc.read_source(path)
            write_bdf(path, x)
            path.write_bytes(path.read_bytes()[:-1])
            with self.assertRaises(ValueError):
                qc.read_source(path)

    def test_old_output_and_existing_revision_are_protected(self):
        for path in (runner.PILOT, runner.PILOT / "new", runner.PILOT.parent):
            with self.assertRaises(ValueError):
                runner.protect_output(path, fresh=True)
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "results.json").write_text("{}")
            with self.assertRaises(ValueError):
                runner.protect_output(d, fresh=True)
            with self.assertRaisesRegex(ValueError, "already exist"):
                runner.analyze(Path(d), Path(d))

    def test_hash_source_and_configuration_tamper_prevent_analysis(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            data, output = root / "data", root / "output"
            data.mkdir(); output.mkdir()
            (data / "source.bdf").write_bytes(b"synthetic source")
            (output / "protocol.json").write_text("{}")
            frozen = {"artifacts_sha256": {"protocol.json": pilot.sha256(output / "protocol.json")},
                      "source_sha256": {"source.bdf": pilot.sha256(data / "source.bdf")},
                      "code_sha256": {}, "protected_sha256": {}, "versions": runner.versions()}
            pilot.write_json(output / "protocol_freeze.json", frozen)
            runner.verify_freeze(data, output)
            for path in (data / "source.bdf", output / "protocol.json"):
                before = path.read_bytes()
                path.write_bytes(before + b"changed")
                with self.assertRaisesRegex(ValueError, "Hash mismatch"):
                    runner.analyze(data, output)
                self.assertFalse((output / "results.json").exists())
                path.write_bytes(before)
            frozen["code_sha256"] = {runner.CODE[0]: "0" * 64}
            pilot.write_json(output / "protocol_freeze.json", frozen)
            with self.assertRaisesRegex(ValueError, "Hash mismatch"):
                runner.verify_freeze(data, output)

    def test_unavailable_people_keep_every_block_and_window_in_report(self):
        rows = []
        for person in P["participants"]:
            fake = [{"block": i+1, "rate_hz": rate, "load": load} for i, (rate, load) in enumerate(
                (r, l) for r in P["rates_hz"] for l in ("no", "low", "high") for repeat in range(2))]
            rows.extend(runner.unavailable_windows(person, fake, P, "missing_aux"))
        summary = report.audit_summary(rows, [], P, qc.default_protocol())
        self.assertEqual((summary["physical_blocks"], summary["unique_time_windows"], summary["channel_windows"]), (54, 972, 1944))
        self.assertTrue(all(v["qc_unavailable_windows"] == 972 for v in summary["variants"].values()))

    def test_blinded_selection_is_reproducible_without_replacement_and_no_labels(self):
        x, ranges = synthetic()
        config = qc.default_protocol()
        detected = qc.detect_artifacts(x, 256, ranges, config)
        rows = qc.window_decisions("fp05", blocks(), x, 256, detected, P, config)
        first = report.select_examples(rows, config)
        self.assertEqual(first, report.select_examples(list(reversed(rows)), config))
        self.assertEqual(len(first), 5)
        self.assertEqual(len({r["window_id"] for r in first}), 5)
        self.assertTrue(all("rate_hz" not in r and "load" not in r and "snr" not in r for r in first))
        self.assertEqual(len(report.select_examples(rows[:2], config)), 2)


if __name__ == "__main__":
    unittest.main()
