"""Prespecified virtual calibration stress test; never a measured EEG reconstruction."""
from __future__ import annotations

import hashlib
import io
from pathlib import Path

import numpy as np
from scipy.io import wavfile

from tools.public_eeg_benchmarks import rich_stimulus_screen as rich
from tools.public_eeg_benchmarks import lenaig_stimuli as source
from tools.public_eeg_benchmarks.kv2tm import grouped_predictions, write_json

REVISION = 'p12_lenaig_calibration_sensitivity_v1'
PHASES = ('development', 'confirmation')
MODES = ('fixed_reference', 'matched_profile')
CARRIERS = ('brownnoise', 'catspurring', 'cicadas', 'sinusoid')
SHAPES = {'flat': [0., 0., 0.], 'bass': [6., 0., -6.], 'treble': [-6., 0., 6.]}
REFERENCE = 'g60_flat'
SOURCE = source.ROOT / 'benchmarks/p12/lenaig_audio_qualification_v1'
digest = rich.digest


def profiles():
    return [{'id': f'g{int(level)}_{shape}', 'reference_level_db': level,
             'shape': shape, 'offsets_db': offsets}
            for level in (50., 60., 70.) for shape, offsets in SHAPES.items()]


def protocol():
    recovery = dict(rich.protocol()['recovery'])
    recovery.pop('panel_order')
    recovery.update(seed=2026092207, folds='leave_one_person_and_entire_carrier_out',
                    predictors='zero_noise_fixed_reference_or_matched_virtual_profile')
    return {'revision': REVISION, 'scope': 'virtual_calibration_stress_not_EEG_reconstruction',
        'simulation': {'carriers': list(CARRIERS), 'seconds': 10., 'audio_sample_rate_hz': 48000,
            'model_sample_rate_hz': 1000, 'noise_std': .015, 'noisy_replicas_per_phase': 4,
            'phases': list(PHASES), 'ears': ['left', 'right'], 'audio_count': 8, 'profile_count': 9,
            'ear_simulations': 648, 'with_replay': 1296, 'hard_limit': 1500, 'run_seed': 2026092206},
        'profiles': profiles(), 'reference_profile': REFERENCE, 'modes': list(MODES),
        'reference_tone': {'frequency_hz': 1000., 'rms_dbfs': -20.},
        'response_frequencies_hz': [50., 1000., 8000.],
        'measurement': {'rate_hz': 40., 'start_seconds': 1., 'end_seconds': 9.,
            'window': 'rectangular', 'remove_mean': True,
            'feature': '10log10_mean_ear_power_of_replica_mean_complex_coefficient',
            'power_floor': 1e-30, 'model_of_EEG_sensors': False},
        'recovery': recovery, 'linear_baseline': rich.protocol()['linear_baseline'],
        'seed_pairing': 'same_carrier_ear_phase_replica_across_profiles',
        'measurement_noise_pairing': 'same_source_phase_noise_across_profiles_and_modes',
        'input_normalization': False, 'physical_SPL': None, 'measured_calibration_available': False,
        'source_receipts_sha256': source.sha256(SOURCE/'source_receipts.json'),
        'new_human_EEG_analysis_allowed': False, 'promotion_allowed': False,
        'neural_parameter_fitting': False, 'drive_abs_limit': 4.}


def audio_grid():
    return [{'audio_id': f'a{i*2+ear}', 'carrier': carrier, 'ear': name,
             'source_file': f'stimulus_{carrier}.wav'}
            for i, carrier in enumerate(CARRIERS) for ear, name in enumerate(('left', 'right'))]


def grid():
    return [{'condition_id': f'c{i*8+j:03}', 'profile_id': p['id'], **row}
            for i, p in enumerate(profiles()) for j, row in enumerate(audio_grid())]


def decode_original(body):
    fs, pcm = wavfile.read(io.BytesIO(body))
    if fs != 48000 or pcm.dtype != np.int16 or pcm.shape != (480000, 2):
        raise ValueError('Require original 10-second PCM16 stereo at 48 kHz')
    # Every PCM16 / 32768 value is exactly representable as float32.
    return (pcm.astype(np.float32) / np.float32(32768)).astype('<f4')


def make_audio(directory, source_cache, protocol_hash):
    directory = Path(directory)
    receipts = {r['file']: r for r in source.load(SOURCE/'source_receipts.json')}
    audio = {}
    for carrier in CARRIERS:
        name = f'stimulus_{carrier}.wav'
        body = (Path(source_cache)/name).read_bytes()
        if digest(body) != receipts[name]['sha256'] or len(body) != receipts[name]['bytes']:
            raise ValueError('Original WAV identity changed')
        audio[carrier] = decode_original(body)
    directory.mkdir(parents=True, exist_ok=False)
    rows = []
    for original in audio_grid():
        channel = 0 if original['ear'] == 'left' else 1
        x = audio[original['carrier']][:, channel].copy()
        name = original['audio_id'] + '.f32'
        (directory/name).write_bytes(x.tobytes())
        rows.append({**original, 'file': name, 'samples': len(x), 'sha256': digest(x.tobytes()),
            'source_sha256': receipts[original['source_file']]['sha256'],
            'rms_dbfs': float(20*np.log10(np.sqrt(np.mean(x.astype(float)**2)))),
            'peak': float(np.max(abs(x)))})
    result = {'revision': REVISION, 'protocol_sha256': protocol_hash, 'audio': rows}
    write_json(directory/'manifest.json', result)
    return result


def check_audio(directory, manifest, source_cache, protocol_hash):
    if manifest['revision'] != REVISION or manifest['protocol_sha256'] != protocol_hash or len(manifest['audio']) != 8:
        raise ValueError('Wrong audio manifest or protocol')
    receipts = {r['file']: r for r in source.load(SOURCE/'source_receipts.json')}
    for row, expected in zip(manifest['audio'], audio_grid()):
        if any(row[k] != v for k, v in expected.items()) or row['file'] != row['audio_id']+'.f32':
            raise ValueError('Reordered or unsafe audio grid')
        body = (Path(source_cache)/row['source_file']).read_bytes()
        if digest(body) != receipts[row['source_file']]['sha256'] or row['source_sha256'] != digest(body):
            raise ValueError('Source identity mismatch')
        expected_data = decode_original(body)[:, 0 if row['ear'] == 'left' else 1].copy().tobytes()
        data = (Path(directory)/row['file']).read_bytes()
        if data != expected_data or digest(data) != row['sha256'] or row['samples'] != 480000:
            raise ValueError('Prepared audio does not exactly preserve PCM')


def coefficient(x):
    x = np.asarray(x, float)
    if x.shape != (10000,) or not np.isfinite(x).all():
        raise ValueError('Expected finite 10-second model response at 1 kHz')
    part = x[1000:9000]
    return 2*np.fft.rfft(part-part.mean())[320]/8000


def stereo_log_power(values):
    z = np.asarray(values, complex)
    if z.ndim != 2 or z.shape[0] != 2 or not z.shape[1] or not np.isfinite(z).all():
        raise ValueError('Need ears x replicas complex coefficients')
    return float(10*np.log10(max(float(np.mean(abs(z.mean(axis=1))**2)), 1e-30)))


def extract(cache, manifest, audio, protocol_hash):
    if manifest['protocol_sha256'] != protocol_hash or audio['protocol_sha256'] != protocol_hash:
        raise ValueError('Protocol hash mismatch')
    if len(manifest['conditions']) != 72 or len(audio['audio']) != 8:
        raise ValueError('Incomplete model grid')
    values, seeds, diagnostics = {}, {}, []
    audio_rows = {r['audio_id']: r for r in audio['audio']}
    for row, expected in zip(manifest['conditions'], grid()):
        if any(row[k] != v for k, v in expected.items()) or row['audio_sha256'] != audio_rows[row['audio_id']]['sha256']:
            raise ValueError('Model grid or audio identity changed')
        x = rich.load_trace(cache, row['input'])
        clean = rich.load_trace(cache, row['candidate_zero_noise'])
        variants = {'acoustic_envelope': x, 'candidate': clean, **rich.filter_bank(x)}
        item = {'variants': {k: coefficient(v) for k, v in variants.items()}, 'noisy': {p: [] for p in PHASES}}
        replicas = row['candidate_noisy']
        if [(r['phase'], r['replica']) for r in replicas] != [(p, i) for p in PHASES for i in range(4)]:
            raise ValueError('Missing, duplicated or reordered replicas')
        for r in replicas:
            key = (row['carrier'], row['ear'], r['phase'], r['replica'])
            if len(r['seed_hex']) != 64 or any(c not in '0123456789abcdef' for c in r['seed_hex']):
                raise ValueError('Invalid neural seed')
            if key in seeds and seeds[key] != r['seed_hex']:
                raise ValueError('Neural seeds not paired across profiles')
            seeds[key] = r['seed_hex']
            item['noisy'][r['phase']].append(coefficient(rich.load_trace(cache, r['trace'])))
        values[(row['profile_id'], row['carrier'], row['ear'])] = item
        peak, exceeded = float(np.max(abs(x))), int(np.sum(abs(x) > 4.))
        if not np.isclose(peak, row['input_peak'], rtol=0, atol=1e-14) or exceeded != row['drive_limit_exceeded_samples']:
            raise ValueError('Drive diagnostic mismatch')
        diagnostics.append({k: row[k] for k in ('condition_id', 'profile_id', 'carrier', 'ear',
            'virtual_level_db_50_8000', 'input_peak', 'drive_limit_exceeded_samples')})
    if len(seeds) != 64 or len(set(seeds.values())) != 64:
        raise ValueError('Expected 64 independent seed addresses, paired across nine profiles')
    rows = []
    for p in profiles():
        for carrier in CARRIERS:
            ears = [values[(p['id'], carrier, ear)] for ear in ('left', 'right')]
            variants = {k: stereo_log_power([[e['variants'][k]] for e in ears]) for k in ears[0]['variants']}
            rows.append({'profile_id': p['id'], 'carrier': carrier, 'variants': variants,
                'candidate_noisy': {phase: stereo_log_power([e['noisy'][phase] for e in ears]) for phase in PHASES},
                'ear_clean_log_power': [float(10*np.log10(max(abs(e['variants']['candidate'])**2, 1e-30))) for e in ears]})
    return {'conditions': rows, 'input_diagnostics': diagnostics, 'independent_seed_addresses': len(seeds),
            'ear_combination': protocol()['measurement']['feature']}


def scenario_rows(features, profile_id):
    rows = [r for r in features['conditions'] if r['profile_id'] == profile_id]
    if [r['carrier'] for r in rows] != list(CARRIERS):
        raise ValueError('Four ordered carriers required')
    return rows


def predictor_rows(features, scenario, mode):
    if mode not in MODES:
        raise ValueError('Unknown comparison mode')
    return scenario_rows(features, REFERENCE if mode == 'fixed_reference' else scenario)


def gate(rows):
    target = [r for r in rows if r['noise_sd'] == .3]
    expected = {(p, s) for p in PHASES for s in ('constant_mean', 'acoustic_envelope', 'candidate', *rich.filter_bank(np.zeros(1)))}
    if len(target) != len(expected) or {(r['phase'], r['source']) for r in target} != expected:
        raise ValueError('All sources and phases required')
    for row in target:
        counts = row['selection_counts']
        if (row['runs'] != 100 or set(counts) != {*rich.NAMES, 'tie'} or
                any(type(n) is not int or n < 0 for n in counts.values()) or sum(counts.values()) != 100):
            raise ValueError('Invalid recovery counts')
    return all(r['selection_counts']['candidate'] >= 80 if r['source'] == 'candidate'
               else r['selection_counts']['candidate'] <= 20 for r in target)


def recover(predictors, truth_rows):
    p = protocol()['recovery']
    features, filters = rich.matrices(predictors)
    output = []
    for pi, phase in enumerate(PHASES):
        sources = {'constant_mean': np.zeros(4),
            **{k: np.asarray([r['variants'][k] for r in truth_rows]) for k in ('acoustic_envelope', *filters)},
            'candidate': np.asarray([r['candidate_noisy'][phase] for r in truth_rows])}
        for si, (name, curve) in enumerate(sources.items()):
            truth = (curve-curve.mean())/curve.std() if curve.std() > 1e-12 else np.zeros(4)
            for ni, noise in enumerate(p['noise_sd']):
                rng = np.random.default_rng(np.random.SeedSequence([p['seed'], pi, si, ni]))
                offset = rng.normal(0, p['person_intercept_sd'], (100, 3, 1))
                gain = np.exp(rng.normal(0, p['log_person_gain_sd'], (100, 3, 1)))
                shared = rng.normal(0, noise*p['condition_noise_fraction'], (100, 1, 4))
                y = gain*truth[None, None, :] + offset + shared + rng.normal(0, noise, (100, 3, 4))
                predicted = grouped_predictions(features, y, CARRIERS)
                mae = np.column_stack([np.mean(abs(predicted[k]-y), axis=(1, 2)) for k in rich.NAMES])
                wins = mae <= mae.min(axis=1, keepdims=True) + p['tie_tolerance']
                unique = wins.sum(axis=1) == 1
                counts = {k: int(np.sum(unique & wins[:, i])) for i, k in enumerate(rich.NAMES)}
                counts['tie'] = int(np.sum(~unique))
                output.append({'phase': phase, 'source': name, 'noise_sd': noise, 'runs': 100,
                    'selection_counts': counts, 'NMM_fraction': counts['candidate']/100,
                    'NMM_fraction_wilson_95': rich.wilson(counts['candidate'], 100),
                    'mean_MAE': {k: float(mae[:, i].mean()) for i, k in enumerate(rich.NAMES)}})
    return {'rows': output, 'recovery_gates_passed': gate(output)}


def summarize(panels):
    expected = {(m, p['id']) for m in MODES for p in profiles()}
    if len(panels) != 18 or {(r['mode'], r['profile_id']) for r in panels} != expected:
        raise ValueError('Need every declared profile in both modes')
    summary = []
    for panel in panels:
        passed = gate(panel['rows']) and panel['numeric_valid']
        if passed != panel['passed']:
            raise ValueError('Panel status inconsistent with evidence')
        for phase in PHASES:
            target = [r for r in panel['rows'] if r['phase'] == phase and r['noise_sd'] == .3]
            nmm = next(r for r in target if r['source'] == 'candidate')
            worst = max((r for r in target if r['source'] != 'candidate'), key=lambda r: r['selection_counts']['candidate'])
            summary.append({'mode': panel['mode'], 'profile_id': panel['profile_id'], 'phase': phase,
                'NMM_correct': nmm['selection_counts']['candidate'],
                'worst_false_NMM': worst['selection_counts']['candidate'], 'worst_source': worst['source'], 'passed': passed})
    passed = {m: all(r['passed'] for r in panels if r['mode'] == m) for m in MODES}
    return {'rows': summary, 'all_profiles_passed': passed,
        'robust_within_tested_grid': passed['fixed_reference'], 'physical_calibration_qualified': False,
        'new_human_EEG_analysis_allowed': False, 'promotion_allowed': False,
        'next_step': ('obtain_physical_calibration_before_source_specific_design' if passed['fixed_reference'] else
                      'calibration_sensitive_obtain_measurements' if passed['matched_profile'] else
                      'audit_four_carrier_readout_before_more_simulations')}


def design(features):
    if len(features['conditions']) != 36 or len(features['input_diagnostics']) != 72:
        raise ValueError('Incomplete sensitivity features')
    panels = []
    for mode in MODES:
        for p in profiles():
            rows = scenario_rows(features, p['id'])
            result = recover(predictor_rows(features, p['id'], mode), rows)
            diagnostics = [d for d in features['input_diagnostics'] if d['profile_id'] == p['id']]
            numeric = len(diagnostics) == 8 and all(d['drive_limit_exceeded_samples'] == 0 for d in diagnostics)
            curves, _ = rich.matrices(rows)
            x, y = curves['acoustic_envelope'][0], curves['candidate'][0]
            slope = max(0., float(np.dot(x-x.mean(), y-y.mean())/np.dot(x-x.mean(), x-x.mean()))) if x.std() > 1e-12 else 0.
            residual = float(np.linalg.norm(y-y.mean()-slope*(x-x.mean()))/np.linalg.norm(y-y.mean())) if y.std() > 1e-12 else 0.
            panels.append({'mode': mode, 'profile_id': p['id'], **result, 'numeric_valid': numeric,
                'passed': numeric and result['recovery_gates_passed'], 'clean_NMM_envelope_affine_relative_residual': residual})
    return {'panels': panels, 'summary': summarize(panels)}
