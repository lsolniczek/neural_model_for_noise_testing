"""Paired-noise-burst design screen, with no fitting to human EEG."""
from __future__ import annotations

from pathlib import Path
import numpy as np
from tools.public_eeg_benchmarks import input_drive_contract as files
from tools.public_eeg_benchmarks import lenaig_readout_audit as tangent
from tools.public_eeg_benchmarks.rich_stimulus_screen import filter_bank

ROOT, sha, load, write, trace = files.ROOT, files.sha, files.load, files.write, files.trace
PROTOCOL = Path(__file__).with_name('paired_burst_protocol_v1.json')
LEVELS = [67, 70, 73]
GAPS = [25, 50, 100, 250, 500]
CS = [.001, .003, .01, .03, .1, .3, 1., 3., 10.]
PHASES = ['development', 'long_development', 'compatibility', 'confirmation', 'long_confirmation']
COUNTS = dict(zip(PHASES, [34, 4, 2, 33, 3]))
FAMILIES = ['zero', 'envelope', 'linear', 'compressor', 'compressor_linear']


def protocol():
    return load(PROTOCOL)


def validate_protocol(p):
    if p != protocol():
        raise ValueError('Unsupported protocol; new revision required')


def condition(realization, level, kind, gap=None, long=False):
    n, onset = (6000, 4000) if long else (4000, 2000)
    name = ('d' if realization == 0 else 'c') + ('_long' if long else '')
    id = f'{name}_l{level}_{kind}' + (f'_g{gap}' if gap is not None else '')
    if kind == 'silence':
        id = 'silence6' if long else 'silence4'
    return dict(id=id, realization=realization, level_db=level, kind=kind,
                gap_ms=gap, samples=n, onset_a_ms=onset)


def conditions(phase):
    if phase not in PHASES:
        raise ValueError('Unknown phase')
    if phase == 'compatibility':
        return [condition(0, 70, 'pair', 100), condition(0, None, 'silence')]
    real = int(phase.endswith('confirmation'))
    long = phase.startswith('long_')
    rows = []
    for level in LEVELS:
        if long:
            rows.append(condition(real, level, 'pair', 25, True))
        else:
            rows.append(condition(real, level, 'a'))
            for gap in GAPS:
                rows += [condition(real, level, kind, gap) for kind in ['b', 'pair']]
    if real == 0:
        rows.append(condition(0, None, 'silence', long=long))
    return rows


def audio_conditions():
    return [c for p in PHASES if p != 'compatibility' for c in conditions(p)]


def burst(realization, level):
    if realization not in [0, 1] or level not in LEVELS:
        raise ValueError('Unsupported carrier/level')
    rng = np.random.Generator(np.random.PCG64(np.random.SeedSequence([2026092305, realization])))
    x = rng.standard_normal(2400)
    z = np.fft.rfft(x)
    f = np.fft.rfftfreq(2400, 1/48000)
    z[(f < 200) | (f > 6000)] = 0
    x = np.fft.irfft(z, n=2400)
    ramp = .5*(1-np.cos(np.pi*np.arange(240)/239))
    x[:240] *= ramp
    x[-240:] *= ramp[::-1]
    x *= 10**((level-100)/20)/np.sqrt(np.mean(x*x))
    return x.astype('<f4')


def waveform(c):
    x = np.zeros(c['samples']*48, dtype='<f4')
    if c['kind'] != 'silence':
        b = burst(c['realization'], c['level_db'])
        a = c['onset_a_ms']*48
        if c['kind'] in ['a', 'pair']:
            x[a:a+2400] = b
        if c['kind'] in ['b', 'pair']:
            start = a+(50+c['gap_ms'])*48
            x[start:start+2400] = b
    return x


def audio_stats(x, c):
    x = np.asarray(x)
    if x.shape != (c['samples']*48,) or not np.isfinite(x).all() or np.max(abs(x)) >= 1:
        raise ValueError('Invalid audio samples/clipping')
    if not np.array_equal(x, waveform(c)):
        raise ValueError('Audio differs from frozen burst/time/level construction')
    result = dict(whole_rms=float(np.sqrt(np.mean(x.astype(float)**2))), peak=float(np.max(abs(x))))
    if c['kind'] == 'silence':
        return dict(result, active_rms=None, active_level_db=None, active_band_level_db=None, out_of_band_power_fraction=None)
    b = burst(c['realization'], c['level_db']).astype(float)
    rms = float(np.sqrt(np.mean(b*b)))
    level = 100+20*np.log10(rms)
    if abs(level-c['level_db']) > .01:
        raise ValueError('Active level differs')
    # Parseval over the active burst, with correct one-sided edge weights.
    power = abs(np.fft.rfft(b))**2/len(b)**2
    power[1:-1] *= 2
    f = np.fft.rfftfreq(len(b), 1/48000)
    band = float(power[(f >= 200) & (f <= 6000)].sum())
    return dict(result, active_rms=rms, active_level_db=float(level),
                active_band_level_db=float(100+10*np.log10(band)),
                out_of_band_power_fraction=float(1-band/power.sum()))


def prepare_audio(directory, protocol_path):
    validate_protocol(load(protocol_path))
    directory.mkdir()
    rows = []
    for c in audio_conditions():
        x = waveform(c)
        p = directory/(c['id']+'.f32')
        x.tofile(p)
        rows.append(dict(condition=c, file=p.name, sha256=sha(p), **audio_stats(x, c)))
    write(directory/'manifest.json', dict(protocol_sha256=sha(protocol_path), audio=rows))


def validate_audio(directory, protocol_path):
    m = load(directory/'manifest.json')
    if m['protocol_sha256'] != sha(protocol_path) or [r['condition'] for r in m['audio']] != audio_conditions():
        raise ValueError('Audio grid/protocol mismatch')
    for row in m['audio']:
        if row['file'] != row['condition']['id']+'.f32' or sha(directory/row['file']) != row['sha256']:
            raise ValueError('Audio SHA/path mismatch')
        stats = audio_stats(np.fromfile(directory/row['file'], dtype='<f4'), row['condition'])
        if any(row[k] != v for k, v in stats.items()):
            raise ValueError('Audio statistics changed')
    return m


def expected_snapshot():
    return load(ROOT/'benchmarks/p12/kv2tm_gain_screen_v1/model_manifest.json')['production_snapshot']


def labels():
    names = list(filter_bank(np.zeros(1)))+['wc_tangent']
    return dict(zero=[{}], envelope=[{}], linear=[dict(filter=n) for n in names],
                compressor=[dict(c=c) for c in CS],
                compressor_linear=[dict(c=c, filter=n) for c in CS for n in names])


def baselines(x, linear_model):
    x = np.asarray(x, float)
    if x.ndim != 1 or not len(x) or not np.isfinite(x).all() or np.any(x < 0):
        raise ValueError('Expected nonnegative full model input')
    k = tangent.kernel(linear_model, len(x))
    def filters(z):
        return np.array([*filter_bank(z).values(), tangent.linear_trace(z, k)])
    compressed = np.array([c*x/(c+x) for c in CS])
    return dict(zero=np.zeros((1, len(x))), envelope=x[None, :], linear=filters(x),
                compressor=compressed, compressor_linear=np.concatenate([filters(z) for z in compressed]))


def readout(y0, ya, yb, yab, start):
    arrays = [np.asarray(v, float) for v in [y0, ya, yb, yab]]
    shape = arrays[0].shape
    if (not shape or len(shape) not in [1, 2] or any(v.shape != shape or not np.isfinite(v).all() for v in arrays)
            or type(start) is not int or start < 0 or start+250 > shape[-1]):
        raise ValueError('Invalid readout arrays/window')
    zero, a, b, pair = [v[..., start:start+250] for v in arrays]
    iso, cond = b-zero, pair-a
    return dict(isolated=iso, conditional=cond, history=cond-iso)


def select_variant(x, y):
    x, y = np.asarray(x, float), np.asarray(y, float)
    if x.ndim != 2 or not len(x) or y.ndim != 1 or not len(y) or x.shape[1] != len(y) or not np.isfinite(x).all() or not np.isfinite(y).all():
        raise ValueError('Invalid training arrays')
    den = np.sum(x*x, axis=1)
    scales = np.maximum(0., np.divide(x@y, den, out=np.zeros(len(x)), where=den > 0))
    sse = np.sum((scales[:, None]*x-y)**2, axis=1)
    index = int(np.argmin(sse))
    return dict(variant_index=index, scale=float(scales[index]), training_sse=float(sse[index]))


def fit_folds(variants, target):
    """Only A-only and conditional training responses enter variant/scale fitting."""
    folds = []
    if np.shape(target['conditional']) != (5, 250) or np.shape(target['first']) != (250,):
        raise ValueError('Incomplete training response grid')
    n = len(variants['first'])
    if np.shape(variants['first']) != (n, 250) or np.shape(variants['conditional']) != (5, n, 250):
        raise ValueError('Incomplete training variant grid')
    for held, gap in enumerate(GAPS):
        train = [i for i in range(5) if i != held]
        x = np.concatenate([variants['first'], *[variants['conditional'][i] for i in train]], axis=1)
        y = np.concatenate([target['first'], *[target['conditional'][i] for i in train]])
        folds.append(dict(gap_ms=gap, train_gaps_ms=[GAPS[i] for i in train], **select_variant(x, y)))
    return folds


def predict_folds(variants, folds):
    if [f['gap_ms'] for f in folds] != GAPS:
        raise ValueError('Incomplete/reordered folds')
    result = {}
    for key in ['conditional', 'history']:
        values = np.asarray(variants[key], float)
        if values.ndim != 3 or values.shape[0] != 5 or values.shape[-1] != 250 or not np.isfinite(values).all():
            raise ValueError('Invalid prediction variants')
        pred = []
        for i, fold in enumerate(folds):
            j, a = fold['variant_index'], fold['scale']
            if type(j) is not int or not 0 <= j < values.shape[1] or not np.isfinite(a) or a < 0:
                raise ValueError('Invalid frozen fit')
            pred.append(a*values[i, j])
        result[key] = np.array(pred)
    return result


def score(target, prediction):
    for key in ['isolated', 'conditional', 'history']:
        if np.shape(target[key]) != (5, 250) or not np.isfinite(target[key]).all():
            raise ValueError('Incomplete target grid')
    rms = np.sqrt(np.mean(np.asarray(target['isolated'])**2, axis=1))
    if np.any(rms <= 1e-10):
        raise ValueError('insufficient_response')
    den = np.linalg.norm(target['isolated'])
    result = dict(history_fraction=float(np.linalg.norm(target['history'])/den), isolated_rms=rms.tolist())
    for key, name in [('conditional', 'response'), ('history', 'history')]:
        v = np.asarray(prediction[key], float)
        if v.shape != (5, 250) or not np.isfinite(v).all():
            raise ValueError('Invalid prediction grid')
        diff = v-target[key]
        result['error_'+name] = float(np.linalg.norm(diff)/den)
        result['per_gap_error_'+name] = (np.linalg.norm(diff, axis=1)/np.linalg.norm(target['isolated'], axis=1)).tolist()
    return result


def gate(rows):
    if [r['level_db'] for r in rows] != LEVELS:
        raise ValueError('Missing/reordered level panel')
    reasons = []
    for row in rows:
        if not np.isfinite(row['history_fraction']) or row['history_fraction'] < 0 or set(row['families']) != set(FAMILIES):
            raise ValueError('Invalid gate inputs')
        if row['history_fraction'] <= .01:
            reasons.append(dict(level_db=row['level_db'], reason='history_below_threshold'))
        for family in FAMILIES:
            for metric in ['error_response', 'error_history']:
                v = row['families'][family][metric]
                if not np.isfinite(v) or v < 0:
                    raise ValueError('Invalid gate error')
                if v <= .01:
                    reasons.append(dict(level_db=row['level_db'], family=family, metric=metric, reason='simple_model_within_threshold'))
    return dict(passed=not reasons, reasons=reasons, threshold=.01)


def final_decision(development, confirmation=None):
    if not development['passed']:
        if confirmation is not None:
            raise ValueError('Confirmation must not execute after a failed development gate')
        status = 'not_informative_for_current_nmm'
    elif confirmation is None:
        status = 'confirmation_required'
    else:
        status = 'candidate_for_noise_recovery' if confirmation['passed'] else 'not_replicated'
    return dict(status=status, default_gain=4, new_eeg=False, promotion_allowed=False)


def load_phase(cache, phase, protocol_path):
    """Check all reconstructed channels, inputs and states against the replay."""
    directory = cache/phase
    m, r = load(directory/'manifest.json'), load(cache/(phase+'_replay')/'manifest.json')
    if {k:v for k,v in m.items() if k != 'execution_seconds'} != {k:v for k,v in r.items() if k != 'execution_seconds'}:
        raise ValueError('Replay manifests differ')
    if (m['protocol_sha256'] != sha(protocol_path) or m['phase'] != phase or m['ear_simulations'] != COUNTS[phase]
            or m['audio_manifest_sha256'] != sha(cache/'audio/manifest.json') or not m['offline_parameters_only']
            or m['production_snapshot'] != expected_snapshot()):
        raise ValueError('Run identity/snapshot mismatch')
    paths = dict(bridge='src/bin/p12_paired_burst_bridge.rs', kernel='src/neural/candidate_dynamics.rs',
                 contract='src/input_drive.rs', protocol=str(PROTOCOL.relative_to(ROOT)))
    if m['source_sha256'] != {k:sha(ROOT/v) for k,v in paths.items()}:
        raise ValueError('Bridge source mismatch')
    if [row['condition'] for row in m['conditions']] != conditions(phase):
        raise ValueError('Incomplete/reordered run')
    p = m['level_profile']
    if p['reference_signal']['left_level_db_spl'] != 80. or p['reference_signal']['right_level_db_spl'] != 80. or p['reference_signal']['rms_dbfs'] != -20.:
        raise ValueError('Level reference changed')
    records, pairs = {}, 0
    for row in m['conditions']:
        c = row['condition']
        specs = {k:row[k] for k in ['input', 'channels']}
        specs.update({k:row['traces'][k] for k in ['response', 'excitation', 'inhibition']})
        values = {}
        for key, spec in specs.items():
            values[key] = trace(directory, spec)
            other = trace(cache/(phase+'_replay'), spec)
            if not np.array_equal(values[key], other):
                raise ValueError('Nonidentical replay '+c['id']+'/'+key)
            expected_n = c['samples']*(32 if key == 'channels' else 1)
            if len(values[key]) != expected_n:
                raise ValueError('Invalid trace length')
            pairs += 1
        channels = values['channels'].reshape(32, c['samples'])
        if np.max(abs(channels)) > 4:
            raise ValueError('Channel limit exceeded')
        pooled = np.zeros(c['samples'])
        for channel in channels:
            pooled += np.maximum(channel, 0.)
        pooled /= 32
        if not np.array_equal(pooled, values['input']) or row['traces']['solver_input_blake3'] != row['input']['blake3']:
            raise ValueError('Solver input is not the production pooling')
        e, i, y = [values[k] for k in ['excitation', 'inhibition', 'response']]
        if min(e.min(), i.min()) < 0 or max(e.max(), i.max()) > 1 or not np.array_equal(y, e-i):
            raise ValueError('Invalid neural state')
        values['specs'] = specs
        records[c['id']] = values
    combined = None
    if phase == 'compatibility':
        combined = trace(directory, m['combined'])
        if not np.array_equal(combined, trace(cache/(phase+'_replay'), m['combined'])):
            raise ValueError('Combined replay differs')
        pairs += 1
    elif m['combined'] is not None:
        raise ValueError('Unexpected combined output')
    return records, dict(phase=phase, replay_trace_pairs=pairs,
        completed_ear_trajectories=m['ear_simulations']+r['ear_simulations'],
        bridge_seconds=m['execution_seconds']+r['execution_seconds']), combined


def compatibility(development, compat, combined):
    rows = conditions('compatibility')
    checks = 0
    for c in rows:
        for key in ['channels', 'input', 'response', 'excitation', 'inhibition']:
            if not np.array_equal(development[c['id']][key], compat[c['id']][key]):
                raise ValueError('Production compatibility failed: '+c['id']+'/'+key)
            checks += 1
    mean = (development[rows[0]['id']]['response']+development[rows[1]['id']]['response'])*.5
    if not np.array_equal(mean, combined):
        raise ValueError('Production ear combination differs')
    return checks+1


def warmup(short_records, long_records, real):
    zero = short_records['silence4']['response']
    longer_zero = long_records['silence6']['response']
    drifts = [float(np.ptp(zero[1500:2000])), float(np.ptp(longer_zero[3500:4000]))]
    if any(v > 1e-10 for v in drifts):
        raise ValueError('invalid_preflight: unstable silence')
    rows = []
    for level in LEVELS:
        c, lc = condition(real, level, 'pair', 25), condition(real, level, 'pair', 25, True)
        z = (short_records[c['id']]['response']-zero)[2000:2800]
        long_z = (long_records[lc['id']]['response']-longer_zero)[4000:4800]
        den = np.linalg.norm(z)
        if den == 0:
            raise ValueError('invalid_preflight: zero warmup response')
        relative = float(np.linalg.norm(long_z-z)/den)
        if relative > 1e-6:
            raise ValueError('invalid_preflight: warmup changes response')
        rows.append(dict(level_db=level, relative_error=relative))
    return dict(silence_drift=drifts, level_checks=rows)


def build_panel(records, real, level, linear_model):
    zero = records['silence4']
    a = records[condition(real, level, 'a')['id']]
    bz, ba = baselines(zero['input'], linear_model), baselines(a['input'], linear_model)
    target = {k:[] for k in ['isolated', 'conditional', 'history']}
    frontend = {k:[] for k in target}
    variants = {f:{k:[] for k in target} for f in FAMILIES}
    target['first'] = (a['response']-zero['response'])[2000:2250]
    frontend['first'] = (a['input']-zero['input'])[2000:2250]
    for f in FAMILIES:
        variants[f]['first'] = (ba[f]-bz[f])[:, 2000:2250]
    for gap in GAPS:
        b = records[condition(real, level, 'b', gap)['id']]
        pair = records[condition(real, level, 'pair', gap)['id']]
        start = 2050+gap
        for key, destination in [('response', target), ('input', frontend)]:
            values = readout(zero[key], a[key], b[key], pair[key], start)
            for name, value in values.items():
                destination[name].append(value)
        bb, bp = baselines(b['input'], linear_model), baselines(pair['input'], linear_model)
        for f in FAMILIES:
            values = readout(bz[f], ba[f], bb[f], bp[f], start)
            for name, value in values.items():
                variants[f][name].append(value)
    for item in [target, frontend, *variants.values()]:
        for key in item:
            item[key] = np.asarray(item[key])
    return target, frontend, variants


def evaluate_panel(target, frontend, variants, frozen_folds=None):
    families = {}
    for f in FAMILIES:
        folds = fit_folds(variants[f], target) if frozen_folds is None else frozen_folds[f]
        pred = predict_folds(variants[f], folds)
        families[f] = dict(**score(target, pred), folds=folds,
                           predictions={k:v.tolist() for k,v in pred.items()})
    diagnostic = []
    for idx, gap in enumerate(GAPS):
        iso, cond = target['isolated'][idx], target['conditional'][idx]
        projection = float(np.dot(cond, iso)/np.dot(iso, iso))
        diagnostic.append(dict(gap_ms=gap, projection=projection,
            orthogonal_fraction=float(np.linalg.norm(cond-projection*iso)/np.linalg.norm(iso)),
            isolated_peak_ms=int(np.argmax(abs(iso))), conditional_peak_ms=int(np.argmax(abs(cond)))))
    front_den = np.linalg.norm(frontend['isolated'])
    return dict(history_fraction=families['zero']['history_fraction'], families=families,
                diagnostics=diagnostic, frontend_history_fraction=float(np.linalg.norm(frontend['history'])/front_den) if front_den else None,
                target={k:v.tolist() for k,v in target.items()}, frontend={k:v.tolist() for k,v in frontend.items()})


def analyze_development(cache, protocol_path):
    validate_protocol(load(protocol_path))
    records, checks, _ = load_phase(cache, 'development', protocol_path)
    longer, long_checks, _ = load_phase(cache, 'long_development', protocol_path)
    compat, compat_checks, combined = load_phase(cache, 'compatibility', protocol_path)
    controls = dict(warmup=warmup(records, longer, 0), production_matches=compatibility(records, compat, combined))
    lm = tangent.linearization(expected_snapshot())
    levels = [dict(level_db=l, **evaluate_panel(*build_panel(records, 0, l, lm))) for l in LEVELS]
    return dict(levels=levels, gate=gate(levels), controls=controls, linearization=lm,
                verification=[checks, long_checks, compat_checks], baseline_labels=labels())


def analyze_confirmation(cache, protocol_path, development):
    if not development['gate']['passed']:
        raise ValueError('Development did not qualify confirmation')
    records, checks, _ = load_phase(cache, 'confirmation', protocol_path)
    longer, long_checks, _ = load_phase(cache, 'long_confirmation', protocol_path)
    dev = load(cache/'development/manifest.json')
    ld = load(cache/'long_development/manifest.json')
    for dest, directory, manifest, id in [(records, 'development', dev, 'silence4'), (longer, 'long_development', ld, 'silence6')]:
        row = next(r for r in manifest['conditions'] if r['condition']['id'] == id)
        dest[id] = dict(input=trace(cache/directory, row['input']), response=trace(cache/directory, row['traces']['response']))
    lm = development['linearization']
    levels = []
    for l, old in zip(LEVELS, development['levels']):
        folds = {f:old['families'][f]['folds'] for f in FAMILIES}
        levels.append(dict(level_db=l, **evaluate_panel(*build_panel(records, 1, l, lm), frozen_folds=folds)))
    return dict(levels=levels, gate=gate(levels), controls=dict(warmup=warmup(records, longer, 1)), verification=[checks, long_checks])
