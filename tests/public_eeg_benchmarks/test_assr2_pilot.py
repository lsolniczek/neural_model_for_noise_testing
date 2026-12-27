"""Independent timing, spectral, reconstruction and download checks for ASSR2."""
import copy
import io
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

from tools.public_eeg_benchmarks import fetch_assr2_pilot as fetch

try:
    import numpy as np
    from tools.public_eeg_benchmarks import assr2_pilot as pilot
except ImportError:
    np = None

ROOT = Path(__file__).resolve().parents[2]
PROTOCOL = json.loads((ROOT / "benchmarks/p12/assr2_pilot/protocol.json").read_text())


class MemorySource:
    def __init__(self, data):
        self.data, self.size = data, len(data)

    def read(self, start, length):
        if start < 0 or start + length > self.size:
            raise ValueError("invalid range")
        return self.data[start:start + length]


def zipped(name, payload, compression=zipfile.ZIP_DEFLATED):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", compression=compression) as archive:
        archive.writestr(name, payload)
    return stream.getvalue()


class ArchiveTests(unittest.TestCase):
    def test_nested_member_is_exact_and_existing_corruption_is_rejected(self):
        content = bytes(range(256)) * 2000
        inner = zipped("pilot.bdf", content)
        source = MemorySource(zipped("data_EEG.zip", inner, zipfile.ZIP_STORED))
        outer = fetch.directory(source, 0, source.size)["data_EEG.zip"]
        entries = fetch.directory(source, fetch.payload_offset(source, outer), outer.file_size)
        with tempfile.TemporaryDirectory() as d:
            output = Path(d) / "pilot.bdf"
            result = fetch.extract_member(source, entries["pilot.bdf"], output)
            self.assertEqual(output.read_bytes(), content)
            self.assertEqual(result["bytes"], len(content))
            output.write_bytes(content[:-1] + b"x")
            with self.assertRaisesRegex(ValueError, "CRC mismatch"):
                fetch.extract_member(source, entries["pilot.bdf"], output)

    def test_bad_archive_crc_does_not_publish_a_file(self):
        source = MemorySource(zipped("pilot.bdf", b"some data"))
        member = fetch.directory(source, 0, source.size)["pilot.bdf"]
        member.CRC ^= 1
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "pilot.bdf"
            with self.assertRaisesRegex(ValueError, "CRC mismatch"):
                fetch.extract_member(source, member, path)
            self.assertFalse(path.exists())
            self.assertFalse(path.with_suffix(".bdf.part").exists())

    def test_local_member_name_must_match_central_directory(self):
        source = MemorySource(zipped("pilot.bdf", b"data"))
        member = fetch.directory(source, 0, source.size)["pilot.bdf"]
        member.filename = "other.bdf"
        with self.assertRaisesRegex(ValueError, "names disagree"):
            fetch.payload_offset(source, member)


@unittest.skipIf(np is None, "ASSR2 numerical dependencies unavailable")
class TimingTests(unittest.TestCase):
    def fixture(self):
        status = np.zeros(4000, dtype=int)
        logs = []
        for index, (ttl, rate) in enumerate([(62, 20.48), (61, 40.96)]):
            start = 10 + index * 2000
            status[start:start + 10] |= ttl << 10
            status[start + 20:start + 1000] |= 16
            status[start + 21:start + 1000] |= 32
            for offset in [200, 500]:
                status[start + offset:start + offset + 10] |= 1 << 10
            logs.append({"block": index + 1, "rate_hz": rate, "load": "no", "carrier_inverted": False,
                         "visual_trials": [{"trigger": "254", "trial_start": str(t)} for t in [0.2, 0.5]]})
        return status, logs

    def test_actual_audio_edges_and_exact_visual_log_matching(self):
        status, logs = self.fixture()
        rows = pilot.decode_blocks(status, 1000, logs, PROTOCOL)
        self.assertEqual([r["audio_delay_ms"] for r in rows], [20, 20])
        self.assertTrue(all(r["visual_log_matches"] for r in rows))
        self.assertEqual(rows[0]["audio_left_sample"], 30)
        self.assertEqual(rows[0]["audio_right_sample"], 31)

    def test_missing_audio_edge_never_falls_back_to_trigger(self):
        status, logs = self.fixture()
        status[:2000] &= ~48
        rows = pilot.decode_blocks(status, 1000, logs, PROTOCOL)
        self.assertIsNone(rows[0]["audio_sample"])
        self.assertIsNone(rows[0]["audio_delay_ms"])
        self.assertEqual(rows[0]["timing_status"], "missing_audio_edge")

    def test_single_detector_is_usable_but_loss_is_reported(self):
        status, logs = self.fixture()
        status &= ~16
        rows = pilot.decode_blocks(status, 1000, logs, PROTOCOL)
        self.assertEqual(rows[0]["audio_delay_ms"], 21)
        self.assertIsNone(rows[0]["audio_left_sample"])

    def test_wrong_condition_order_is_rejected(self):
        status, logs = self.fixture()
        logs[0]["rate_hz"] = 81.92
        with self.assertRaisesRegex(ValueError, "sequence mismatch"):
            pilot.decode_blocks(status, 1000, logs, PROTOCOL)

    def test_visual_marker_mismatch_is_not_silently_accepted(self):
        status, logs = self.fixture()
        logs[0]["visual_trials"][0]["trigger"] = "253"
        self.assertFalse(pilot.decode_blocks(status, 1000, logs, PROTOCOL)[0]["visual_log_matches"])


@unittest.skipIf(np is None, "ASSR2 numerical dependencies unavailable")
class MeasurementTests(unittest.TestCase):
    def fixture(self):
        fs, rate = 1024, 20.48
        n = int(PROTOCOL["eeg_window_seconds"] * PROTOCOL["eeg_windows_per_block"] * fs)
        t = PROTOCOL["eeg_window_start_seconds"] + np.arange(n) / fs
        x = 10e-6 * np.sin(2 * np.pi * rate * t) + 2e-6 * np.sin(2 * np.pi * (rate + 0.8) * t)
        return fs, rate, x, np.zeros(n, dtype=bool)

    def test_known_amplitude_and_neighbor_snr(self):
        fs, rate, x, clipped = self.fixture()
        row = pilot.measure_windows(x, clipped, fs, rate, PROTOCOL)
        self.assertAlmostEqual(row["mean_window_target_peak_amplitude_uv"], 10.0, places=3)
        self.assertAlmostEqual(row["target_snr_db"], 10 * np.log10(16 / (1.5 * 0.2**2)), places=2)
        self.assertEqual(row["independent_stimulus_blocks"], 1)
        self.assertIsNone(row["cross_trial_itpc"])
        self.assertIsNone(row["absolute_acoustic_phase"])
        self.assertGreater(row["within_block_phase_consistency"], 0.999)

    def test_phase_changes_preserve_power_but_destroy_consistency(self):
        fs, rate, x, clipped = self.fixture()
        original = pilot.measure_windows(x, clipped, fs, rate, PROTOCOL)
        windows = x.reshape(PROTOCOL["eeg_windows_per_block"], -1)
        windows[::2] *= -1
        flipped = pilot.measure_windows(x, clipped, fs, rate, PROTOCOL)
        self.assertAlmostEqual(original["target_snr_db"], flipped["target_snr_db"], places=10)
        self.assertLess(flipped["within_block_phase_consistency"], 1e-6)

    def test_clipping_and_flat_windows_are_counted_not_imputed(self):
        fs, rate, x, clipped = self.fixture()
        n = int(PROTOCOL["eeg_window_seconds"] * fs)
        clipped[5] = True
        x[n:2*n] = 0
        row = pilot.measure_windows(x, clipped, fs, rate, PROTOCOL)
        self.assertEqual(row["valid_windows"], 16)
        self.assertEqual([r["reason"] for r in row["rejected_windows"]], ["adc_clipped", "flat"])

    def test_non_bin_rate_is_not_rounded(self):
        fs, _, x, clipped = self.fixture()
        with self.assertRaisesRegex(ValueError, "exact spectral bin"):
            pilot.measure_windows(x, clipped, fs, 20.5, PROTOCOL)

    def test_large_amplitude_flag_does_not_select_on_outcome(self):
        fs, rate, x, clipped = self.fixture()
        row = pilot.measure_windows(x * 100, clipped, fs, rate, PROTOCOL)
        self.assertEqual(row["valid_windows"], 18)
        self.assertEqual(row["large_amplitude_flag_windows"], 18)

    def test_reconstruction_rms_and_three_expected_spectral_lines(self):
        p = copy.deepcopy(PROTOCOL)
        p["source_audio_duration_seconds"] = 6.25
        audio = pilot.reconstruct(40.96, p, -30.2)
        self.assertAlmostEqual(20 * np.log10(np.sqrt(np.mean(audio**2))), -30.2, places=10)
        # Independently estimate carrier and sidebands away from the fades.
        fs = p["source_audio_sample_rate_hz"]
        n = len(audio)
        t = np.arange(n) / fs
        w = np.hanning(n)
        amplitude = lambda f: abs(np.sum(audio * w * np.exp(-2j * np.pi * f * t)))
        carrier = amplitude(500)
        self.assertAlmostEqual(amplitude(500 - 40.96) / carrier, 0.5, places=4)
        self.assertAlmostEqual(amplitude(500 + 40.96) / carrier, 0.5, places=4)


if __name__ == "__main__":
    unittest.main()
