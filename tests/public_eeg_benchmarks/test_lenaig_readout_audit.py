import copy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from scipy import signal

from tools.public_eeg_benchmarks import lenaig_readout_audit as a
from tools.public_eeg_benchmarks import run_lenaig_readout_audit as runner


def snapshot():
    return {'revision':'candidate_wc_ei_v1','config':{'integration_substeps':4},
        'neutral_arousal':.5,'integrator':'rk4_zero_order_hold_v1',
        'initial_e_i':[.1,.1],'sigmoid_thresholds':[3.,3.],
        'weights_ee_ei_ie_ii':[8.,10.,10.,2.],
        'parameters':{'tau_e_secs':.008,'tau_i_secs':.012,'input_gain':4.,
                      'baseline_excitation':.8,'arousal_gain':.8}}


def feature_rows():
    return [{'carrier':c, 'clean':{name:[float(i),float(i+1)]
             for name in ('acoustic_envelope',*a.FILTERS,'wc_tangent','wc_static_linear','candidate')},
             'noisy':{p:[float(i),float(i+1)] for p in a.old.PHASES}}
             for i,c in enumerate(a.old.CARRIERS)]


def passing_recovery():
    result=[]
    for source in a.SOURCES:
        n = 80 if source.startswith('candidate_') else 20
        counts = dict.fromkeys((*a.FAMILIES,'tie'),0)
        counts.update(candidate=n,constant_mean=100-n)
        result.append({'source':source,'noise_sd':.3,'runs':100,'selection_counts':counts})
    return result


class LinearizationTests(unittest.TestCase):
    def test_jacobian_and_input_derivative_match_independent_finite_differences(self):
        s=snapshot(); m=a.linearization(s); eq=np.array(m['equilibrium'])
        h=1e-6
        jac=np.column_stack([(a.rhs(eq+h*v,0,s)-a.rhs(eq-h*v,0,s))/(2*h) for v in np.eye(2)])
        b=(a.rhs(eq,h,s)-a.rhs(eq,-h,s))/(2*h)
        np.testing.assert_allclose(m['A'],jac,atol=1e-7,rtol=1e-8)
        np.testing.assert_allclose(np.array(m['B'])[:,0],b,atol=1e-7)
        np.testing.assert_allclose(a.rhs(eq,0,s),0,atol=1e-10)
        self.assertTrue(all(x[0]<0 for x in m['eigenvalues_real_imag']))
        self.assertFalse(m['fit_to_NMM_or_EEG'])

    def test_discretization_matches_independent_cont2discrete_oracle(self):
        m=a.linearization(snapshot())
        ad,bd,_,_,_=signal.cont2discrete((np.array(m['A']),np.array(m['B']),np.array(m['C']),np.zeros((1,1))),.001,method='zoh')
        np.testing.assert_allclose(m['Ad'],ad,rtol=0,atol=1e-9)
        np.testing.assert_allclose(m['Bd'],bd,rtol=0,atol=1e-9)

    def test_linear_filter_matches_state_recurrence_and_previous_state_timing(self):
        m=a.linearization(snapshot()); k=a.kernel(m,80)
        x=np.zeros(80); x[0]=.01; x[19]=.03
        ad,bd,c=np.array(m['Ad']),np.array(m['Bd'])[:,0],np.array(m['C'])[0]
        state=np.array(m['initial_delta']); expected=[]
        rest=m['equilibrium'][0]-m['equilibrium'][1]
        for value in x:
            expected.append(c@state+rest)
            state=ad@state+bd*value
        y=a.linear_trace(x,k)
        np.testing.assert_allclose(y,expected,rtol=0,atol=1e-14)
        self.assertAlmostEqual(y[0],0.)
        baseline=a.linear_trace(np.zeros(80),k)
        self.assertEqual(y[0],baseline[0])
        self.assertGreater(y[1],baseline[1])

    def test_superposition_and_static_compression_are_distinct(self):
        k=a.kernel(a.linearization(snapshot()),150)
        rng=np.random.default_rng(47); x=rng.uniform(0,.3,150); y=rng.uniform(0,.2,150)
        f=lambda v:a.linear_trace(v,k)-k[2]
        np.testing.assert_allclose(f(2*x+3*y),2*f(x)+3*f(y),atol=1e-14)
        np.testing.assert_allclose(a.linear_trace(x,k,True),a.linear_trace(x/(1+x),k),atol=1e-14)
        self.assertGreater(np.linalg.norm(a.linear_trace(x,k)-a.linear_trace(x,k,True)),.01)

    def test_incompatible_contract_and_bad_input_fail(self):
        for key,value in (('revision','new'),('neutral_arousal',.6),('integrator','euler')):
            with self.assertRaises(ValueError): a.linearization({**snapshot(),key:value})
        with self.assertRaises(ValueError): a.linearization({**snapshot(),'config':{'integration_substeps':2}})
        k=a.kernel(a.linearization(snapshot()),100)
        for bad in (np.zeros(99),np.full(100,np.nan),np.full(100,-1),np.zeros((100,1))):
            with self.assertRaises(ValueError): a.linear_trace(bad,k)


class MeasurementTests(unittest.TestCase):
    def test_two_harmonics_against_analytic_amplitude_phase_and_window(self):
        t=np.arange(10000)/1000
        x=7+3*np.cos(2*np.pi*40*t+.7)+.2*np.cos(2*np.pi*80*t-.3)
        expected=[3*np.exp(.7j),.2*np.exp(-.3j)]
        np.testing.assert_allclose(a.coefficients(x),expected,atol=1e-11)
        x[:1000],x[9000:]=1e10,-1e10
        np.testing.assert_allclose(a.coefficients(x),expected,atol=1e-11)
        for bad in (np.zeros(9000),np.full(10000,np.nan)):
            with self.assertRaises(ValueError): a.coefficients(bad)

    def test_replica_power_noise_correction_matches_pairwise_cross_products(self):
        rng=np.random.default_rng(4)
        z=rng.normal(size=(2,4,2))+1j*rng.normal(size=(2,4,2))
        cross=np.mean([np.real(z[:,i,:]*np.conj(z[:,j,:])) for i in range(4) for j in range(4) if i!=j],axis=(0,1))
        d=a.noise_diagnostic(z)
        np.testing.assert_allclose([r['signed_debiased_power'] for r in d],cross,atol=1e-15)
        for r in d:
            self.assertAlmostEqual(r['coherent_power']-r['estimated_noise_power_of_mean'],r['signed_debiased_power'])

    def test_negative_noise_corrected_power_is_preserved(self):
        z=np.tile(np.array([1,-1,1,-1])[None,:,None],(2,1,2))
        d=a.noise_diagnostic(z)
        self.assertTrue(all(r['nonpositive_debiased_power'] for r in d))
        np.testing.assert_allclose([r['signed_debiased_power'] for r in d],[-1/3,-1/3])
        self.assertTrue(all(r['noise_to_coherent_power'] is None for r in d))
        fixed=a.noise_diagnostic(np.full((2,4,2),2+1j))
        self.assertTrue(all(r['estimated_noise_power_of_mean']==0 for r in fixed))
        np.testing.assert_allclose([r['signed_debiased_power'] for r in fixed],[5,5])

    def test_coherent_replica_average_then_ear_power_without_cross_ear_cancellation(self):
        z=np.array([[[2,1],[4,-1]],[[-2,1],[-4,-1]]])
        np.testing.assert_allclose(a.log_powers(z),[10*np.log10(9),-300])
        for bad in (np.ones((1,4,2)),np.ones((2,4,1)),np.full((2,4,2),np.nan)):
            with self.assertRaises(ValueError): a.log_powers(bad)
            with self.assertRaises(ValueError): a.noise_diagnostic(bad)
        with self.assertRaises(ValueError): a.noise_diagnostic(np.ones((2,1,2)))

    def test_waveform_error_does_not_fit_scale_or_lag(self):
        t=np.arange(10000)/1000; x=np.cos(2*np.pi*40*t)
        self.assertAlmostEqual(a.waveform_error(x,2*x+4)['relative_demeaned_RMS_error'],1.)
        self.assertAlmostEqual(a.waveform_error(x,x+4)['mean_difference'],4.)
        self.assertIsNone(a.waveform_error(np.zeros(10000),np.zeros(10000))['relative_demeaned_RMS_error'])
        for bad in (np.zeros(1000),np.full(10000,np.nan)):
            with self.assertRaises(ValueError): a.waveform_error(x,bad)


class RecoveryTests(unittest.TestCase):
    def test_scope_fixed_readouts_sources_and_no_new_simulations(self):
        p=a.protocol()
        self.assertEqual(list(p['readouts']),['power40','power40_80'])
        self.assertEqual(len(a.SOURCES),29)
        self.assertEqual(p['new_NMM_simulations'],0)
        self.assertFalse(p['promotion_allowed'])
        self.assertFalse(p['human_EEG_analysis_allowed'])

    def test_noise_draw_at_40_is_shared_when_adding_the_second_feature(self):
        curve=np.arange(4,dtype=float)[:,None]
        one=a.synthetic_observations(curve,2,2,'power40')
        two=a.synthetic_observations(np.repeat(curve,2,axis=1),2,2,'power40_80').reshape(100,3,4,2)
        np.testing.assert_array_equal(one,two[:,:,:,0])
        self.assertFalse(np.array_equal(two[:,:,:,0],two[:,:,:,1]))
        np.testing.assert_array_equal(one,a.synthetic_observations(curve,2,2,'power40'))
        with self.assertRaises(ValueError): a.synthetic_observations(np.zeros((4,1)),2,2,'power40_80')

    def test_noise_correlation_follows_declared_measurement_assumption(self):
        rng=np.random.default_rng(np.random.SeedSequence([a.protocol()['recovery']['seed'],2,2]))
        offset=rng.normal(0,.5,(100,3,1,1))
        y=a.synthetic_observations(np.zeros((4,2)),2,2,'power40_80').reshape(100,3,4,2)
        residual=(y-offset).reshape(-1,2)
        self.assertAlmostEqual(np.corrcoef(residual.T)[0,1],(.5+.01)/1.01,delta=.07)

    def test_holdout_excludes_entire_person_and_both_features_of_carrier(self):
        features=a.matrices(feature_rows(),'power40_80')
        groups=np.repeat(a.old.CARRIERS,2)
        y=np.random.default_rng(8).normal(size=(5,3,8))
        baseline=a.grouped_predictions(features,y,groups)
        changed=y.copy(); changed[:,0,:]+=1e6
        new=a.grouped_predictions(features,changed,groups)
        for name in baseline: np.testing.assert_array_equal(new[name][:,0],baseline[name][:,0])
        changed=y.copy(); changed[:,:,2:4]-=1e6
        new=a.grouped_predictions(features,changed,groups)
        for name in baseline: np.testing.assert_array_equal(new[name][:,:,2:4],baseline[name][:,:,2:4])

    def test_identical_curves_are_never_counted_as_unique_nmm_wins(self):
        result=a.recover(feature_rows(),'power40_80')
        self.assertFalse(result['passed'])
        self.assertEqual(len(result['rows']),29*4)
        self.assertTrue(all(r['selection_counts']['candidate']==0 for r in result['rows']))

    def test_gates_require_clean_noisy_and_every_simple_source(self):
        rows=passing_recovery()
        self.assertTrue(a.gates(rows)['passed'])
        for bad in (rows[:-1],rows+[rows[0]]):
            with self.assertRaises(ValueError): a.gates(bad)
        bad=copy.deepcopy(rows); bad[0]['selection_counts']['candidate']=21
        with self.assertRaises(ValueError): a.gates(bad)
        bad[0]['selection_counts']['constant_mean']=79
        self.assertFalse(a.gates(bad)['passed'])
        bad=copy.deepcopy(rows)
        next(r for r in bad if r['source']=='candidate_confirmation')['selection_counts'].update(candidate=79,constant_mean=21)
        self.assertFalse(a.gates(bad)['passed'])
        self.assertTrue(a.gates(bad)['clean_source_gate_passed'])

    def test_passing_virtual_audit_cannot_promote_or_open_eeg(self):
        features={'conditions':[dict(r,profile_id=p['id']) for p in a.old.profiles() for r in feature_rows()],
            'waveform_comparisons':[{'wc_tangent':{'relative_demeaned_RMS_error':.01},
                                    'wc_static_linear':{'relative_demeaned_RMS_error':.02}}]*72,
            'noise_diagnostics':[{'rate_hz':f,'nonpositive_debiased_power':False} for f in a.RATES]*72}
        with patch.object(a,'recover',return_value={'rows':passing_recovery(),**a.gates(passing_recovery())}):
            s=a.design(features)['summary']
        self.assertTrue(s['all_profiles_passed']['power40_80'])
        self.assertFalse(s['promotion_allowed'])
        self.assertFalse(s['human_EEG_analysis_allowed'])
        self.assertFalse(s['physical_calibration_qualified'])
        features['conditions'].pop()
        with self.assertRaises(ValueError): a.design(features)


class ExtractionAndProtectionTests(unittest.TestCase):
    def fixture(self):
        t=np.arange(10000)/1000; x=.2+.1*np.cos(2*np.pi*40*t)+.05*np.cos(2*np.pi*80*t)
        rows=[]
        for r in a.old.grid():
            rows.append({**r,'input':{},'candidate_zero_noise':{},'candidate_noisy':[
                {'phase':p,'replica':i,'trace':{}} for p in a.old.PHASES for i in range(4)]})
        return x,{'conditions':rows,'candidate_snapshot':snapshot()}

    def test_full_grid_counts_and_two_frequency_noise_diagnostics(self):
        x,m=self.fixture()
        with patch.object(a.old.rich,'load_trace',return_value=x):
            f=a.extract(Path('.'),m)
        self.assertEqual(len(f['conditions']),36)
        self.assertEqual(len(f['waveform_comparisons']),72)
        self.assertEqual(len(f['noise_diagnostics']),144)
        self.assertEqual(len(f['conditions'][0]['clean']),26)
        self.assertTrue(all(r['estimated_noise_power_of_mean']==0 for r in f['noise_diagnostics']))

    def test_missing_or_reordered_cache_condition_or_replica_fails(self):
        x,m=self.fixture()
        with patch.object(a.old.rich,'load_trace',return_value=x):
            bad=copy.deepcopy(m); bad['conditions'].pop()
            with self.assertRaises(ValueError): a.extract(Path('.'),bad)
            bad=copy.deepcopy(m); bad['conditions'].reverse()
            with self.assertRaises(ValueError): a.extract(Path('.'),bad)
            bad=copy.deepcopy(m); bad['conditions'][0]['candidate_noisy'].pop()
            with self.assertRaises(ValueError): a.extract(Path('.'),bad)

    def test_trace_hash_tampering_is_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp); p=base/'trace.f64'
            np.zeros(10000,dtype='<f8').tofile(p)
            d={'file':p.name,'sha256':runner.sha256(p),'dtype':'float64_le','samples':10000}
            self.assertEqual(a.old.rich.load_trace(base,d).shape,(10000,))
            with p.open('r+b') as f: f.write(b'x')
            with self.assertRaises(ValueError): a.old.rich.load_trace(base,d)

    def test_result_and_cache_paths_cannot_overlap_or_be_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            for output in (base,base/'model/new',base/'audio/new',base/'headers/new',runner.SOURCE/'new'):
                with self.assertRaises(ValueError): runner.fresh_output(output,base/'model',base/'audio',base/'headers')
            self.assertEqual(runner.fresh_output(base/'new',base/'model',base/'audio',base/'headers'),(base/'new').resolve())

    def test_changed_sealed_result_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp); (base/'result.json').write_text('{}')
            runner.previous.seal(base,'seal.json',['result.json'])
            runner.previous.check_seal(base,'seal.json')
            (base/'result.json').write_text('{"changed":true}')
            with self.assertRaises(ValueError): runner.previous.check_seal(base,'seal.json')


if __name__=='__main__':
    unittest.main()
