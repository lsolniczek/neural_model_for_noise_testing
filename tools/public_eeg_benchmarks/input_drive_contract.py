"""Bounded engineering controls; no fitting or human-data qualification."""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
import numpy as np
from scipy import signal

ROOT = Path(__file__).resolve().parents[2]
REVISION = 'p12_input_drive_contract_v1'
SEED = 2026092301
FS = 48000
N = FS * 10


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write(path, value):
    Path(path).write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False)+'\n')


def load(path):
    return json.loads(Path(path).read_text())


def conditions():
    rows = [dict(id='c000', carrier='silence', level_db=None, rate_hz=0, depth=0.)]
    for carrier in ['tone', 'white', 'pink']:
        for level in [40, 60, 80]:
            for rate, depth in [(0,0.), (40,.25), (40,1.), (80,.25), (80,1.)]:
                rows.append(dict(id=f'c{len(rows):03}', carrier=carrier, level_db=level,
                                 rate_hz=rate, depth=depth))
    return rows


def protocol():
    return dict(revision=REVISION, conditions=conditions(), run_seed=SEED,
        seconds=10, sample_rate_hz=FS, model_sample_rate_hz=1000,
        window_seconds=[1,9], reference_level_db=80, reference_rms_dbfs=-20,
        carrier_band_hz=[200,6000], carrier_rng='numpy_PCG64_root_seed_plus_carrier_index',
        ramp_seconds=.01, rms_policy='whole_waveform_after_AM_and_ramp_before_f32',
        replicas=['clean','r0','r1','r2','r3'], noise_std=.015,
        noise_seeds='domain_separated_v1/direct/replicate_0_to_4/ear; paired_across_conditions',
        brain='normal', parameter_seed=None, arousal=.5,
        ear_simulations_with_replay=920, hard_limit=1000, level_tolerance_db=.1,
        input_normalization=False, neural_parameter_fitting=False,
        new_human_EEG=False, promotion_allowed=False,
        evidence='engineering_prior_unvalidated', physical_SPL=None)


def validate_protocol(p):
    if p != protocol():
        raise ValueError('Protocol must match the frozen 46-condition design and 920-run budget')


def carriers():
    t=np.arange(N)/FS
    result={'tone':np.sin(2*np.pi*1000*t)}
    f=np.fft.rfftfreq(N,1/FS)
    band=(f>=200)&(f<=6000)
    for index,name in enumerate(['white','pink'],1):
        rng=np.random.Generator(np.random.PCG64(np.random.SeedSequence([SEED,index])))
        spectrum=np.fft.rfft(rng.standard_normal(N))
        spectrum[~band]=0
        if name=='pink':
            spectrum[band]/=np.sqrt(f[band])
        result[name]=np.fft.irfft(spectrum,n=N)
    return result


def waveform(c, bases):
    if c['carrier']=='silence':
        return np.zeros(N,dtype='<f4')
    t=np.arange(N)/FS
    x=bases[c['carrier']]*(1+c['depth']*np.cos(2*np.pi*c['rate_hz']*t))
    ramp=.5-.5*np.cos(np.linspace(0,np.pi,480))
    x[:480]*=ramp
    x[-480:]*=ramp[::-1]
    # The ONE stimulus construction gain. Never alter cochlear or neural output.
    x*=10**((c['level_db']-100)/20)/np.sqrt(np.mean(x*x))
    return x.astype('<f4')


def audio_stats(x):
    if x.shape!=(N,) or not np.isfinite(x).all() or np.max(np.abs(x))>=1:
        raise ValueError('Audio must be complete, finite and unclipped')
    x=np.asarray(x,dtype=float)
    rms=np.sqrt(np.mean(x*x))
    f,power=signal.welch(x,fs=FS,window=np.hanning(8192),nperseg=8192,
                         noverlap=4096,detrend=False,scaling='density')
    band_rms=np.sqrt(power[(f>=50)&(f<=8000)].sum()*FS/8192)
    return dict(rms=float(rms),peak=float(np.max(abs(x))),
                virtual_level_db=None if band_rms==0 else float(100+20*np.log10(band_rms)))


def prepare_audio(directory, protocol_path):
    p=load(protocol_path); validate_protocol(p)
    directory.mkdir()  # Refuse accidental overwrite.
    bases=carriers(); rows=[]
    for c in conditions():
        x=waveform(c,bases); stats=audio_stats(x)
        if c['level_db'] is not None and abs(stats['virtual_level_db']-c['level_db'])>.1:
            raise ValueError('Level preflight failed; no automatic attenuation')
        file=directory/(c['id']+'.f32'); x.tofile(file)
        rows.append(dict(condition=c,file=file.name,sha256=sha(file),**stats))
    write(directory/'manifest.json',dict(protocol_sha256=sha(protocol_path),audio=rows))


def trace(directory, spec):
    name=spec['file']
    if Path(name).name!=name:
        raise ValueError('Trace path must be a local filename')
    path=directory/name
    if sha(path)!=spec['sha256']:
        raise ValueError('Trace SHA256 mismatch: '+name)
    x=np.fromfile(path,dtype='<f8')
    if x.shape!=(spec['samples'],) or not np.isfinite(x).all():
        raise ValueError('Nonfinite/truncated trace')
    return x


def stats(x):
    return dict(mean=float(x.mean()),peak=float(x.max()),
                ac_rms=float(np.sqrt(np.mean((x-x.mean())**2))))


def amplitude(x,rate):
    y=x[1000:9000]
    return float(2*abs(np.mean((y-y.mean())*np.exp(-2j*np.pi*rate*np.arange(len(y))/1000))))


def diagnostic_values(channels,x,gain,start=1000,end=9994):
    y=x[start:end]
    return dict(input=stats(y),stimulus_increment=stats(gain*y/(1+y)),
        max_compression_fraction=float(np.max(y/(1+y))),
        mean_compression_loss=float(np.mean(y-y/(1+y))),
        negative_channel_samples_full=int((channels<0).sum()),
        negative_channel_samples_window=int((channels[:,start:end]<0).sum()))


def compare_numeric(expected,actual,path='diagnostics'):
    if isinstance(expected,dict):
        for k,v in expected.items():
            compare_numeric(v,actual[k],path+'.'+k)
    elif isinstance(expected,(int,float)):
        if not np.isfinite(actual) or not np.isclose(expected,actual,rtol=1e-10,atol=1e-12):
            raise ValueError(f'{path}: independent diagnostic mismatch {expected} != {actual}')
    elif expected!=actual:
        raise ValueError(path+': diagnostic mismatch')


def analyze(model,replay,audio,protocol_path):
    validate_protocol(load(protocol_path))
    m=load(model/'manifest.json'); r=load(replay/'manifest.json'); a=load(audio/'manifest.json')
    for v in [m,r,a]:
        if v['protocol_sha256']!=sha(protocol_path):
            raise ValueError('Protocol identity changed')
    compare_m={k:v for k,v in m.items() if k!='execution_seconds'}
    compare_r={k:v for k,v in r.items() if k!='execution_seconds'}
    if compare_m!=compare_r or m['ear_simulations']+r['ear_simulations']!=920:
        raise ValueError('Replay manifest mismatch or simulation budget violation')
    expected_sources={'bridge':sha(ROOT/'src/bin/p12_input_drive_bridge.rs'),
                      'contract':sha(ROOT/'src/input_drive.rs')}
    if m['source_sha256']!=expected_sources:
        raise ValueError('Bridge was built from different code')
    if [v['condition'] for v in m['conditions']]!=conditions() or [v['condition'] for v in a['audio']]!=conditions():
        raise ValueError('Missing, reordered or duplicated conditions')
    features=[]; max_pool_error=0.; max_level_error=0.; seeds={}; trace_count=0
    for record,ar in zip(m['conditions'],a['audio']):
        c=record['condition']; path=audio/ar['file']
        if ar['file']!=c['id']+'.f32' or sha(path)!=ar['sha256']:
            raise ValueError('Audio identity mismatch')
        ast=audio_stats(np.fromfile(path,dtype='<f4'))
        compare_numeric(ast,{k:ar[k] for k in ast})
        level=ast['virtual_level_db']
        if level is not None:
            max_level_error=max(max_level_error,abs(level-c['level_db']))
            if abs(level-c['level_db'])>.1:
                raise ValueError('Virtual level preflight was violated')
            compare_numeric(level,record['virtual_level_db'])
        elif record['virtual_level_db'] is not None:
            raise ValueError('Silence level changed')
        def read(spec):
            nonlocal trace_count
            x=trace(model,spec); other=trace(replay,spec)
            if not np.array_equal(x,other):
                raise ValueError('Full replay is not sample-exact')
            trace_count+=1
            return x
        ch=read(record['channels']).reshape(32,10000)
        if np.max(np.abs(ch))>4:
            raise ValueError('Channel drive limit exceeded')
        x=read(record['input'])
        expected=np.maximum(ch,0).sum(axis=0)/32
        max_pool_error=max(max_pool_error,float(np.max(abs(x-expected))))
        if not np.array_equal(expected,x):
            raise ValueError('Saved input is not the exact channel mean')
        if len(record['runs'])!=5:
            raise ValueError('Incomplete replica panel')
        for ri,run in enumerate(record['runs']):
            if run['replica']!=ri or [e['ear'] for e in run['ears']]!=['left','right']:
                raise ValueError('Replica or ear identity changed')
            snap=run['candidate_snapshot']; d=run['diagnostics']
            if snap['config']['noise_std']!=(0 if ri==0 else .015) or snap['config']['parameter_seed'] is not None or snap['parameters']['input_gain']!=4:
                raise ValueError('Unexpected noise or neural gain')
            compare_numeric(dict(revision='fixed_pressure_mean_v1', sample_rate_hz=1000,
                time_origin_secs=0,sample_count=10000,valid_start_sample=1000,valid_end_sample=9994),d)
            for ear in run['ears']:
                key=(ri,ear['ear']); seed=ear['seed_hex']
                if key in seeds and seeds[key]!=seed:
                    raise ValueError('Seeds must be paired across conditions')
                seeds[key]=seed
                ed=d[ear['ear']]
                if ed['input_blake3']!=record['input']['blake3'] or ear['solver_input_blake3']!=ed['input_blake3']:
                    raise ValueError('Solver input hash mismatch')
                compare_numeric(diagnostic_values(ch,x,snap['parameters']['input_gain']),ed)
                response=read(ear['response']); excitation=read(ear['excitation']); inhibition=read(ear['inhibition'])
                if not np.array_equal(response,excitation-inhibition) or np.min(excitation)<0 or np.max(excitation)>1 or np.min(inhibition)<0 or np.max(inhibition)>1:
                    raise ValueError('Invalid solver response/state')
                drive=4*x/(1+x)
                features.append(dict(condition=c,replica=ri,ear=ear['ear'],
                    input=stats(x[1000:9000]),stimulus_increment=stats(drive[1000:9000]),
                    max_compression_fraction=float(np.max(x[1000:9000]/(1+x[1000:9000]))),
                    input_amplitude_40=amplitude(x,40), input_amplitude_80=amplitude(x,80),
                    response_amplitude_40=amplitude(response,40),response_amplitude_80=amplitude(response,80)))
    if len(set(seeds.values()))!=10:
        raise ValueError('Ears and replicas must have independent streams')
    summary=dict(revision=REVISION,status='engineering_controls_passed',conditions=46,
        ear_simulations=920,hard_limit=1000,full_replay_trace_pairs=trace_count,
        diagnostic_ear_checks=len(features),max_pooling_abs_error=max_pool_error,
        max_virtual_level_error_db=max_level_error,
        input_peak_range=[min(f['input']['peak'] for f in features),max(f['input']['peak'] for f in features)],
        max_compression_fraction=max(f['max_compression_fraction'] for f in features),
        model_seconds=m['execution_seconds'],replay_seconds=r['execution_seconds'],
        biological_validation=False,physical_calibration=False,promotion_allowed=False)
    return features,summary
