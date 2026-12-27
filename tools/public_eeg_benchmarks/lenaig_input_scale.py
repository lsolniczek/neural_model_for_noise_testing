"""Independent reconstruction of the frozen audio-to-WC input path, without neural runs."""
from __future__ import annotations

from pathlib import Path
import re

import numpy as np
from scipy import signal

from tools.public_eeg_benchmarks import lenaig_readout_audit as readout
from tools.public_eeg_benchmarks import lenaig_sensitivity as old
from tools.public_eeg_benchmarks.kv2tm_source import ROOT, sha256

REVISION = 'p12_lenaig_input_scale_audit_v1'
FS = 48000
MODEL_FS = 1000
REFERENCE_PA = 20e-6
NEURAL_REFERENCE_DB = 85.
CHANNELS = 32
SMOOTHING_HZ = 80.
SOURCE_CODE = ['src/level_calibration.rs', 'src/auditory/gammatone.rs',
               'src/auditory/decimation.rs', 'src/neural/candidate_dynamics.rs',
               'src/bin/p12_lenaig_sensitivity_bridge.rs']


def protocol():
    return {'revision':REVISION,'scope':'input_scale_diagnostic_not_neural_calibration',
        'profiles':old.profiles(),'original_audio_ears':8,'archived_inputs':72,
        'new_neural_simulations':0,'new_human_EEG_samples':0,
        'frontend_implementation':'scipy_four_complex_lfilter_stages_magnitude_one_pole_upfirdn',
        'frontend_equations_frozen':True,'filter_coefficients_reused_from_frozen_Rust':True,
        'source_code_sha256':{p:sha256(ROOT/p) for p in SOURCE_CODE},
        'input_sample_rate_hz':FS,'model_sample_rate_hz':MODEL_FS,'channels':CHANNELS,
        'reference_pressure_rms_pa':REFERENCE_PA,'neural_reference_tone_db':NEURAL_REFERENCE_DB,
        'statistics_window_seconds':[1.,9.],'smoothing_cutoff_hz':SMOOTHING_HZ,
        'input_comparison':{'rtol':1e-9,'atol':1e-12},'level_tolerance_db':1e-8,
        'profile_scale_rtol':1e-10,'neural_parameter_fitting':False,
        'physical_calibration_qualified':False,'promotion_allowed':False,
        'holdout_release_allowed':False,'per_stimulus_normalization_allowed':False}


def unit_contract():
    return {'digital_sample':'PCM16 / 32768; full-scale magnitude 1',
        'digital_RMS_dBFS':'20*log10(RMS(sample)); reference RMS -20 dBFS = 0.1',
        'pascals_per_digital_unit':'20e-6 * 10**(reference_level/20) / 0.1; virtual here',
        'channel_filter_gain':'2*(1-decay)**4; approximately peak amplitude at channel centre',
        'channel_profile_gain':'Pa_per_digital_unit * 10**(offset_at_CF/20) / peak_Pa_of_85dB_tone',
        'channel_envelope_unit':'dimensionless pressure-amplitude ratio, not spikes/s',
        'channel_frequency_response':'profile evaluated at centre; no measured outer/middle-ear reconstruction',
        'pooling':'mean of positive FIR-decimated envelopes; one division by 32',
        'compression':'x/(1+x); half saturation x=1 in pooled dimensionless units',
        'neural_stimulus_increment':'input_gain*x/(1+x); frozen input_gain=4',
        'neural_noise':'additive OU drive; SD=0.015, tau=0.02s; not EEG sensor noise',
        'neural_drive_unit':'dimensionless sigmoid argument increment',
        'reference_85dB_pool_gain_and_OU_evidence':'engineering assumptions; not a physiological calibration',
        'measured_SPL_or_firing_rate_claim':False}


def centre_frequencies():
    low, high = 21.4*np.log10(1+.00437*np.array([50.,8000.]))
    return (10**(np.linspace(low,high,CHANNELS)/21.4)-1)/.00437


def frozen_taps():
    text=(ROOT/'src/auditory/decimation.rs').read_text()
    match=re.search(r'pub const LINEAR_PHASE_FIR_V1_TAPS: \[f64; FIR_TAP_COUNT\] = \[(.*?)\];',text,re.S)
    if not match:
        raise ValueError('Frozen FIR table missing')
    taps=np.array([float(v.strip()) for v in match.group(1).split(',') if v.strip()])
    if taps.shape!=(577,) or not np.array_equal(taps,taps[::-1]) or abs(taps.sum()-1)>1e-12:
        raise ValueError('Unexpected FIR geometry, symmetry or DC gain')
    return taps


def channel_envelope(audio, cf):
    """Peak-normalized complex gammatone, independently expressed as IIR filters."""
    x=np.asarray(audio,float)
    if x.ndim!=1 or not len(x) or not np.isfinite(x).all() or not 0<cf<FS/2:
        raise ValueError('Need finite mono audio and a valid channel frequency')
    erb=24.7*(1+.00437*cf)
    decay=np.exp(-1.019*2*np.pi*erb/FS)
    pole=decay*np.exp(2j*np.pi*cf/FS)
    y=x.astype(complex)
    for _ in range(4):
        y=signal.lfilter([1.],[1.,-pole],y)
    alpha=(1/FS)/(1/(2*np.pi*SMOOTHING_HZ)+1/FS)
    envelope=signal.lfilter([alpha],[1.,-(1-alpha)],abs(y))
    return envelope*(2*(1-decay)**4)


def decimate(x,taps):
    x=np.asarray(x,float)
    if x.ndim!=1 or not np.isfinite(x).all() or np.asarray(taps).shape!=(577,):
        raise ValueError('Invalid FIR input or taps')
    if not len(x):
        return np.empty(0)
    # Delay 288 audio samples = six output samples; exact centred zero-extension.
    return signal.upfirdn(taps,x,down=48)[6:6+len(x)//48]


def validate_profile(profile):
    if profile not in old.profiles():
        raise ValueError('Only the nine archived virtual profiles are in scope')


def response_offsets(profile,frequencies):
    validate_profile(profile)
    f=np.asarray(frequencies,float)
    if not np.isfinite(f).all() or np.any(f<50.-1e-9) or np.any(f>8000.+1e-9):
        raise ValueError('Frequency outside the frozen profile range')
    return np.interp(np.log(np.clip(f,50.,8000.)),np.log([50.,1000.,8000.]),profile['offsets_db'])


def pressure_gain(profile):
    validate_profile(profile)
    return REFERENCE_PA*10**(profile['reference_level_db']/20)/.1


def model_gains(profile,frequencies):
    reference_peak=REFERENCE_PA*10**(NEURAL_REFERENCE_DB/20)*np.sqrt(2)
    return pressure_gain(profile)*10**(response_offsets(profile,frequencies)/20)/reference_peak


def audio_spectrum(audio):
    x=np.asarray(audio,float)
    if x.shape!=(480000,) or not np.isfinite(x).all():
        raise ValueError('Need the complete original 10-second ear waveform')
    f,p=signal.welch(x,fs=FS,window=np.hanning(8192),nperseg=8192,noverlap=4096,
                     detrend=False,scaling='density')
    return f,p*(FS/8192)


def acoustic_stats(audio,profile,spectrum):
    x=np.asarray(audio,float)
    f,power=spectrum
    band=(f>=50)&(f<=8000)
    corrected=np.sqrt(np.sum(power[band]*10**(response_offsets(profile,f[band])/10)))
    digital_rms=np.sqrt(np.mean(x*x))
    return {'digital_rms':float(digital_rms),'digital_rms_dbfs':float(20*np.log10(digital_rms)),
        'digital_peak':float(max(abs(x))),
        'unshaped_Welch_energy_fraction_50_8000':float(power[band].sum()/power.sum()),
        'profile_corrected_band_rms_digital':float(corrected),
        'virtual_band_rms_pa':float(corrected*pressure_gain(profile)),
        'virtual_band_level_db':float(profile['reference_level_db']+20*np.log10(corrected)+20),
        'Pa_per_digital_unit':float(pressure_gain(profile)),
        'reference_85dB_peak_pa':float(REFERENCE_PA*10**(85/20)*np.sqrt(2)),
        'physical_SPL':None}


def stats(x):
    x=np.asarray(x,float)
    if x.shape!=(10000,) or not np.isfinite(x).all():
        raise ValueError('Need complete finite 1 kHz input')
    y=x[1000:9000]
    return {'mean':float(y.mean()),'rms':float(np.sqrt(np.mean(y*y))),
        'ac_rms':float(np.std(y)),'peak':float(max(abs(y))),
        'amplitude_40_80':abs(readout.coefficients(x)).tolist()}


def pool(channels):
    channels=np.asarray(channels,float)
    if channels.shape!=(CHANNELS,10000) or not np.isfinite(channels).all():
        raise ValueError('Need 32 complete finite channels')
    return np.maximum(channels,0).sum(axis=0)/CHANNELS


def neural_increment(x,snapshot):
    if (snapshot['revision']!='candidate_wc_ei_v1' or snapshot['parameters']['input_gain']!=4.
            or snapshot['config']['noise_std']!=.015):
        raise ValueError('Unsupported frozen WC drive')
    x=np.asarray(x,float)
    if not np.isfinite(x).all() or np.any(x<0):
        raise ValueError('Nonnegative finite input required')
    return snapshot['parameters']['input_gain']*x/(1+x)


def channel_diagnostics(channels,snapshot):
    pooled=pool(channels)
    positive=np.maximum(channels,0)
    means=positive[:,1000:9000].mean(axis=1)
    coefficients=np.array([readout.coefficients(c) for c in positive])
    amplitudes=abs(coefficients)
    summed_modulus=abs(coefficients.sum(axis=0))
    sum_moduli=amplitudes.sum(axis=0)
    if means.max()<=0:
        raise ValueError('Silent input has undefined relative channel diagnostics')
    increment=stats(neural_increment(pooled,snapshot))
    return {'channels':[{'cf_hz':float(cf),'mean':float(means[i]),
        'peak':float(positive[i,1000:9000].max()),'amplitude_40_80':amplitudes[i].tolist()}
        for i,cf in enumerate(centre_frequencies())],
        'pool':stats(pooled),'stimulus_increment':increment,
        'mean_pool_to_strongest_channel_mean':float(means.mean()/means.max()),
        'equivalent_channels_at_strongest_mean':float(means.sum()/means.max()),
        'phase_cancellation_40_80':{'modulus_of_sum':summed_modulus.tolist(),
            'sum_of_moduli':sum_moduli.tolist(),
            'ratio':[float(summed_modulus[j]/sum_moduli[j]) if sum_moduli[j]>0 else None for j in range(2)]},
        'negative_FIR_samples_total':int(np.sum(channels<0)),
        'negative_FIR_samples_in_window':int(np.sum(channels[:,1000:9000]<0)),
        'mean_pool_increase_from_clipping':float((positive-channels)[:,1000:9000].mean()),
        'maximum_fractional_compression_in_window':float(np.max(pooled[1000:9000]/(1+pooled[1000:9000]))),
        'drive_AC_RMS_over_total_OU_SD_not_band_SNR':increment['ac_rms']/snapshot['config']['noise_std']}


def compare_input(actual,archived):
    actual,archived=np.asarray(actual,float),np.asarray(archived,float)
    if actual.shape!=(10000,) or archived.shape!=actual.shape or not np.isfinite([actual,archived]).all():
        raise ValueError('Invalid input trace geometry or values')
    tolerance=protocol()['input_comparison']
    if not np.allclose(actual,archived,**tolerance):
        raise ValueError('Independent frontend disagrees with archived Rust input')
    rms=np.sqrt(np.mean(archived**2))
    return {'max_abs_error':float(np.max(abs(actual-archived))),
        'relative_RMS_error':float(np.sqrt(np.mean((actual-archived)**2))/rms) if rms else None,
        'all_samples_within_tolerance':True}


def filter_responses(taps):
    rates=np.array([40.,80.]); omega=2*np.pi*rates/FS
    alpha=(1/FS)/(1/(2*np.pi*SMOOTHING_HZ)+1/FS)
    smooth=alpha/(1-(1-alpha)*np.exp(-1j*omega))
    fir=np.exp(-1j*omega[:,None]*(np.arange(len(taps))-288))@taps
    return [{'rate_hz':float(f),'smoother_amplitude':float(abs(smooth[i])),
        'smoother_db':float(20*np.log10(abs(smooth[i]))),'FIR_amplitude':float(abs(fir[i])),
        'FIR_db':float(20*np.log10(abs(fir[i])))} for i,f in enumerate(rates)]


def extract(model_cache,manifest,audio_manifest,progress=None):
    conditions=manifest['conditions']
    if len(conditions)!=72 or any(any(row[k]!=v for k,v in expected.items())
            for row,expected in zip(conditions,old.grid())):
        raise ValueError('Need all 72 ordered archived conditions')
    if len(audio_manifest['audio'])!=8 or any(any(row[k]!=v for k,v in expected.items())
            for row,expected in zip(audio_manifest['audio'],old.audio_grid())):
        raise ValueError('Need eight original ordered ear waveforms')
    taps=frozen_taps(); cf=centre_frequencies(); inputs={}; result=[]
    for audio_row in audio_manifest['audio']:
        filename=audio_row['file']
        if filename!=audio_row['audio_id']+'.f32' or Path(filename).name!=filename:
            raise ValueError('Unexpected audio filename')
        path=model_cache/'audio'/filename
        if sha256(path)!=audio_row['sha256']:
            raise ValueError('Archived audio checksum changed')
        audio=np.fromfile(path,dtype='<f4').astype(float)
        spectrum=audio_spectrum(audio)
        if progress:
            progress('Reconstructing 32 channels for '+audio_row['audio_id']+' '+audio_row['carrier']+' '+audio_row['ear'])
        envelopes=np.array([decimate(channel_envelope(audio,f),taps) for f in cf])
        if envelopes.shape!=(CHANNELS,10000):
            raise ValueError('Independent frontend produced incomplete channels')
        for profile in old.profiles():
            row=next(r for r in conditions if r['profile_id']==profile['id'] and r['audio_id']==audio_row['audio_id'])
            channels=envelopes*model_gains(profile,cf)[:,None]
            pooled=pool(channels)
            archived=old.rich.load_trace(model_cache/'model',row['input'])
            comparison=compare_input(pooled,archived)
            acoustic=acoustic_stats(audio,profile,spectrum)
            level_error=abs(acoustic['virtual_band_level_db']-row['virtual_level_db_50_8000'])
            if level_error>protocol()['level_tolerance_db'] or abs(acoustic['digital_rms_dbfs']-audio_row['rms_dbfs'])>1e-10:
                raise ValueError('Acoustic level or PCM conversion disagrees with archived Rust/Python')
            inputs[(profile['id'],audio_row['audio_id'])]=pooled
            result.append({key:row[key] for key in ('condition_id','profile_id','audio_id','carrier','ear','source_file')} |
                {'acoustic':acoustic,'input_comparison':comparison,'virtual_level_abs_error_db':level_error,
                 'channel_gain_range':[float(model_gains(profile,cf).min()),float(model_gains(profile,cf).max())],
                 **channel_diagnostics(channels,manifest['candidate_snapshot'])})
    scaling=[]
    for shape in old.SHAPES:
        for row in audio_manifest['audio']:
            for low,high in ((50,60),(60,70)):
                left=inputs[(f'g{low}_{shape}',row['audio_id'])]
                right=inputs[(f'g{high}_{shape}',row['audio_id'])]
                expected=left*np.sqrt(10)
                if not np.allclose(right,expected,rtol=protocol()['profile_scale_rtol'],atol=1e-14):
                    raise ValueError('Profile scale was not preserved')
                scaling.append({'shape':shape,'audio_id':row['audio_id'],'levels':[low,high],
                    'expected_amplitude_ratio':float(np.sqrt(10)),
                    'observed_RMS_ratio':float(np.linalg.norm(right)/np.linalg.norm(left)),
                    'max_abs_error':float(max(abs(right-expected)))})
    return {'conditions':sorted(result,key=lambda r:r['condition_id']),
        'scale_checks':scaling,'filter_responses':filter_responses(taps),'unit_contract':unit_contract()}


def summarize(features):
    rows=features['conditions']
    if len(rows)!=72 or len(features['scale_checks'])!=48 or any(any(r[k]!=v for k,v in expected.items())
            for r,expected in zip(rows,old.grid())):
        raise ValueError('Incomplete scale audit')
    reference=[]
    for carrier in old.CARRIERS:
        ears=[r for r in rows if r['carrier']==carrier and r['profile_id']=='g60_flat']
        def bounds(values): return [min(values),max(values)]
        reference.append({'carrier':carrier,
            'digital_RMS_dBFS_range':bounds([r['acoustic']['digital_rms_dbfs'] for r in ears]),
            'virtual_band_level_db_range':bounds([r['acoustic']['virtual_band_level_db'] for r in ears]),
            'mean_pool_to_strongest_channel_range':bounds([r['mean_pool_to_strongest_channel_mean'] for r in ears]),
            'pooled_peak_range':bounds([r['pool']['peak'] for r in ears]),
            'drive_AC_RMS_over_total_OU_SD_range':bounds([r['drive_AC_RMS_over_total_OU_SD_not_band_SNR'] for r in ears])})
    return {'reference_profile':'g60_flat','reference_rows':reference,
        'inputs_reconstructed':72,'max_abs_input_error':max(r['input_comparison']['max_abs_error'] for r in rows),
        'max_relative_RMS_input_error':max(r['input_comparison']['relative_RMS_error'] for r in rows),
        'max_virtual_level_error_db':max(r['virtual_level_abs_error_db'] for r in rows),
        'profile_scale_checks_passed':48,
        'pooled_peak_range':[min(r['pool']['peak'] for r in rows),max(r['pool']['peak'] for r in rows)],
        'compression_fraction_range':[min(r['maximum_fractional_compression_in_window'] for r in rows),max(r['maximum_fractional_compression_in_window'] for r in rows)],
        'negative_FIR_samples_in_window':sum(r['negative_FIR_samples_in_window'] for r in rows),
        'arithmetic_mismatch_found':False,'physiological_input_mapping_validated':False,
        'physical_calibration_qualified':False,'promotion_allowed':False,'holdout_release_allowed':False,
        'new_neural_simulations':0,'new_human_EEG_samples':0,
        'next_step':'versioned_input_contract_and_independent_drive_validation_before_tuning'}
