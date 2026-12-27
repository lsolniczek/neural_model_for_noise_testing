"""Synthetic level-growth controls. No EEG fitting or biological calibration."""
from __future__ import annotations
import numpy as np
from scipy import signal
from tools.public_eeg_benchmarks import input_drive_contract as old

ROOT, sha, load, write, trace = old.ROOT, old.sha, old.load, old.write, old.trace
GAINS = [4 * 2**(k/2) for k in range(-4, 5)]
LEVELS = list(range(40, 81, 5))
COUNTS = dict(clean=81, compat=2, long=27, ou=162, offsets=162)


def protocol():
    return dict(revision='p12_level_growth_preflight_v1', gains=GAINS, levels=LEVELS,
        sample_rate_hz=48000, model_sample_rate_hz=1000, carrier_hz=1000,
        modulation_hz=39.0625, depth=1., arousal=.5, run_seed=2026092302,
        clean_replica=0, ou_replicas=[1,2], noise_std=.015,
        noise_pairing='domain_separated_v1/direct/replica/left; paired across conditions and gains',
        main_seconds=10.24, long_seconds=20.48, window_samples=[1024,9216],
        late_window_samples=[11264,19456], ramp_samples=480,
        audio_scale='whole_10.24s_post_ramp_RMS; reuse_same_amplitude_for_long',
        reference_level_db=80, reference_rms_dbfs=-20, offsets_db=[-3,3],
        long_levels=[40,60,80], level_tolerance_db=.1,
        shape_threshold=.01, steady_tolerance=.01, zero_amplitude_threshold=1e-12,
        phase_counts=COUNTS, grid_trajectories_with_replay=864,
        compatibility_extra_trajectories=2, max_planned_trajectories=866,
        hard_limit=1000, max_simulation_seconds=900, max_cache_bytes=2**31,
        input_normalization=False, neural_parameter_fitting=False,
        physical_calibration=False, new_human_eeg=False, promotion_allowed=False)


def validate_protocol(p):
    if p != protocol():
        raise ValueError('Protocol changed; a new revision is required')


def conditions(phase):
    if phase not in COUNTS:
        raise ValueError('Unknown phase')
    rows=[]
    for offset in ([-3,3] if phase=='offsets' else [0]):
        for level in ([40,60,80] if phase=='long' else LEVELS):
            name=f'l{level}' if phase=='long' else f'o{offset}_{level}' if phase=='offsets' else f's{level}'
            rows.append(dict(id=name, level_db=level, offset_db=offset, seconds=20.48 if phase=='long' else 10.24))
    return rows


def base_waveform(samples):
    t=np.arange(samples)/48000
    x=np.sin(2*np.pi*1000*t)*(1+np.cos(2*np.pi*39.0625*t))
    ramp=.5-.5*np.cos(np.linspace(0,np.pi,480))
    x[:480]*=ramp; x[-480:]*=ramp[::-1]
    return x


def waveform(condition, reference_rms=None):
    if reference_rms is None:
        reference_rms=float(np.sqrt(np.mean(base_waveform(491520)**2)))
    x=base_waveform(round(condition['seconds']*48000))
    return (x*(10**((condition['level_db']+condition['offset_db']-100)/20)/reference_rms)).astype('<f4')


def audio_stats(x, samples):
    if x.shape!=(samples,) or not np.isfinite(x).all() or np.max(abs(x))>=1:
        raise ValueError('Invalid audio length, values or clipping')
    x=x.astype(float)
    f,p=signal.welch(x,fs=48000,window=np.hanning(8192),nperseg=8192,
                     noverlap=4096,detrend=False,scaling='density')
    rms=float(np.sqrt(np.mean(x*x)))
    band=float(np.sqrt(p[(f>=50)&(f<=8000)].sum()*48000/8192))
    if band<=0:
        raise ValueError('Silent stimulus')
    return dict(rms=rms,peak=float(np.max(abs(x))),virtual_level_db=float(100+20*np.log10(band)))


def prepare_audio(directory, phase, protocol_path):
    validate_protocol(load(protocol_path)); directory.mkdir()
    reference=float(np.sqrt(np.mean(base_waveform(491520)**2))); rows=[]
    for condition in conditions(phase):
        x=waveform(condition,reference); stats=audio_stats(x,len(x))
        if abs(stats['virtual_level_db']-condition['level_db']-condition['offset_db'])>.1:
            raise ValueError('Virtual level preflight failed')
        path=directory/(condition['id']+'.f32'); x.tofile(path)
        rows.append(dict(condition=condition,file=path.name,sha256=sha(path),**stats))
    write(directory/'manifest.json',dict(protocol_sha256=sha(protocol_path),audio=rows))


def amplitude(x, late=False):
    start,end=(11264,19456) if late else (1024,9216)
    if x.ndim!=1 or len(x)<end or not np.isfinite(x).all():
        raise ValueError('Invalid response/window')
    y=x[start:end]-np.mean(x[start:end])
    return float(2*abs(np.mean(y*np.exp(-2j*np.pi*39.0625*np.arange(len(y))/1000))))


def shape_comparison(power, gains=GAINS):
    q=np.asarray(power,dtype=float)
    if q.ndim!=2 or q.shape[0]!=len(gains) or q.shape[1]<2 or not np.isfinite(q).all() or np.any(q<0):
        raise ValueError('Expected finite nonnegative power curves')
    errors=np.zeros((len(gains),len(gains))); scales=np.zeros_like(errors)
    for i in range(len(gains)):
        for j in range(len(gains)):
            ni,nj=np.linalg.norm(q[i]),np.linalg.norm(q[j])
            if ni==0 or nj==0:
                errors[i,j]=float((ni==0)!=(nj==0)); continue
            # Normalize first for numerical stability; this is the same least squares scale.
            ui,uj=q[i]/ni,q[j]/nj
            a=max(0.,float(ui@uj))
            scales[i,j]=a*ni/nj
            errors[i,j]=np.linalg.norm(ui-a*uj)
    maximum=float(errors.max()); i,j=np.unravel_index(np.argmax(errors),errors.shape)
    return dict(relative_rms=errors.tolist(),scales=scales.tolist(),max_relative_rms=maximum,
                max_pair_gain=[gains[i],gains[j]],threshold=.01,
                status='gain_not_identifiable' if maximum<.01 else 'shape_gate_passed')


def cache_bytes(directory):
    return sum(p.stat().st_size for p in directory.rglob('*') if p.is_file())


def reserve(ledger_path, phase, output, protocol_path):
    if phase not in COUNTS:
        raise ValueError('Unknown phase')
    if output.exists():
        raise ValueError('Refusing existing output')
    ledger=load(ledger_path)
    if ledger['protocol_sha256']!=sha(protocol_path) or ledger['hard_limit']!=1000:
        raise ValueError('Ledger identity changed')
    if any(e['output']==str(output.resolve()) for e in ledger['reservations']):
        raise ValueError('Output already reserved')
    cost=COUNTS[phase]
    if any(not isinstance(e['trajectories'],int) or e['trajectories']<=0 for e in ledger['reservations']):
        raise ValueError('Invalid reservation count')
    if sum(e['trajectories'] for e in ledger['reservations'])+cost>1000:
        raise ValueError('Trajectory budget exhausted')
    ticket=f't{len(ledger["reservations"]):03d}'
    ledger['reservations'].append(dict(ticket=ticket,phase=phase,output=str(output.resolve()),trajectories=cost))
    temporary=ledger_path.with_suffix('.tmp'); write(temporary,ledger); temporary.replace(ledger_path)
    return ticket


def _expected_runs(phase):
    if phase=='compat':
        return [(0,4,'left'),(0,4,'right')]
    return [(replica,gain,'left') for replica in ([1,2] if phase=='ou' else [0]) for gain in range(9)]


def analyze_phase(model, replay, audio, protocol_path, phase):
    validate_protocol(load(protocol_path)); identity=sha(protocol_path)
    m=load(model/'manifest.json'); a=load(audio/'manifest.json')
    if m['protocol_sha256']!=identity or a['protocol_sha256']!=identity:
        raise ValueError('Protocol identity changed')
    if m['phase']!=phase or m['ear_simulations']!=COUNTS[phase] or not m['offline_parameters_only']:
        raise ValueError('Wrong phase/cost')
    if replay is not None:
        r=load(replay/'manifest.json')
        if {k:v for k,v in m.items() if k!='execution_seconds'}!={k:v for k,v in r.items() if k!='execution_seconds'}:
            raise ValueError('Replay manifest mismatch')
    sources={'bridge':sha(ROOT/'src/bin/p12_level_growth_bridge.rs'),
             'kernel':sha(ROOT/'src/neural/candidate_dynamics.rs'),'contract':sha(ROOT/'src/input_drive.rs')}
    if m['source_sha256']!=sources:
        raise ValueError('Bridge source mismatch')
    expected_conditions=conditions(phase)
    if [v['condition'] for v in a['audio']]!=expected_conditions:
        raise ValueError('Audio condition set/order changed')
    expected_records=[v for v in expected_conditions if phase!='compat' or v['level_db']==60]
    if [v['condition'] for v in m['conditions']]!=expected_records:
        raise ValueError('Model condition set/order changed')
    audio_by_id={v['condition']['id']:v for v in a['audio']}
    features=[]; trace_count=0; seeds={}; max_level_error=0.
    for row in m['conditions']:
        cond=row['condition']; name=cond['id']; ar=audio_by_id[name]; n=round(cond['seconds']*1000)
        if ar['file']!=name+'.f32' or sha(audio/ar['file'])!=ar['sha256']:
            raise ValueError('Audio hash/path mismatch')
        x_audio=np.fromfile(audio/ar['file'],dtype='<f4')
        stats=audio_stats(x_audio,n*48); old.compare_numeric(stats,ar)
        error=abs(stats['virtual_level_db']-cond['level_db']-cond['offset_db'])
        max_level_error=max(max_level_error,error)
        if error>.1: raise ValueError('Virtual level out of range')
        old.compare_numeric(stats['virtual_level_db'],row['virtual_level_db'])
        def read(spec):
            nonlocal trace_count
            x=trace(model,spec)
            if replay is not None and not np.array_equal(x,trace(replay,spec)):
                raise ValueError('Replay differs sample by sample')
            trace_count+=1
            return x
        ch=read(row['channels']).reshape(32,n); x=read(row['input'])
        if len(x)!=n or np.max(abs(ch))>4 or not np.array_equal(x,np.maximum(ch,0).sum(axis=0)/32):
            raise ValueError('Input differs from production pooling')
        identities=[(v['replica'],v['gain_index'],v['ear']) for v in row['runs']]
        if identities!=_expected_runs(phase):
            raise ValueError('Missing/duplicated/reordered runs')
        for run in row['runs']:
            gi=run['gain_index']; gain=GAINS[gi]; replica=run['replica']; snap=run['production_snapshot']
            old.compare_numeric(dict(tau_e_secs=.008,tau_i_secs=.012,input_gain=4.,baseline_excitation=.8,arousal_gain=.8),snap['parameters'])
            expected_parameters=dict(snap['parameters'],input_gain=gain)
            if run['effective_parameters']!=expected_parameters or run['gain']!=gain:
                raise ValueError('Unexpected effective parameters')
            if snap['config']!=dict(parameter_seed=None,integration_substeps=4,noise_std=0. if replica==0 else .015):
                raise ValueError('Unexpected dynamics configuration')
            seed=run['seed_hex']; seed_key=(replica,run['ear'])
            if len(seed)!=64 or seed_key in seeds and seeds[seed_key]!=seed:
                raise ValueError('Unpaired or invalid neural seed')
            bytes.fromhex(seed); seeds[seed_key]=seed
            tr=run['traces']
            if tr['solver_input_blake3']!=row['input']['blake3']:
                raise ValueError('Actual solver input mismatch')
            y=read(tr['response']); e=read(tr['excitation']); inh=read(tr['inhibition'])
            if len(y)!=n or len(e)!=n or len(inh)!=n or not np.array_equal(y,e-inh) or np.min(e)<0 or np.max(e)>1 or np.min(inh)<0 or np.max(inh)>1:
                raise ValueError('Invalid neural response/state')
            amp=amplitude(y); peak=float(np.max(x[1024:9216]))
            feat=dict(phase=phase,condition=cond,gain_index=gi,gain=gain,replica=replica,ear=run['ear'],
                      amplitude=amp,power=amp*amp,input_peak=peak,drive_peak=gain*peak/(1+peak),seed_hex=seed,
                      linear_power=amplitude(x)**2)
            if phase=='long': feat['late_amplitude']=amplitude(y,late=True)
            features.append(feat)
    if len(set(seeds.values()))!=len(seeds):
        raise ValueError('Replicas/ears share seeds')
    return features,dict(phase=phase,trace_pairs=trace_count if replay else 0,
        max_level_error_db=max_level_error,trajectories=COUNTS[phase]*(2 if replay else 1),
        model_seconds=m['execution_seconds'],replay_seconds=0 if replay is None else r['execution_seconds'])


def clean_matrix(features):
    return np.array([[next(f['power'] for f in features if f['phase']=='clean' and f['gain_index']==i
                         and f['condition']['level_db']==level) for level in LEVELS] for i in range(9)])


def steady_state(clean, long):
    rows=[]
    for row in long:
        original=next(f for f in clean if f['gain_index']==row['gain_index'] and f['condition']['level_db']==row['condition']['level_db'])
        # Include the early long window as a check on identical stimulus construction.
        early_error=abs(original['amplitude']-row['amplitude'])
        a,b=original['amplitude'],row['late_amplitude']
        error=0. if max(a,b)<1e-12 else abs(a-b)/max(a,b)
        rows.append(dict(gain=row['gain'],level_db=row['condition']['level_db'],relative_amplitude_change=error,early_absolute_error=early_error))
    maximum=max(r['relative_amplitude_change'] for r in rows)
    return dict(status='steady_state_passed' if maximum<=.01 else 'steady_state_not_established',
                max_relative_amplitude_change=maximum,rows=rows)
