"""Bounded synthetic gain sensitivity and simple-model imitation for KV2TM."""
from __future__ import annotations
import shutil
from pathlib import Path
import numpy as np
from tools.public_eeg_benchmarks import level_growth as growth
from tools.public_eeg_benchmarks.exploratory_screen import linear_response

ROOT,sha,load,write,trace=growth.ROOT,growth.sha,growth.load,growth.write,growth.trace
OLD=ROOT/'benchmarks/p12/kv2tm_pilot_v1'
SOURCE_CACHE=Path.home()/'Library/Caches/nmm/p12_kv2tm_v1'
GAINS=list(growth.GAINS)
LEVELS=[77.,80.,83.]
DEPTHS=[.0625,.125,.25,.5,1.]
RATES=[35.,40.]
CS=[.001,.003,.01,.03,.1,.3,1.,3.,10.]
TAUS=[.0025,.005,.01,.02,.04]


def conditions():
    return [dict(id=f'l{level:.0f}_c{i:02}',condition_id=f'c{i:02}',level_db=level,
                 rate_hz=rate,depth=depth,control=depth==0.)
            for level in LEVELS for i,(rate,depth) in enumerate([(r,d) for r in RATES for d in DEPTHS]+[(0.,0.)])]


def protocol():
    return dict(revision='p12_kv2tm_gain_screen_v1',conditions=conditions(),gains=GAINS,
        sample_rate_hz=1000,samples=14000,window_samples=[1000,11000],
        measurement='squared_magnitude_FFT_over_N_of_mean_independent_ears; no_detrend_no_taper',
        noise_std=0.,arousal=.5,run_seed=2026092304,fit_to_humans=False,new_eeg=False,
        physical_calibration=False,promotion_allowed=False,
        trajectories_per_execution=297,planned_trajectories=594,hard_limit=1000,
        max_simulation_seconds=900,max_cache_bytes=512*2**20,
        compressor_c=CS,linear_tau_seconds=TAUS,linear_orders=[1,2],
        folds='leave_one_depth_out_both_rates_together',readout='one_nonnegative_power_scale_no_offset',
        shape_threshold=.01,simple_imitation_threshold=.01,tie_rule='first_minimum_training_SSE',
        upstream_model_sha256=sha(OLD/'model_manifest.json'))


def validate_protocol(p):
    if p!=protocol():raise ValueError('Protocol changed; new revision required')


def prepare_source(directory,source_cache,protocol_path):
    validate_protocol(load(protocol_path));directory.mkdir()
    m=load(OLD/'model_manifest.json');a=load(OLD/'audio_manifest.json')
    if load(source_cache/'model/manifest.json')!=m or load(source_cache/'audio/manifest.json')!=a:
        raise ValueError('Upstream cache manifest differs from frozen source')
    if m['protocol_sha256']!=sha(OLD/'protocol.json') or a['protocol_sha256']!=m['protocol_sha256']:
        raise ValueError('Upstream protocol identity mismatch')
    if m['audio_manifest_sha256']!=sha(source_cache/'audio/manifest.json'):
        raise ValueError('Upstream audio manifest hash mismatch')
    paths=dict(bridge='src/bin/p12_kv2tm_bridge.rs',candidate='src/neural/candidate_dynamics.rs',
        gammatone='src/auditory/gammatone.rs',decimation='src/auditory/decimation.rs',
        calibration='src/level_calibration.rs',cargo_lock='Cargo.lock')
    if m['source_sha256']!={k:sha(ROOT/v) for k,v in paths.items()}:
        raise ValueError('Upstream implementation changed')
    if len(m['conditions'])!=33 or len(a['conditions'])!=11:
        raise ValueError('Incomplete upstream grid')
    audio_hashes={}
    for row in a['conditions']:
        filename=row['file']
        if Path(filename).name!=filename or sha(source_cache/'audio'/filename)!=row['sha256']:
            raise ValueError('Frozen source audio changed')
        audio_hashes[filename]=row['sha256']
    rows=[]
    for condition,old in zip(conditions(),m['conditions']):
        for key in ['condition_id','level_db','rate_hz','depth','control']:
            if old[key]!=condition[key]:raise ValueError('Upstream condition order/identity')
        control=next(v for v in m['conditions'] if v['level_db']==condition['level_db'] and v['control'])
        left=trace(source_cache/'model',old['input_left']);right=trace(source_cache/'model',old['input_right'])
        neutral=trace(source_cache/'model',control['input_left'])
        reference=trace(source_cache/'model',old['candidate_zero_noise'])
        if left.shape!=(14000,) or right.shape!=(14000,) or reference.shape!=(14000,) or np.min(left)<0 or np.max(left)>4:
            raise ValueError('Invalid upstream trace')
        if not np.array_equal(right,neutral):raise ValueError('Right input is not shared unmodulated control')
        descriptors={}
        for key,original in [('input',old['input_left']),('reference',old['candidate_zero_noise'])]:
            name=condition['id']+('' if key=='input' else '_reference')+'.f64'
            shutil.copyfile(source_cache/'model'/original['file'],directory/name)
            descriptors[key]=dict(file=name,samples=14000,sha256=sha(directory/name))
            if descriptors[key]['sha256']!=original['sha256']:raise ValueError('Source copy changed')
        rows.append(dict(condition=condition,**descriptors))
    for name,file in [('upstream_model.json','model_manifest.json'),('upstream_audio.json','audio_manifest.json'),('upstream_protocol.json','protocol.json')]:
        shutil.copyfile(OLD/file,directory/name)
    manifest=dict(protocol_sha256=sha(protocol_path),upstream_model_sha256=sha(OLD/'model_manifest.json'),
        upstream_protocol_sha256=sha(OLD/'protocol.json'),upstream_audio_manifest_sha256=sha(OLD/'audio_manifest.json'),
        upstream_cache_model_sha256=sha(source_cache/'model/manifest.json'),verified_audio_sha256=audio_hashes,
        conditions=rows,source_scope='frozen_model_inputs_and_clean_model_outputs_only_no_EEG',
        identical_right_input_checks=33)
    write(directory/'manifest.json',manifest)
    return manifest


def coefficient(x,rate):
    x=np.asarray(x,dtype=float)
    if x.shape!=(14000,) or not np.isfinite(x).all() or rate not in RATES:
        raise ValueError('Expected complete 14s trace and 35/40 Hz')
    return np.fft.rfft(x[1000:11000])[int(rate*10)]/10000


def power(x,rate):return float(abs(coefficient(x,rate))**2)


def compress(x,c):
    x=np.asarray(x,dtype=float)
    if not np.isfinite(c) or c<=0 or not np.isfinite(x).all() or np.any(x<0):
        raise ValueError('Invalid compressor input/constant')
    return c*x/(c+x)


def baseline_labels():
    linear=[dict(order=order,tau_seconds=tau) for order in [1,2] for tau in TAUS]
    return dict(constant=[{}],envelope=[{}],linear=linear,
        compressor=[dict(c=c) for c in CS],
        compressor_linear=[dict(c=c,**l) for c in CS for l in linear])


def baselines(left,right,rate):
    mean=(left+right)*.5
    result=dict(constant=[1.],envelope=[power(mean,rate)],linear=[],compressor=[],compressor_linear=[])
    for item in baseline_labels()['linear']:
        result['linear'].append(power(linear_response(mean,1000,item['tau_seconds'],item['order']),rate))
    for c in CS:
        # Nonlinearity is before ear combination, like the neural input paths.
        y=(compress(left,c)+compress(right,c))*.5
        result['compressor'].append(power(y,rate))
        for item in baseline_labels()['linear']:
            result['compressor_linear'].append(power(linear_response(y,1000,item['tau_seconds'],item['order']),rate))
    return result


def fit_variant_predict(variants,training_y,train,test):
    x=np.asarray(variants,float);y=np.asarray(training_y,float)
    train=np.asarray(train);test=np.asarray(test)
    if x.ndim!=2 or not len(x) or y.ndim!=1 or len(train)!=len(y) or not len(train) or not len(test):
        raise ValueError('Invalid fitting dimensions')
    if train.dtype.kind not in 'iu' or test.dtype.kind not in 'iu' or len(set(train))!=len(train) or len(set(test))!=len(test) or set(train)&set(test):
        raise ValueError('Overlapping/invalid split')
    if min(train.min(),test.min())<0 or max(train.max(),test.max())>=x.shape[1]:raise ValueError('Split outside matrix')
    if not np.isfinite(x).all() or not np.isfinite(y).all() or np.any(x<0) or np.any(y<0):raise ValueError('Invalid power')
    xt=x[:,train];den=np.sum(xt*xt,axis=1)
    scales=np.divide(xt@y,den,out=np.zeros(len(x)),where=den>0)
    scales=np.maximum(scales,0.)
    errors=np.sum((scales[:,None]*xt-y)**2,axis=1)
    winner=int(np.argmin(errors))
    return scales[winner]*x[winner,test],dict(variant_index=winner,scale=float(scales[winner]),training_sse=float(errors[winner]))


def cross_validate(variants,target,depths):
    y=np.asarray(target,float);depths=np.asarray(depths,float)
    if y.shape!=(10,) or depths.shape!=(10,) or sorted(set(depths))!=DEPTHS or any(np.sum(depths==d)!=2 for d in DEPTHS):
        raise ValueError('Expected paired 35/40 conditions at each of five depths')
    predictions=np.zeros_like(y);folds=[]
    for depth in DEPTHS:
        train=np.flatnonzero(depths!=depth);test=np.flatnonzero(depths==depth)
        pred,fit=fit_variant_predict(variants,y[train],train,test);predictions[test]=pred
        folds.append(dict(depth=depth,train_indices=train.tolist(),test_indices=test.tolist(),**fit))
    den=np.linalg.norm(y)
    relative=float(np.linalg.norm(predictions-y)/den) if den>0 else float(np.any(predictions))
    db=[float(10*np.log10(p/t)) if p>0 and t>0 else None for p,t in zip(predictions,y)]
    return dict(relative_rms=relative,predictions=predictions.tolist(),folds=folds,
        errors_db=db,max_abs_error_db=max(abs(v) for v in db) if all(v is not None for v in db) else None)


def decision(levels):
    reasons=[]
    for row in levels:
        if row['gain_shape']['max_relative_rms']<.01:
            reasons.append(dict(level_db=row['level_db'],reason='gain_shape_below_one_percent'))
        best=row['best_simple_gain4']
        if best['relative_rms']<=.01:
            reasons.append(dict(level_db=row['level_db'],reason='simple_model_matches_frozen_nmm',family=best['family']))
    return dict(status='do_not_fit_gain_on_kv2tm' if reasons else 'needs_noise_recovery_before_eeg',
                reasons=reasons,fit_to_humans=False,promotion_allowed=False,default_gain=4.)


def compare(features,baseline_rows):
    levels=[]
    for level in LEVELS:
        rows=[f for f in features if f['condition']['level_db']==level and not f['condition']['control']]
        ordered=[v for v in conditions() if v['level_db']==level and not v['control']]
        q=np.array([[next(f['power'] for f in rows if f['condition']==condition and f['gain_index']==i) for condition in ordered] for i in range(9)])
        b=[v for v in baseline_rows if v['condition']['level_db']==level]
        if [v['condition'] for v in b]!=ordered:raise ValueError('Baseline order differs')
        matrices={name:np.asarray([v['powers'][name] for v in b]).T for name in baseline_labels()}
        approximation=[]
        for i,gain in enumerate(GAINS):
            results={name:cross_validate(x,q[i],[v['depth'] for v in ordered]) for name,x in matrices.items()}
            approximation.append(dict(gain=gain,gain_index=i,families=results))
        at4=approximation[4]['families'];best=min(at4,key=lambda name:at4[name]['relative_rms'])
        levels.append(dict(level_db=level,gain_shape=growth.shape_comparison(q),
            per_rate_gain_shape={str(int(rate)):growth.shape_comparison(q[:,[j for j,v in enumerate(ordered) if v['rate_hz']==rate]]) for rate in RATES},
            gain4_neighbor_errors=[growth.shape_comparison(q)['relative_rms'][4][i] for i in [3,5]],
            power_matrix=q.tolist(),approximations=approximation,
            best_simple_gain4=dict(family=best,relative_rms=at4[best]['relative_rms'],max_abs_error_db=at4[best]['max_abs_error_db']),
            gains_matched_by_simple_model=sum(min(v['relative_rms'] for v in row['families'].values())<=.01 for row in approximation)))
    return dict(levels=levels,decision=decision(levels),baseline_labels=baseline_labels(),
        comparison_scope='simple_models_fitted_to_synthetic_NMM_not_EEG',threshold=.01)


def analyze(cache,protocol_path):
    validate_protocol(load(protocol_path));phash=sha(protocol_path)
    source=load(cache/'source/manifest.json');m=load(cache/'model/manifest.json');r=load(cache/'replay/manifest.json')
    if source['protocol_sha256']!=phash or m['protocol_sha256']!=phash or m['source_manifest_sha256']!=sha(cache/'source/manifest.json'):
        raise ValueError('Manifest/protocol identity')
    if {k:v for k,v in m.items() if k!='execution_seconds'}!={k:v for k,v in r.items() if k!='execution_seconds'}:
        raise ValueError('Replay manifests differ')
    if m['ear_simulations']!=297 or not m['offline_parameters_only']:
        raise ValueError('Unexpected simulation count/scope')
    if m['source_sha256']!={'bridge':sha(ROOT/'src/bin/p12_kv2tm_gain_bridge.rs'),'kernel':sha(ROOT/'src/neural/candidate_dynamics.rs')}:
        raise ValueError('Different bridge/kernel source')
    snapshot=m['production_snapshot']
    if snapshot['config']!=dict(noise_std=0.,integration_substeps=4,parameter_seed=None) or snapshot['parameters']!=dict(tau_e_secs=.008,tau_i_secs=.012,input_gain=4.,baseline_excitation=.8,arousal_gain=.8):
        raise ValueError('Unexpected base parameters')
    if [v['condition'] for v in m['conditions']]!=conditions() or [v['condition'] for v in source['conditions']]!=conditions():
        raise ValueError('Incomplete/duplicated/reordered conditions')
    inputs={};references={};ys={};trace_pairs=0
    for row,sr in zip(m['conditions'],source['conditions']):
        cond=row['condition'];id=cond['id'];x=trace(cache/'source',sr['input'])
        if x.shape!=(14000,) or np.min(x)<0 or np.max(x)>4 or row['input_sha256']!=sr['input']['sha256']:
            raise ValueError('Invalid solver input identity/range')
        inputs[id]=x;references[id]=trace(cache/'source',sr['reference'])
        if references[id].shape!=(14000,):raise ValueError('Incomplete old reference')
        if [v['gain_index'] for v in row['runs']]!=list(range(9)):
            raise ValueError('Incomplete gain grid')
        if len({v['solver_input_blake3'] for v in row['runs']})!=1:raise ValueError('Gain changed actual input')
        for run in row['runs']:
            gi=run['gain_index'];gain=GAINS[gi]
            if run['gain']!=gain or run['effective_parameters']!=dict(snapshot['parameters'],input_gain=gain):
                raise ValueError('Unexpected effective parameters')
            values={}
            for key in ['response','excitation','inhibition']:
                x=trace(cache/'model',run[key]);other=trace(cache/'replay',run[key]);trace_pairs+=1
                if x.shape!=(14000,) or not np.array_equal(x,other):raise ValueError('Replay trace differs')
                values[key]=x
            e=values['excitation'];i=values['inhibition'];y=values['response']
            if not np.array_equal(y,e-i) or min(e.min(),i.min())<0 or max(e.max(),i.max())>1:raise ValueError('Invalid neural state')
            ys[id,gi]=y
    features=[];baseline_rows=[];compatibility_checks=0
    for cond in conditions():
        id=cond['id'];neutral=f'l{cond["level_db"]:.0f}_c10'
        for gi,gain in enumerate(GAINS):
            combined=(ys[id,gi]+ys[neutral,gi])*.5
            if gi==4:
                if not np.array_equal(combined,references[id]):raise ValueError('Gain=4 does not reproduce old clean model')
                compatibility_checks+=1
            for rate in RATES if cond['control'] else [cond['rate_hz']]:
                features.append(dict(condition=cond,gain_index=gi,gain=gain,measured_rate_hz=rate,power=power(combined,rate)))
        if not cond['control']:
            baseline_rows.append(dict(condition=cond,powers=baselines(inputs[id],inputs[neutral],cond['rate_hz'])))
    comparison=compare(features,baseline_rows)
    return dict(features=features,baseline_features=baseline_rows,comparison=comparison,
        verification=dict(replay_trace_pairs=trace_pairs,historical_gain4_trace_matches=compatibility_checks,
            completed_ear_trajectories=m['ear_simulations']+r['ear_simulations'],
            simulation_seconds=m['execution_seconds']+r['execution_seconds']))
