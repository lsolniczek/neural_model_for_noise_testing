import copy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from tools.public_eeg_benchmarks import lenaig_input_scale as a
from tools.public_eeg_benchmarks import run_lenaig_input_scale as runner


def profile(level=60,shape='flat'):
    return next(p for p in a.old.profiles() if p['id']==f'g{level}_{shape}')


def snapshot():
    return {'revision':'candidate_wc_ei_v1','parameters':{'input_gain':4.},'config':{'noise_std':.015}}


class CalibrationTests(unittest.TestCase):
    def test_reference_pressure_rms_peak_and_no_missing_sqrt_two(self):
        p=profile(); gain=a.pressure_gain(p)
        self.assertAlmostEqual(gain,.2)
        self.assertAlmostEqual(.1*gain,.02)  # 60 dB re 20 microPa RMS
        expected=10**((60-85)/20)
        self.assertAlmostEqual(np.sqrt(2)*.1*a.model_gains(p,np.array([1000.]))[0],expected)
        self.assertAlmostEqual(a.REFERENCE_PA*10**(85/20)*np.sqrt(2),.5029733718731742)

    def test_ten_db_level_shift_is_sqrt_ten_at_every_channel(self):
        f=a.centre_frequencies()
        for shape in a.old.SHAPES:
            np.testing.assert_allclose(a.model_gains(profile(70,shape),f)/a.model_gains(profile(60,shape),f),np.sqrt(10),rtol=1e-14)

    def test_profile_interpolation_is_in_log_frequency_and_anchored_at_reference(self):
        p=profile(shape='bass')
        np.testing.assert_allclose(a.response_offsets(p,[50,np.sqrt(50*1000),1000,np.sqrt(1000*8000),8000]),[6,3,0,-3,-6],atol=1e-14)
        ratio=a.model_gains(p,np.array([50.,1000.,8000.]))/a.model_gains(profile(),np.array([50.,1000.,8000.]))
        np.testing.assert_allclose(ratio,[10**(.3),1,10**(-.3)])

    def test_out_of_scope_profile_and_frequency_fail(self):
        changed=profile(); changed['reference_level_db']=61
        with self.assertRaises(ValueError): a.model_gains(changed,[1000.])
        for f in ([49.],[8001.],[np.nan]):
            with self.assertRaises(ValueError): a.response_offsets(profile(),f)

    def test_welch_level_and_band_energy_against_independent_tone_rms(self):
        t=np.arange(480000)/a.FS
        x=np.sqrt(2)*.1*np.cos(2*np.pi*1000*t)
        s=a.acoustic_stats(x,profile(),a.audio_spectrum(x))
        self.assertAlmostEqual(s['digital_rms'],.1,places=12)
        self.assertAlmostEqual(s['digital_rms_dbfs'],-20.,places=10)
        self.assertAlmostEqual(s['virtual_band_level_db'],60.,places=6)
        self.assertAlmostEqual(s['virtual_band_rms_pa'],.02,places=8)
        self.assertAlmostEqual(s['unshaped_Welch_energy_fraction_50_8000'],1.,places=8)
        self.assertIsNone(s['physical_SPL'])
        mixed=x+np.sqrt(2)*.1*np.cos(2*np.pi*12000*t)
        s=a.acoustic_stats(mixed,profile(),a.audio_spectrum(mixed))
        self.assertAlmostEqual(s['unshaped_Welch_energy_fraction_50_8000'],.5,places=6)
        self.assertAlmostEqual(s['virtual_band_level_db'],60.,places=5)


class FrontendTests(unittest.TestCase):
    def test_channel_grid_count_endpoints_and_erb_spacing(self):
        f=a.centre_frequencies()
        self.assertEqual(len(f),32)
        np.testing.assert_allclose(f[[0,-1]],[50,8000],atol=1e-10)
        steps=np.diff(21.4*np.log10(1+.00437*f))
        np.testing.assert_allclose(steps,np.full(31,steps[0]),rtol=1e-12)

    def test_complex_filter_against_direct_sample_recurrence(self):
        x=np.random.default_rng(53).normal(0,.05,500)
        cf=1000.; decay=np.exp(-1.019*2*np.pi*24.7*(1+.00437*cf)/a.FS)
        angle=2*np.pi*cf/a.FS
        state=np.zeros((4,2)); env=0.; expected=[]
        alpha=(1/a.FS)/(1/(2*np.pi*80)+1/a.FS)
        for value in x:
            real,imag=value,0.
            for j in range(4):
                r,i=state[j]
                state[j]=[decay*(r*np.cos(angle)-i*np.sin(angle))+real,
                          decay*(r*np.sin(angle)+i*np.cos(angle))+imag]
                real,imag=state[j]
            env+=alpha*(np.sqrt(real*real+imag*imag)-env)
            expected.append(env*2*(1-decay)**4)
        np.testing.assert_allclose(a.channel_envelope(x,cf),expected,rtol=1e-12,atol=1e-14)

    def test_channel_centre_tone_matches_peak_amplitude_and_positive_scaling(self):
        t=np.arange(a.FS)/a.FS
        for cf in (50.,1000.,8000.):
            x=.05*np.sin(2*np.pi*cf*t)
            y=a.channel_envelope(x,cf)
            self.assertLess(abs(20*np.log10(y[a.FS//2:].mean()/.05)),.1)
            np.testing.assert_allclose(a.channel_envelope(2*x,cf),2*y,rtol=1e-12,atol=1e-14)
        np.testing.assert_array_equal(a.channel_envelope(np.zeros(1000),1000),np.zeros(1000))
        for bad in (np.full(100,np.nan),np.zeros((20,2)),np.array([])):
            with self.assertRaises(ValueError): a.channel_envelope(bad,1000.)

    def test_polyphase_fir_matches_full_convolution_alignment_edges_and_floor_length(self):
        taps=a.frozen_taps(); rng=np.random.default_rng(5)
        for n in (1,47,48,49,1000,2048):
            x=rng.normal(size=n)
            expected=np.convolve(x,taps)[288+48*np.arange(n//48)]
            np.testing.assert_allclose(a.decimate(x,taps),expected,atol=1e-14)
        x=np.zeros(2000); x[48*20]=1
        self.assertEqual(np.argmax(a.decimate(x,taps)),20)
        self.assertEqual(len(a.decimate([],taps)),0)

    def test_fir_has_unity_dc_and_small_40_80_loss(self):
        taps=a.frozen_taps()
        for r in a.filter_responses(taps):
            self.assertLess(abs(r['FIR_db']),.01)
        r=a.filter_responses(taps)
        self.assertAlmostEqual(r[0]['smoother_db'],-.976,delta=.02)
        self.assertAlmostEqual(r[1]['smoother_db'],-3.03,delta=.03)


class DriveTests(unittest.TestCase):
    def test_pooling_divides_once_and_clips_before_mean(self):
        channels=np.zeros((32,10000)); channels[0]=.32
        np.testing.assert_allclose(a.pool(channels),.01)
        channels[1]=-.1
        np.testing.assert_allclose(a.pool(channels),.01)
        np.testing.assert_allclose(a.pool(np.full((32,10000),.32)),.32)
        for bad in (channels[:31],np.full((32,10000),np.nan)):
            with self.assertRaises(ValueError): a.pool(bad)

    def test_channel_cancellation_does_not_average_moduli(self):
        t=np.arange(10000)/1000
        channels=np.tile(1+np.cos(2*np.pi*40*t),(32,1))
        d=a.channel_diagnostics(channels,snapshot())
        self.assertAlmostEqual(d['mean_pool_to_strongest_channel_mean'],1.)
        self.assertAlmostEqual(d['equivalent_channels_at_strongest_mean'],32.)
        self.assertAlmostEqual(d['phase_cancellation_40_80']['ratio'][0],1.)
        channels[16:]=1-np.cos(2*np.pi*40*t)
        d=a.channel_diagnostics(channels,snapshot())
        self.assertLess(d['phase_cancellation_40_80']['ratio'][0],1e-12)
        self.assertGreater(d['phase_cancellation_40_80']['sum_of_moduli'][0],31.9)
        self.assertLess(d['pool']['amplitude_40_80'][0],1e-12)

    def test_negative_fir_samples_and_clipping_bias_are_preserved_as_diagnostics(self):
        c=np.ones((32,10000)); c[0,0]=-1.; c[1,2000]=-2.
        d=a.channel_diagnostics(c,snapshot())
        self.assertEqual(d['negative_FIR_samples_total'],2)
        self.assertEqual(d['negative_FIR_samples_in_window'],1)
        self.assertAlmostEqual(d['mean_pool_increase_from_clipping'],2/(32*8000))

    def test_compression_half_saturation_and_bound_are_in_pooled_units(self):
        x=np.array([0,.001,1,1000])
        y=a.neural_increment(x,snapshot())
        self.assertEqual(y[0],0.)
        self.assertEqual(y[2],2.)
        self.assertLess(y[3],4.)
        np.testing.assert_allclose((4*x[1:]-y[1:])/(4*x[1:]),x[1:]/(1+x[1:]))
        with self.assertRaises(ValueError): a.neural_increment([-1.],snapshot())
        changed=snapshot(); changed['parameters']['input_gain']=5
        with self.assertRaises(ValueError): a.neural_increment([1.],changed)

    def test_statistics_use_the_frozen_window_and_preserve_amplitude(self):
        t=np.arange(10000)/1000
        x=2+np.cos(2*np.pi*40*t)+.5*np.cos(2*np.pi*80*t)
        base=a.stats(x)
        self.assertAlmostEqual(base['mean'],2.)
        self.assertAlmostEqual(base['ac_rms'],np.sqrt(.625))
        np.testing.assert_allclose(base['amplitude_40_80'],[1,.5],atol=1e-12)
        x[:1000],x[9000:]=1e9,-1e9
        self.assertEqual(a.stats(x),base)

    def test_comparison_rejects_missing_scale_missing_channels_and_corruption(self):
        x=.01+np.arange(10000)*1e-6
        self.assertTrue(a.compare_input(x,x*(1+1e-12))['all_samples_within_tolerance'])
        for wrong in (x*32,x/32,x*.707,np.full(10000,np.nan),x[:-1]):
            with self.assertRaises(ValueError): a.compare_input(wrong,x)


class IntegrationTests(unittest.TestCase):
    def fixture(self,base):
        (base/'audio').mkdir()
        t=np.arange(480000)/a.FS
        audio=(.05*np.cos(2*np.pi*1000*t)).astype('<f4')
        audio_rows=[]
        for row in a.old.audio_grid():
            p=base/'audio'/(row['audio_id']+'.f32'); audio.tofile(p)
            audio_rows.append({**row,'file':p.name,'sha256':runner.sha256(p),
                               'rms_dbfs':float(20*np.log10(np.sqrt(np.mean(audio.astype(float)**2))))})
        spectrum=a.audio_spectrum(audio)
        rows=[{**r,'input':{'condition_id':r['condition_id']},
               'virtual_level_db_50_8000':a.acoustic_stats(audio,next(p for p in a.old.profiles() if p['id']==r['profile_id']),spectrum)['virtual_band_level_db']}
              for r in a.old.grid()]
        return {'conditions':rows,'candidate_snapshot':snapshot()},{'audio':audio_rows}

    def test_complete_extraction_has_72_inputs_2304_channel_rows_and_48_scale_checks(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp); manifest,audio=self.fixture(base)
            unit=.05+.02*np.cos(2*np.pi*40*np.arange(10000)/1000)
            def saved(cache,descriptor):
                row=next(r for r in manifest['conditions'] if r['condition_id']==descriptor['condition_id'])
                p=next(p for p in a.old.profiles() if p['id']==row['profile_id'])
                return unit*a.model_gains(p,a.centre_frequencies()).mean()
            with patch.object(a,'channel_envelope',return_value=np.ones(48)),patch.object(a,'decimate',return_value=unit),patch.object(a.old.rich,'load_trace',side_effect=saved):
                f=a.extract(base,manifest,audio)
            s=a.summarize(f)
            self.assertEqual(len(f['conditions']),72)
            self.assertEqual(sum(len(r['channels']) for r in f['conditions']),2304)
            self.assertEqual(s['profile_scale_checks_passed'],48)
            self.assertFalse(s['promotion_allowed'])
            self.assertFalse(s['physiological_input_mapping_validated'])
            self.assertFalse(s['physical_calibration_qualified'])
            self.assertFalse(s['holdout_release_allowed'])
            bad=copy.deepcopy(f); bad['conditions'].pop()
            with self.assertRaises(ValueError): a.summarize(bad)

    def test_incomplete_grid_or_changed_audio_is_rejected_before_reconstruction(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp); m,audio=self.fixture(base)
            bad=copy.deepcopy(m); bad['conditions'].pop()
            with self.assertRaises(ValueError): a.extract(base,bad,audio)
            bad=copy.deepcopy(m); bad['conditions'].reverse()
            with self.assertRaises(ValueError): a.extract(base,bad,audio)
            bad=copy.deepcopy(audio); bad['audio'].pop()
            with self.assertRaises(ValueError): a.extract(base,m,bad)
            (base/'audio/a0.f32').write_bytes(b'changed')
            with self.assertRaises(ValueError): a.extract(base,m,audio)

    def test_existing_results_and_cache_paths_are_protected(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            for output in (base,base/'model/new',base/'audio/new',base/'headers/new',runner.SOURCE/'new',runner.archived.SOURCE/'new'):
                with self.assertRaises(ValueError): runner.fresh_output(output,base/'model',base/'audio',base/'headers')
            self.assertEqual(runner.fresh_output(base/'new',base/'model',base/'audio',base/'headers'),(base/'new').resolve())

    def test_protocol_units_scope_and_source_hashes_are_explicit(self):
        p=a.protocol(); contract=a.unit_contract()
        self.assertEqual(p['new_neural_simulations'],0)
        self.assertEqual(p['new_human_EEG_samples'],0)
        self.assertFalse(p['per_stimulus_normalization_allowed'])
        self.assertEqual(len(p['source_code_sha256']),5)
        self.assertIn('not spikes/s',contract['channel_envelope_unit'])
        self.assertFalse(contract['measured_SPL_or_firing_rate_claim'])


if __name__=='__main__':
    unittest.main()
