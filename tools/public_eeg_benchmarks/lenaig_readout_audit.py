"""Audit saved responses: local WC linearization, harmonics, and finite-replica noise."""
from __future__ import annotations

import numpy as np
from scipy import linalg, optimize, signal, special

from tools.public_eeg_benchmarks import lenaig_sensitivity as old
from tools.public_eeg_benchmarks.kv2tm import grouped_predictions, write_json

REVISION = 'p12_lenaig_readout_audit_v1'
READOUTS = {'power40': [0], 'power40_80': [0, 1]}
RATES = (40., 80.)
FAMILIES = ('constant_mean', 'acoustic_envelope', 'linear_filter', 'static_compression_linear', 'candidate')
FILTERS = tuple(old.rich.filter_bank(np.zeros(1)))
SOURCES = ('constant_mean', 'acoustic_envelope', *FILTERS, 'wc_tangent', 'wc_static_linear',
           'candidate_clean', 'candidate_development', 'candidate_confirmation')


def protocol():
    return {'revision': REVISION, 'scope': 'exploratory_audit_of_previously_exposed_simulations',
        'new_NMM_simulations': 0, 'new_EEG_samples': 0, 'profiles': old.profiles(),
        'readouts': READOUTS, 'rates_hz': list(RATES), 'window_seconds': [1., 9.],
        'linearization_input': 0., 'equilibrium_initial_guess': [.1, .1],
        'linearization_fit_to_data': False, 'discretization': 'four_RK4_substeps_ZOH_previous_state',
        'measurement': old.protocol()['measurement']['feature'],
        'noise_diagnostic': 'signed_mean_power_minus_estimated_variance_of_replica_mean',
        'recovery': {'runs': 100, 'people': 3, 'noise_sd': [0., .1, .3, .6], 'target_noise': .3,
            'seed': 2026092208, 'person_offset_sd': .5, 'log_person_gain_sd': .15,
            'within_person_carrier_feature_noise_correlation': .5, 'shared_carrier_noise_fraction': .1,
            'folds': 'leave_one_person_and_entire_carrier_out_all_features_together',
            'readout': 'one_shared_intercept_nonnegative_gain_all_features_train_only',
            'minimum_NMM_recovery': 80, 'maximum_false_NMM': 20, 'tie_tolerance': 1e-10,
            'sources': list(SOURCES), 'families': list(FAMILIES), 'mode': 'matched_profile_only',
            'paired_measurement_noise_across_profiles_and_readouts': True},
        'physical_calibration_qualified': False, 'human_EEG_analysis_allowed': False,
        'promotion_allowed': False, 'feature_selection_after_outcomes': False}


def rhs(state, x, snapshot):
    p = snapshot['parameters']
    ee, ei, ie, ii = snapshot['weights_ee_ei_ie_ii']
    te, ti = snapshot['sigmoid_thresholds']
    e, i = np.asarray(state, float)
    se = special.expit(ee*e-ei*i+p['baseline_excitation']+p['input_gain']*x/(1+x)-te)
    si = special.expit(ie*e-ii*i-ti)
    return np.array([(se-e)/p['tau_e_secs'], (si-i)/p['tau_i_secs']])


def linearization(snapshot):
    if (snapshot['revision'] != 'candidate_wc_ei_v1' or snapshot['config']['integration_substeps'] != 4 or
            snapshot['neutral_arousal'] != .5 or snapshot['integrator'] != 'rk4_zero_order_hold_v1'):
        raise ValueError('Unsupported frozen candidate contract')
    solution = optimize.root(lambda state: rhs(state, 0., snapshot), [.1, .1], tol=1e-12)
    eq = solution.x
    if not solution.success or not np.isfinite(eq).all() or np.any((eq<=0)|(eq>=1)) or np.max(abs(rhs(eq, 0., snapshot))) > 1e-10:
        raise ValueError('Equilibrium was not qualified')
    p = snapshot['parameters']
    ee, ei, ie, ii = snapshot['weights_ee_ei_ie_ii']
    se, si = eq*(1-eq)
    a = np.array([[(-1+ee*se)/p['tau_e_secs'], -ei*se/p['tau_e_secs']],
                  [ie*si/p['tau_i_secs'], (-1-ii*si)/p['tau_i_secs']]])
    b = np.array([[se*p['input_gain']/p['tau_e_secs']], [0.]])
    eigenvalues = np.linalg.eigvals(a)
    if np.any(eigenvalues.real >= 0):
        raise ValueError('Need a stable fixed point, not another parameter regime')
    augmented = np.zeros((3, 3)); augmented[:2, :2], augmented[:2, 2:] = a, b
    h = .001/4
    z = augmented*h
    step = np.eye(3)+z+z@z/2+np.linalg.matrix_power(z, 3)/6+np.linalg.matrix_power(z, 4)/24
    discrete = np.linalg.matrix_power(step, 4)
    exact = linalg.expm(.001*augmented)
    if np.max(abs(discrete-exact)) > 1e-6:
        raise ValueError('Linear RK4 discretization failed the independent ZOH check')
    return {'equilibrium': eq.tolist(), 'equilibrium_residual': float(max(abs(rhs(eq, 0., snapshot)))),
        'A': a.tolist(), 'B': b.tolist(), 'C': [[1., -1.]], 'Ad': discrete[:2, :2].tolist(),
        'Bd': discrete[:2, 2:].tolist(), 'initial_delta': (np.array(snapshot['initial_e_i'])-eq).tolist(),
        'eigenvalues_real_imag': [[float(x.real), float(x.imag)] for x in eigenvalues],
        'discrete_vs_exact_ZOH_max_abs': float(np.max(abs(discrete-exact))),
        'fit_to_NMM_or_EEG': False}


def kernel(model, samples=10000):
    a,b,c = np.asarray(model['Ad']), np.asarray(model['Bd']), np.asarray(model['C'])
    num, den = signal.ss2tf(a,b,c,np.zeros((1,1)))
    state = np.asarray(model['initial_delta']).copy()
    homogeneous = np.empty(samples)
    for n in range(samples):
        homogeneous[n] = (c@state)[0]
        state = a@state
    return num[0], den, homogeneous+model['equilibrium'][0]-model['equilibrium'][1]


def linear_trace(x, k, compressed=False):
    x = np.asarray(x, float)
    if x.ndim != 1 or len(x) != len(k[2]) or not np.isfinite(x).all() or np.any(x<0):
        raise ValueError('Expected complete nonnegative finite pooled input')
    return signal.lfilter(k[0], k[1], x/(1+x) if compressed else x)+k[2]


def coefficients(x):
    x = np.asarray(x, float)
    if x.shape != (10000,) or not np.isfinite(x).all():
        raise ValueError('Need complete 10-second response at 1 kHz')
    part = x[1000:9000]-x[1000:9000].mean()
    return 2*np.fft.rfft(part)[[320,640]]/8000


def noise_diagnostic(z):
    """Ears x independent replicas x frequencies. Signed correction; never log negative power."""
    z = np.asarray(z, complex)
    if z.ndim != 3 or z.shape[0] != 2 or z.shape[1] < 2 or z.shape[2] != 2 or not np.isfinite(z).all():
        raise ValueError('Need two ears, independent replicas and two frequencies')
    mean = z.mean(axis=1)
    n = z.shape[1]
    variance_mean = np.sum(abs(z-mean[:,None,:])**2, axis=1)/(n*(n-1))
    power = np.mean(abs(mean)**2, axis=0)
    noise = variance_mean.mean(axis=0)
    unbiased = power-noise
    return [{'rate_hz': f, 'replicas_per_ear': n, 'coherent_power': float(power[j]),
        'estimated_noise_power_of_mean': float(noise[j]), 'signed_debiased_power': float(unbiased[j]),
        'nonpositive_debiased_power': bool(unbiased[j] <= 0),
        'noise_to_coherent_power': float(noise[j]/power[j]) if power[j] > 0 else None}
        for j,f in enumerate(RATES)]


def log_powers(ears):
    z = np.asarray(ears, complex)
    if z.ndim != 3 or z.shape[0] != 2 or z.shape[2] != 2 or not z.shape[1] or not np.isfinite(z).all():
        raise ValueError('Need ears x replicas x two frequencies')
    power = np.mean(abs(z.mean(axis=1))**2,axis=0)
    return (10*np.log10(np.maximum(power,1e-30))).tolist()


def waveform_error(candidate, approximation):
    y, x = np.asarray(candidate,float), np.asarray(approximation,float)
    if y.shape != (10000,) or x.shape != y.shape or not np.isfinite([y,x]).all():
        raise ValueError('Need two complete finite responses')
    y, x = y[1000:9000], x[1000:9000]
    yc,xc = y-y.mean(), x-x.mean()
    den = np.linalg.norm(yc)
    return {'relative_demeaned_RMS_error': float(np.linalg.norm(xc-yc)/den) if den > 0 else None,
            'mean_difference': float(x.mean()-y.mean()), 'scale_or_lag_fitted': False}


def extract(cache, manifest):
    expected = old.grid()
    if len(manifest['conditions']) != len(expected):
        raise ValueError('Need all 72 archived conditions')
    model = linearization(manifest['candidate_snapshot'])
    k = kernel(model)
    grouped, waveform = {}, []
    for row, original in zip(manifest['conditions'],expected):
        if any(row[key] != value for key,value in original.items()):
            raise ValueError('Reordered or incompatible archived grid')
        x = old.rich.load_trace(cache,row['input'])
        y = old.rich.load_trace(cache,row['candidate_zero_noise'])
        if x.shape != (10000,) or y.shape != (10000,):
            raise ValueError('Unexpected trace length')
        tangent, static = linear_trace(x,k), linear_trace(x,k,True)
        variants = {'acoustic_envelope': x, **old.rich.filter_bank(x), 'wc_tangent': tangent,
                    'wc_static_linear': static, 'candidate': y}
        clean = {name:coefficients(v) for name,v in variants.items()}
        replicas = row['candidate_noisy']
        if [(r['phase'],r['replica']) for r in replicas] != [(p,i) for p in old.PHASES for i in range(4)]:
            raise ValueError('Need four ordered independent replicas in each phase')
        noisy = {p:np.array([coefficients(old.rich.load_trace(cache,r['trace'])) for r in replicas if r['phase']==p]) for p in old.PHASES}
        grouped[(row['profile_id'],row['carrier'],row['ear'])] = (clean,noisy)
        phase = {}
        for name in ('wc_tangent','wc_static_linear'):
            phase[name] = [float(np.angle(clean[name][j]/clean['candidate'][j]))
                           if abs(clean['candidate'][j]) > 1e-15 else None for j in range(2)]
        waveform.append({key:row[key] for key in ('condition_id','profile_id','carrier','ear')} |
            {'wc_tangent':waveform_error(y,tangent),'wc_static_linear':waveform_error(y,static),
             'phase_error_40_80_radians':phase,'input_peak':float(max(x)),
             'input_compression_max_fractional_reduction':float(max(x/(1+x)))})
    rows, noise_rows = [], []
    for p in old.profiles():
        for carrier in old.CARRIERS:
            ears = [grouped[(p['id'],carrier,e)] for e in ('left','right')]
            rows.append({'profile_id':p['id'],'carrier':carrier,
                'clean':{name:log_powers([[e[0][name]] for e in ears]) for name in ears[0][0]},
                'noisy':{phase:log_powers([e[1][phase] for e in ears]) for phase in old.PHASES}})
            for phase in old.PHASES:
                for diagnostic in noise_diagnostic([e[1][phase] for e in ears]):
                    noise_rows.append({'profile_id':p['id'],'carrier':carrier,'phase':phase,**diagnostic})
    return {'linearization':model,'waveform_comparisons':waveform,'conditions':rows,'noise_diagnostics':noise_rows}


def matrices(rows, readout):
    bins = READOUTS[readout]
    if [r['carrier'] for r in rows] != list(old.CARRIERS):
        raise ValueError('Need all four ordered carriers')
    def get(names):
        return np.asarray([[r['clean'][name][j] for r in rows for j in bins] for name in names])
    return {'constant_mean':np.ones((1,4*len(bins))), 'acoustic_envelope':get(['acoustic_envelope']),
        'linear_filter':get([*FILTERS,'wc_tangent']), 'static_compression_linear':get(['wc_static_linear']),
        'candidate':get(['candidate'])}


def synthetic_observations(curve, source_index, noise_index, readout):
    p = protocol()['recovery']
    curve = np.asarray(curve,float)
    bins = READOUTS[readout]
    if curve.shape != (4,len(bins)) or not np.isfinite(curve).all():
        raise ValueError('Need carrier x feature curve')
    truth = (curve-curve.mean())/curve.std() if curve.std()>1e-12 else np.zeros_like(curve)
    rng = np.random.default_rng(np.random.SeedSequence([p['seed'],source_index,noise_index]))
    runs, people = p['runs'], p['people']
    offset = rng.normal(0,p['person_offset_sd'],(runs,people,1,1))
    gain = np.exp(rng.normal(0,p['log_person_gain_sd'],(runs,people,1,1)))
    common = rng.normal(size=(runs,people,4,1))
    separate = rng.normal(size=(runs,people,4,2))
    shared = rng.normal(0,p['shared_carrier_noise_fraction'],(runs,1,4,1))
    correlation = p['within_person_carrier_feature_noise_correlation']
    noise = p['noise_sd'][noise_index]*(shared+np.sqrt(correlation)*common+np.sqrt(1-correlation)*separate)
    return (offset+gain*truth[None,None,:,:]+noise[:,:,:,bins]).reshape(runs,people,-1)


def gates(rows):
    target = [r for r in rows if r['noise_sd']==.3]
    if len(target)!=len(SOURCES) or {r['source'] for r in target} != set(SOURCES):
        raise ValueError('Need every clean source and both cached noisy candidate sources')
    for r in target:
        counts = r['selection_counts']
        if (r['runs']!=100 or set(counts)!={*FAMILIES,'tie'} or
                any(type(v) is not int or v<0 for v in counts.values()) or sum(counts.values())!=100):
            raise ValueError('Invalid recovery counts')
    by_name = {r['source']:r['selection_counts']['candidate'] for r in target}
    simple = [n for n in SOURCES if not n.startswith('candidate_')]
    clean = by_name['candidate_clean']>=80 and all(by_name[n]<=20 for n in simple)
    noisy = all(by_name['candidate_'+p]>=80 for p in old.PHASES)
    worst = max(simple,key=lambda n:by_name[n])
    return {'clean_source_gate_passed':clean,'cached_noisy_NMM_gate_passed':noisy,'passed':clean and noisy,
            'NMM_correct_clean':by_name['candidate_clean'],'NMM_correct_development':by_name['candidate_development'],
            'NMM_correct_confirmation':by_name['candidate_confirmation'],'worst_false_NMM':by_name[worst],'worst_source':worst}


def recover(rows, readout):
    features = matrices(rows,readout)
    bins = READOUTS[readout]
    result = []
    for si,name in enumerate(SOURCES):
        if name=='constant_mean': curve=np.zeros((4,len(bins)))
        elif name.startswith('candidate_'):
            phase=name.removeprefix('candidate_')
            curve=np.array([[r['clean']['candidate'][j] if phase=='clean' else r['noisy'][phase][j] for j in bins] for r in rows])
        else: curve=np.array([[r['clean'][name][j] for j in bins] for r in rows])
        for ni,noise in enumerate(protocol()['recovery']['noise_sd']):
            y = synthetic_observations(curve,si,ni,readout)
            pred = grouped_predictions(features,y,np.repeat(old.CARRIERS,len(bins)))
            mae = np.column_stack([np.mean(abs(pred[name]-y),axis=(1,2)) for name in FAMILIES])
            winning = mae<=mae.min(axis=1,keepdims=True)+1e-10
            unique=winning.sum(axis=1)==1
            counts={name:int(np.sum(unique & winning[:,i])) for i,name in enumerate(FAMILIES)}
            counts['tie']=int(np.sum(~unique))
            result.append({'source':name,'noise_sd':noise,'runs':100,'selection_counts':counts,
                'NMM_fraction_wilson_95':old.rich.wilson(counts['candidate'],100),
                'mean_MAE':{n:float(mae[:,i].mean()) for i,n in enumerate(FAMILIES)}})
    return {'rows':result,**gates(result)}


def design(features):
    if len(features['conditions'])!=36 or len(features['waveform_comparisons'])!=72 or len(features['noise_diagnostics'])!=144:
        raise ValueError('Incomplete audit features')
    panels=[]
    for readout in READOUTS:
        for p in old.profiles():
            rows=[r for r in features['conditions'] if r['profile_id']==p['id']]
            panels.append({'readout':readout,'profile_id':p['id'],**recover(rows,readout)})
    summary={'rows':[{k:v for k,v in p.items() if k!='rows'} for p in panels],
        'all_profiles_passed':{r:all(p['passed'] for p in panels if p['readout']==r) for r in READOUTS},
        'waveform_error_range':{name:[min(r[name]['relative_demeaned_RMS_error'] for r in features['waveform_comparisons']),
                                     max(r[name]['relative_demeaned_RMS_error'] for r in features['waveform_comparisons'])]
                                for name in ('wc_tangent','wc_static_linear')},
        'noise_nonpositive_debiased_power':{str(int(f)):sum(r['nonpositive_debiased_power'] for r in features['noise_diagnostics'] if r['rate_hz']==f) for f in RATES},
        'new_NMM_simulations':0,'human_EEG_analysis_allowed':False,'physical_calibration_qualified':False,'promotion_allowed':False}
    summary['next_step']='independent_readout_check_and_playback_measurements' if summary['all_profiles_passed']['power40_80'] else 'audit_input_operating_range_and_physical_calibration_before_neural_tuning'
    return {'panels':panels,'summary':summary}
