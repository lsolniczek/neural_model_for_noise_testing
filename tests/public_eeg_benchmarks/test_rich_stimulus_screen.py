import copy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from scipy import signal

from tools.public_eeg_benchmarks import rich_stimulus_screen as s
from tools.public_eeg_benchmarks import run_rich_stimulus_screen as runner


class StimulusTests(unittest.TestCase):
    def test_budget_grid_and_disjoint_carrier_seeds(self):
        rows = s.grid()
        self.assertEqual(len(rows), 130)
        self.assertEqual(len({r['condition_id'] for r in rows}), 130)
        self.assertEqual(2 * len(rows) * 5, 1300)
        self.assertLessEqual(1300, s.protocol()['simulation']['hard_limit'])
        seeds = [{r['carrier_seed'] for r in rows if r['phase'] == phase} for phase in s.PHASES]
        self.assertFalse(seeds[0] & seeds[1])
        for phase in s.PHASES:
            for carrier in s.CARRIERS:
                group = [r for r in rows if r['phase'] == phase and r['carrier'] == carrier]
                self.assertEqual(len(group), 13 if carrier == 'tone' else 26)
                self.assertEqual(sum(r['control'] for r in group), 1 if carrier == 'tone' else 2)

    def test_rms_ramps_and_peak_for_every_carrier(self):
        for kind in s.CARRIERS:
            carrier = s.carrier_wave(kind, 33)
            for rate, depth in [(4., .25), (64., 1.), (0., 0.)]:
                audio = s.render({'rate_hz': rate, 'depth': depth}, carrier)
                self.assertEqual(audio.dtype, np.dtype('<f4'))
                self.assertEqual(len(audio), 720000)
                self.assertEqual((audio[0], audio[-1]), (0., 0.))
                self.assertLess(np.max(abs(audio)), 1.)
                self.assertAlmostEqual(20*np.log10(np.sqrt(np.mean(audio.astype(float)**2))), -30.2, places=6)

    def test_reproducible_independent_noise_and_pink_power_law(self):
        white, pink = s.carrier_wave('white', 21), s.carrier_wave('pink', 21)
        np.testing.assert_array_equal(white, s.carrier_wave('white', 21))
        self.assertLess(abs(np.corrcoef(white, s.carrier_wave('white', 22))[0, 1]), .02)
        f = np.fft.rfftfreq(len(white), 1/48000)
        w, p = abs(np.fft.rfft(white))**2, abs(np.fft.rfft(pink))**2
        band = (f >= 200) & (f <= 6000)
        self.assertLess(w[~band].sum()/w.sum(), 1e-25)
        np.testing.assert_allclose(p[band]/w[band], 1/f[band], rtol=1e-8)
        with self.assertRaises(ValueError):
            s.carrier_wave('unsupported', 1)


class MeasurementTests(unittest.TestCase):
    def test_coefficient_matches_complex_oracle_and_ignores_guard(self):
        t = np.arange(15000)/1000
        for rate in s.RATES:
            x = 7 + 3*np.cos(2*np.pi*rate*t + .4)
            actual = s.coefficient(x, rate)
            np.testing.assert_allclose(actual, 3*np.exp(.4j), atol=1e-11)
            part = x[2000:14000] - x[2000:14000].mean()
            oracle = 2*np.sum(part*np.exp(-2j*np.pi*rate*np.arange(len(part))/1000))/len(part)
            np.testing.assert_allclose(actual, oracle, atol=1e-11)
            x[:2000], x[14000:] = 1e12, -1e12
            np.testing.assert_allclose(s.coefficient(x, rate), actual)

    def test_coherent_average_is_before_power(self):
        self.assertAlmostEqual(s.log_power([2+0j, 4+0j]), 10*np.log10(9))
        self.assertEqual(s.log_power([1+0j, -1+0j]), -300.)
        with self.assertRaises(ValueError):
            s.log_power([np.nan])

    def test_incomplete_or_off_grid_measurements_fail(self):
        for trace, rate in [(np.zeros(13000), 4.), (np.full(15000, np.nan), 4.), (np.zeros(15000), 81.92)]:
            with self.assertRaises(ValueError):
                s.coefficient(trace, rate)

    def test_filter_transfer_functions_and_resonance(self):
        t = np.arange(15000)/1000
        x = np.cos(2*np.pi*40*t)
        filtered = s.filter_bank(x)
        self.assertEqual(len(filtered), 22)
        decay = np.exp(-1/(1000*.01))
        h = (1-decay)*np.exp(-2j*np.pi*.04)/(1-decay*np.exp(-2j*np.pi*.04))
        np.testing.assert_allclose(s.coefficient(filtered['lp_o2_tau0.01'], 40), h*h, atol=1e-10)
        for q in [.5, 1., 2.]:
            np.testing.assert_allclose(abs(s.coefficient(filtered[f'res_f40_q{q:g}'], 40)), 1., atol=1e-10)


class RecoveryTests(unittest.TestCase):
    def test_person_and_entire_rate_are_excluded_from_training(self):
        rng = np.random.default_rng(4)
        y = rng.normal(size=(2, 3, 12))
        features = {'example': rng.normal(size=(4, 12))}
        rates = np.repeat(s.RATES, 2)
        original = s.grouped_predictions(features, y, rates)['example']
        changed = y.copy()
        changed[:, 1, :] += 1000
        result = s.grouped_predictions(features, changed, rates)['example']
        np.testing.assert_allclose(result[:, 1], original[:, 1])
        changed = y.copy()
        changed[:, :, rates == 4] += 1000
        result = s.grouped_predictions(features, changed, rates)['example']
        np.testing.assert_allclose(result[:, :, rates == 4], original[:, :, rates == 4])

    def test_gate_checks_each_source_both_phases_and_boundaries(self):
        sources = ['constant_mean', 'acoustic_envelope', 'candidate', *s.filter_bank(np.zeros(1))]
        rows = [{'phase': phase, 'source': source, 'noise_sd': .3,
                 'NMM_fraction': .8 if source == 'candidate' else .2}
                for phase in s.PHASES for source in sources]
        self.assertTrue(s.gate(rows))
        with self.assertRaises(ValueError):
            s.gate(rows[:-1])
        changed = copy.deepcopy(rows)
        changed[-1]['NMM_fraction'] = .21
        self.assertFalse(s.gate(changed))
        changed = copy.deepcopy(rows)
        next(r for r in changed if r['phase'] == 'confirmation' and r['source'] == 'candidate')['NMM_fraction'] = .79
        self.assertFalse(s.gate(changed))

    def test_known_different_shapes_recovered_and_constant_ties(self):
        keys = list(s.filter_bank(np.zeros(1)))
        rows = [{'rate_hz': rate, 'variants': {'acoustic_envelope': float(i), 'candidate': float(i*i),
                    **{k: float(i) for k in keys}}, 'candidate_noisy': float(i*i)}
                for i, rate in enumerate(s.RATES)]
        config = s.protocol()
        config['recovery'].update(runs=8, noise_sd=[0.], target_noise=0., person_intercept_sd=0., log_person_gain_sd=0.)
        with patch.object(s, 'protocol', return_value=config):
            result = s.recover(rows, rows, 0)
        self.assertEqual(len(result['rows']), 50)
        for row in result['rows']:
            self.assertEqual(sum(row['selection_counts'].values()), 8)
            if row['source'] == 'candidate':
                self.assertEqual(row['selection_counts']['candidate'], 8)
            if row['source'] == 'constant_mean':
                self.assertEqual(row['selection_counts']['tie'], 8)

    def test_confirmation_uses_development_predictors(self):
        keys = list(s.filter_bank(np.zeros(1)))
        dev = [{'rate_hz': rate, 'variants': {'acoustic_envelope': float(i), 'candidate': float(i*i),
                    **{k: float(i) for k in keys}}, 'candidate_noisy': float(i*i)}
               for i, rate in enumerate(s.RATES)]
        confirm = copy.deepcopy(dev)
        for row in confirm:
            row['variants'] = {k: v + 100 for k, v in row['variants'].items()}
        expected, _ = s.matrices(dev)
        original = s.grouped_predictions
        checked = []
        def check(features, y, rates):
            for key in expected:
                np.testing.assert_array_equal(features[key], expected[key])
            checked.append(True)
            return original(features, y, rates)
        config = s.protocol()
        config['recovery'].update(runs=2, noise_sd=[.3])
        with patch.object(s, 'protocol', return_value=config), patch.object(s, 'grouped_predictions', side_effect=check):
            s.recover(dev, confirm, 0)
        self.assertEqual(len(checked), 50)

    def test_wilson_uncertainty_is_not_probability_of_truth(self):
        lo, hi = s.wilson(80, 100)
        self.assertAlmostEqual(lo, .711, places=3)
        self.assertAlmostEqual(hi, .867, places=3)


class IntegrityTests(unittest.TestCase):
    def test_full_grid_extraction_coherently_averages_neural_replicas(self):
        rows, audio = [], []
        for i, original in enumerate(s.grid()):
            row = {**original, 'audio_sha256': 'audio', 'input': {'scale': 1},
                   'candidate_zero_noise': {'scale': 2}, 'candidate_noisy': [
                       {'replica': j, 'seed_hex': f'{i*4+j:064x}', 'trace': {'scale': (-1)**j}}
                       for j in range(4)]}
            rows.append(row)
            audio.append({**original, 'sha256': 'audio', 'rms_dbfs': -30.2})
        t = np.arange(15000)/1000
        x = sum(np.cos(2*np.pi*r*t) for r in s.RATES)
        with patch.object(s, 'load_trace', side_effect=lambda _, desc: x*desc['scale']), \
             patch.object(s, 'filter_bank', side_effect=lambda y: {'lp_test': y}):
            result = s.extract_features('/unused', {'protocol_sha256': 'x', 'conditions': rows},
                                        {'protocol_sha256': 'x', 'conditions': audio}, 'x')
        self.assertEqual(len(result['conditions']), 72)
        self.assertEqual(len(result['controls']), 36)
        self.assertEqual(result['unique_neural_seeds'], 520)
        for row in result['conditions']:
            self.assertAlmostEqual(row['variants']['candidate'], 10*np.log10(4))
            self.assertEqual(row['candidate_noisy'], -300.)

    def test_trace_corruption_and_traversal_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            data = np.ones(3, dtype='<f8').tobytes()
            (base/'x').write_bytes(data)
            desc = {'file': 'x', 'samples': 3, 'dtype': 'float64_le', 'sha256': s.digest(data)}
            np.testing.assert_array_equal(s.load_trace(base, desc), np.ones(3))
            (base/'x').write_bytes(b'corrupted')
            with self.assertRaises(ValueError):
                s.load_trace(base, desc)
            desc['file'] = '../outside'
            with self.assertRaises(ValueError):
                s.load_trace(base, desc)

    def test_missing_grid_and_protocol_hash_rejected_before_io(self):
        for manifest in [{'protocol_sha256': 'wrong'}, {'protocol_sha256': 'x', 'conditions': []}]:
            with self.assertRaises(ValueError):
                s.extract_features('/unused', manifest, {'protocol_sha256': 'x', 'conditions': []}, 'x')

    def test_paths_preserve_previous_work_and_reject_reuse(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            runner.fresh_paths(base/'output', base/'cache')
            for output, cache in [(runner.OLD, base/'cache'), (base/'a', base/'a'),
                                   (base/'a', base/'a/nested'), (base, base/'cache')]:
                with self.assertRaises(ValueError):
                    runner.fresh_paths(output, cache)

    def test_stale_binary_rejected(self):
        with self.assertRaisesRegex(ValueError, 'Stale'):
            runner.check_binary_manifest({'source_sha256': {}}, 'unused')


if __name__ == '__main__':
    unittest.main()
