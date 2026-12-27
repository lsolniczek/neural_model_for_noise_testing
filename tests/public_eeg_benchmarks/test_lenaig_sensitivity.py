import copy
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from scipy import signal
from scipy.io import wavfile

from tools.public_eeg_benchmarks import lenaig_sensitivity as s
from tools.public_eeg_benchmarks import run_lenaig_sensitivity as runner


def wav(pcm, fs=48000):
    stream = io.BytesIO()
    wavfile.write(stream, fs, pcm)
    return stream.getvalue()


def feature_fixture():
    rows = []
    for p in s.profiles():
        for i, carrier in enumerate(s.CARRIERS):
            rows.append({'profile_id': p['id'], 'carrier': carrier,
                'variants': {'acoustic_envelope': float(i), 'candidate': float(i),
                             **{k: float(i)+j for j, k in enumerate(s.rich.filter_bank(np.zeros(1)))}},
                'candidate_noisy': dict.fromkeys(s.PHASES, float(i))})
    return {'conditions': rows}


def passing_recovery():
    rows = []
    for phase in s.PHASES:
        for source in ('constant_mean', 'acoustic_envelope', 'candidate', *s.rich.filter_bank(np.zeros(1))):
            n = 80 if source == 'candidate' else 20
            rows.append({'phase': phase, 'source': source, 'noise_sd': .3, 'runs': 100,
                'selection_counts': {'constant_mean': 100-n, 'acoustic_envelope': 0,
                                     'linear_filter': 0, 'candidate': n, 'tie': 0}})
    return rows


class AudioTests(unittest.TestCase):
    def test_pcm_exact_including_negative_full_scale_and_stereo_difference(self):
        pcm = np.tile(np.array([[-32768, 32767], [123, -41]], np.int16), (240000, 1))
        x = s.decode_original(wav(pcm))
        self.assertEqual(x.dtype, np.dtype('<f4'))
        np.testing.assert_array_equal(x.astype(float)*32768, pcm)
        self.assertFalse(np.array_equal(x[:, 0], x[:, 1]))

    def test_rejects_wrong_duration_rate_encoding_channels(self):
        for pcm, fs in ((np.zeros((480000, 2), np.float32), 48000),
                        (np.zeros((480000, 2), np.int16), 44100),
                        (np.zeros(480000, np.int16), 48000),
                        (np.zeros((48000, 2), np.int16), 48000)):
            with self.assertRaises(ValueError):
                s.decode_original(wav(pcm, fs))

    def test_preparation_preserves_original_ratios_and_detects_tampering(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            receipt_dir, raw, output = base/'receipts', base/'source', base/'prepared'
            receipt_dir.mkdir(); raw.mkdir()
            receipts = []
            for i, carrier in enumerate(s.CARRIERS):
                pcm = np.tile(np.array([[1000*(i+1), -100*(i+1)], [-500*(i+1), 50*(i+1)]], np.int16), (240000, 1))
                name = f'stimulus_{carrier}.wav'
                body = wav(pcm)
                (raw/name).write_bytes(body)
                receipts.append({'file': name, 'bytes': len(body), 'sha256': s.digest(body)})
            s.write_json(receipt_dir/'source_receipts.json', receipts)
            with patch.object(s, 'SOURCE', receipt_dir):
                manifest = s.make_audio(output, raw, 'hash')
                s.check_audio(output, manifest, raw, 'hash')
                self.assertAlmostEqual(manifest['audio'][2]['rms_dbfs']-manifest['audio'][0]['rms_dbfs'], 20*np.log10(2))
                self.assertAlmostEqual(manifest['audio'][1]['rms_dbfs']-manifest['audio'][0]['rms_dbfs'], -20.)
                path = output/'a0.f32'
                data = bytearray(path.read_bytes()); data[0] ^= 1; path.write_bytes(data)
                with self.assertRaises(ValueError):
                    s.check_audio(output, manifest, raw, 'hash')
                with self.assertRaises(FileExistsError):
                    s.make_audio(output, raw, 'hash')


class DesignTests(unittest.TestCase):
    def test_budget_profiles_and_unmeasured_scope(self):
        p = s.protocol()
        self.assertEqual(len(s.grid()), 72)
        self.assertEqual(len({r['condition_id'] for r in s.grid()}), 72)
        self.assertEqual(len(s.audio_grid()), 8)
        self.assertEqual(2*72*(1+2*4), p['simulation']['with_replay'])
        self.assertLessEqual(p['simulation']['with_replay'], p['simulation']['hard_limit'])
        self.assertEqual(len(s.profiles()), 9)
        self.assertEqual([p['reference_level_db'] for p in s.profiles()], [50.]*3+[60.]*3+[70.]*3)
        for p in s.profiles(): self.assertEqual(p['offsets_db'][1], 0.)
        self.assertFalse(s.protocol()['measured_calibration_available'])
        self.assertFalse(s.protocol()['new_human_EEG_analysis_allowed'])
        self.assertIsNone(s.protocol()['physical_SPL'])

    def test_fixed_reference_does_not_follow_scenario_or_confirmation(self):
        f = feature_fixture()
        reference = copy.deepcopy(s.predictor_rows(f, 'g50_bass', 'fixed_reference'))
        for row in f['conditions']:
            row['candidate_noisy']['confirmation'] += 1e6
            if row['profile_id'] != s.REFERENCE: row['variants']['candidate'] += 999
        for p in s.profiles():
            prediction = s.predictor_rows(f, p['id'], 'fixed_reference')
            self.assertEqual([r['variants'] for r in prediction], [r['variants'] for r in reference])
        self.assertNotEqual(s.predictor_rows(f, 'g50_bass', 'matched_profile')[0]['variants'], reference[0]['variants'])
        with self.assertRaises(ValueError): s.predictor_rows(f, 'g50_bass', 'best_profile')

    def test_held_person_and_carrier_cannot_change_own_prediction(self):
        features, _ = s.rich.matrices(s.scenario_rows(feature_fixture(), s.REFERENCE))
        y = np.random.default_rng(123).normal(size=(5, 3, 4))
        baseline = s.grouped_predictions(features, y, s.CARRIERS)
        changed = y.copy(); changed[:, 0, :] += 1e6
        new = s.grouped_predictions(features, changed, s.CARRIERS)
        for family in baseline: np.testing.assert_array_equal(new[family][:, 0], baseline[family][:, 0])
        changed = y.copy(); changed[:, :, 2] -= 1e6
        new = s.grouped_predictions(features, changed, s.CARRIERS)
        for family in baseline: np.testing.assert_array_equal(new[family][:, :, 2], baseline[family][:, :, 2])

    def test_missing_carrier_fails_before_fitting(self):
        f = feature_fixture(); f['conditions'].pop()
        with self.assertRaises(ValueError): s.scenario_rows(f, 'g70_treble')

    def test_identical_nmm_and_envelope_never_count_as_unique_recovery(self):
        rows = s.scenario_rows(feature_fixture(), s.REFERENCE)
        result = s.recover(rows, rows)
        self.assertFalse(result['recovery_gates_passed'])
        self.assertTrue(all(r['selection_counts']['candidate'] == 0 for r in result['rows']))
        self.assertEqual(len(result['rows']), 2*25*4)

    def test_gate_requires_both_phases_every_source_and_valid_counts(self):
        rows = passing_recovery()
        self.assertTrue(s.gate(rows))
        with self.assertRaises(ValueError): s.gate(rows[:-1])
        with self.assertRaises(ValueError): s.gate(rows+[rows[0]])
        bad = copy.deepcopy(rows); bad[0]['selection_counts']['candidate'] = 21
        with self.assertRaises(ValueError): s.gate(bad)
        bad[0]['selection_counts']['constant_mean'] = 79
        self.assertFalse(s.gate(bad))
        bad = copy.deepcopy(rows)
        next(r for r in bad if r['phase']=='confirmation' and r['source']=='candidate')['selection_counts'].update(candidate=79, constant_mean=21)
        self.assertFalse(s.gate(bad))

    def test_all_profiles_required_no_biological_promotion_on_synthetic_pass(self):
        panels = [{'mode': m, 'profile_id': p['id'], 'rows': passing_recovery(), 'numeric_valid': True, 'passed': True}
                  for m in s.MODES for p in s.profiles()]
        result = s.summarize(panels)
        self.assertTrue(result['robust_within_tested_grid'])
        self.assertFalse(result['new_human_EEG_analysis_allowed'])
        self.assertFalse(result['physical_calibration_qualified'])
        self.assertFalse(result['promotion_allowed'])
        with self.assertRaises(ValueError): s.summarize(panels[:-1])
        panels[0].update(numeric_valid=False, passed=False)
        self.assertFalse(s.summarize(panels)['robust_within_tested_grid'])


class MeasurementTests(unittest.TestCase):
    def test_fft_against_direct_complex_projection_and_window_bounds(self):
        t = np.arange(10000)/1000
        x = 7 + 3*np.cos(2*np.pi*40*t+.7)
        oracle = 2*np.sum((x[1000:9000]-7)*np.exp(-2j*np.pi*40*np.arange(8000)/1000))/8000
        np.testing.assert_allclose(s.coefficient(x), oracle, atol=1e-11)
        np.testing.assert_allclose(s.coefficient(x), 3*np.exp(.7j), atol=1e-11)
        x[:1000], x[9000:] = 1e10, -1e10
        np.testing.assert_allclose(s.coefficient(x), oracle, atol=1e-11)
        for bad in (np.zeros(9000), np.full(10000,np.nan)):
            with self.assertRaises(ValueError): s.coefficient(bad)

    def test_average_replicas_before_power_then_ears_without_phase_cancellation(self):
        self.assertAlmostEqual(s.stereo_log_power([[2, 4], [-2, -4]]), 10*np.log10(9))
        self.assertEqual(s.stereo_log_power([[1], [-1]]), 0.)
        self.assertEqual(s.stereo_log_power([[1, -1], [1, -1]]), -300.)
        with self.assertRaises(ValueError): s.stereo_log_power([[np.nan], [1]])
        with self.assertRaises(ValueError): s.stereo_log_power([[1]])

    def test_filters_at_one_rate_differ_by_log_power_offset_in_steady_state(self):
        t = np.arange(10000)/1000
        differences = []
        for amplitude in (.1, .5, 1., 3.):
            x = amplitude*np.cos(2*np.pi*40*t)
            filtered = s.rich.filter_bank(x)
            differences.append([20*np.log10(abs(s.coefficient(v)/s.coefficient(x))) for v in filtered.values()])
        np.testing.assert_allclose(differences, np.tile(differences[0], (4, 1)), atol=1e-9)
        b,a = signal.iirpeak(40, 1, fs=1000)
        _,h = signal.freqz(b,a,worN=[40.],fs=1000)
        np.testing.assert_allclose(s.coefficient(s.rich.filter_bank(np.cos(2*np.pi*40*t))['res_f40_q1']), h[0], atol=1e-10)


class ExtractionTests(unittest.TestCase):
    def fixture(self):
        t = np.arange(10000)/1000
        x = .2+.1*np.cos(2*np.pi*40*t)
        audio = {'protocol_sha256':'p', 'audio':[{**r,'sha256':'a'} for r in s.audio_grid()]}
        rows = []
        for r in s.grid():
            noisy = [{'phase':p,'replica':i,'seed_hex':s.digest(f"{r['carrier']}/{r['ear']}/{p}/{i}".encode()), 'trace':{}}
                     for p in s.PHASES for i in range(4)]
            rows.append({**r, 'audio_sha256':'a','input':{},'candidate_zero_noise':{},'candidate_noisy':noisy,
                'input_peak':float(max(x)), 'drive_limit_exceeded_samples':0,'virtual_level_db_50_8000':60.})
        return x, audio, {'protocol_sha256':'p','conditions':rows}

    def test_full_extraction_has_36_conditions_64_paired_seeds_and_two_ears(self):
        x,a,m = self.fixture()
        with patch.object(s.rich,'load_trace',return_value=x):
            result = s.extract(Path('.'),m,a,'p')
        self.assertEqual(len(result['conditions']),36)
        self.assertEqual(len(result['input_diagnostics']),72)
        self.assertEqual(result['independent_seed_addresses'],64)
        self.assertEqual(len(result['conditions'][0]['ear_clean_log_power']),2)

    def test_incomplete_grid_or_unpaired_noise_fails(self):
        x,a,m = self.fixture()
        with patch.object(s.rich,'load_trace',return_value=x):
            bad = copy.deepcopy(m); bad['conditions'].pop()
            with self.assertRaises(ValueError): s.extract(Path('.'),bad,a,'p')
            bad = copy.deepcopy(m); bad['conditions'][8]['candidate_noisy'][0]['seed_hex'] = 'f'*64
            with self.assertRaises(ValueError): s.extract(Path('.'),bad,a,'p')
            bad = copy.deepcopy(m); bad['conditions'][0]['candidate_noisy'].pop()
            with self.assertRaises(ValueError): s.extract(Path('.'),bad,a,'p')
            bad = copy.deepcopy(m); bad['conditions'][0]['audio_sha256'] = 'changed'
            with self.assertRaises(ValueError): s.extract(Path('.'),bad,a,'p')

    def test_source_and_existing_output_paths_cannot_be_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            for output, cache in ((base,base/'new'), (s.SOURCE/'new',base/'new'), (base/'source/new',base/'new')):
                with self.assertRaises(ValueError): runner.fresh_paths(output, cache, base/'source',base/'headers')

    def test_bridge_identity_and_simulation_budget_are_checked(self):
        m = {'source_sha256':{k:runner.sha256(runner.ROOT/p) for k,p in runner.SOURCE_MAP.items()},
             'revision':s.REVISION,'protocol_sha256':'p','simulation':s.protocol()['simulation'],
             'ear_simulations':648,'physical_SPL':None,'measured_calibration_available':False}
        runner.check_manifest(m,'p')
        for key,value in (('ear_simulations',649),('physical_SPL',60.),('source_sha256',{})):
            with self.assertRaises(ValueError): runner.check_manifest({**m,key:value},'p')


if __name__ == '__main__':
    unittest.main()
