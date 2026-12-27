import hashlib
import subprocess
import tempfile
import unittest
from pathlib import Path
import numpy as np
from tools.public_eeg_benchmarks import kv2tm_gain_screen as c
from tools.public_eeg_benchmarks import run_kv2tm_gain_screen as runner


class KV2TMGainTests(unittest.TestCase):
    def test_design_counts_and_preserved_conventions(self):
        p=c.protocol();c.validate_protocol(p)
        self.assertEqual(len(c.conditions()),33)
        self.assertEqual(sum(not v['control'] for v in c.conditions()),30)
        self.assertEqual(33*len(p['gains'])*2,594)
        self.assertEqual([len(v) for v in c.baseline_labels().values()],[1,1,10,9,90])
        self.assertEqual(p['window_samples'],[1000,11000])
        self.assertEqual(p['noise_std'],0)

    def test_protocol_changes_are_rejected(self):
        for key,value in [('noise_std',.015),('new_eeg',True),('hard_limit',10000),('shape_threshold',.005),('readout','free_offset')]:
            p=c.protocol();p[key]=value
            with self.assertRaises(ValueError):c.validate_protocol(p)

    def test_coefficient_is_fft_over_n_not_peak_amplitude(self):
        t=np.arange(14000)/1000
        for rate in c.RATES:
            x=4+2*np.cos(2*np.pi*rate*t+.31)+.5*np.sin(2*np.pi*(75-rate)*t)
            z=c.coefficient(x,rate)
            independent=np.mean(x[1000:11000]*np.exp(-2j*np.pi*rate*t[1000:11000]))
            self.assertAlmostEqual(abs(z),1.,places=13)
            self.assertAlmostEqual(c.power(x,rate),1.,places=13)
            self.assertLess(abs(z-independent),1e-13)
        for x,rate in [(np.zeros(10),35.),(np.full(14000,np.nan),40.),(np.zeros(14000),39.0625)]:
            with self.assertRaises(ValueError):c.coefficient(x,rate)

    def test_scaled_curve_predicts_omitted_depths_exactly(self):
        depths=np.array(c.DEPTHS*2)
        x=depths**2*np.repeat([1.,.8],5)
        result=c.cross_validate(np.array([x,depths]),3*x,depths)
        self.assertLess(result['relative_rms'],1e-14)
        np.testing.assert_allclose(result['predictions'],3*x,rtol=1e-14)
        for fold in result['folds']:
            self.assertEqual(len(fold['train_indices']),8)
            self.assertEqual(len(fold['test_indices']),2)
            self.assertEqual({depths[i] for i in fold['test_indices']},{fold['depth']})
            self.assertFalse(set(fold['train_indices'])&set(fold['test_indices']))

    def test_held_depth_does_not_select_variant_or_scale(self):
        train=np.arange(8);test=np.array([8,9])
        x=np.ones((2,10));x[0,test]=100.;x[1,0]=2.
        predicted,fit=c.fit_variant_predict(x,np.ones(8),train,test)
        self.assertEqual(fit['variant_index'],0)
        np.testing.assert_array_equal(predicted,[100.,100.])
        self.assertEqual(fit['scale'],1.)
        depths=np.array(c.DEPTHS*2);target=depths**2
        variants=np.array([target,depths]);first=c.cross_validate(variants,target,depths)
        altered=target.copy();altered[depths==.25]*=1000
        second=c.cross_validate(variants,altered,depths)
        self.assertEqual(first['folds'][2],second['folds'][2])
        np.testing.assert_array_equal(np.array(first['predictions'])[[2,7]],np.array(second['predictions'])[[2,7]])

    def test_zero_and_invalid_fit_inputs(self):
        pred,fit=c.fit_variant_predict(np.zeros((1,3)),np.ones(2),[0,1],[2])
        self.assertEqual(fit['scale'],0.)
        np.testing.assert_array_equal(pred,[0.])
        for x,y,tr,te in [(np.ones((1,3)),[1,1],[0,1],[1]),
            (np.ones((1,3)),[1,1],[0,0],[2]),(np.ones((1,3)),[1],[0],[3]),
            (np.ones((1,3)),[1],[0.],[2]),(np.ones((1,3)),[np.nan],[0],[2]),
            (np.ones((1,3)),[-1],[0],[2]),(np.ones((0,3)),[1],[0],[2])]:
            with self.assertRaises(ValueError):c.fit_variant_predict(x,y,tr,te)

    def test_invalid_depth_panel_rejected(self):
        with self.assertRaises(ValueError):c.cross_validate(np.ones((1,10)),np.ones(10),[.1]*10)
        with self.assertRaises(ValueError):c.cross_validate(np.ones((1,9)),np.ones(9),c.DEPTHS+c.DEPTHS[:-1])

    def test_compression_before_ear_mean_and_known_limits(self):
        t=np.arange(14000)/1000
        left=.2+.1*np.cos(2*np.pi*35*t);right=np.full(14000,.05)
        values=c.baselines(left,right,35.)
        expected=((.1*left/(.1+left))+(.1*right/(.1+right)))*.5
        wrong=c.compress((left+right)*.5,.1)
        self.assertAlmostEqual(values['compressor'][4],c.power(expected,35.),places=16)
        self.assertGreater(abs(c.power(wrong,35.)-values['compressor'][4]),1e-7)
        np.testing.assert_array_equal(c.compress(np.zeros(4),1.),np.zeros(4))
        self.assertTrue(np.all(c.compress(left,.1)<.1))
        for x,v in [(left,0),(left,np.nan),([-1.],1)]:
            with self.assertRaises(ValueError):c.compress(x,v)

    def test_lti_previous_state_impulse(self):
        x=np.r_[1.,np.zeros(9)];a=np.exp(-.1)
        y=c.linear_response(x,1000,.01,1)
        self.assertEqual(y[0],0.)
        self.assertAlmostEqual(y[1],1-a)
        self.assertAlmostEqual(y[2],a*(1-a))
        yy=c.linear_response(x,1000,.01,2)
        np.testing.assert_array_equal(yy[:2],[0.,0.])
        self.assertAlmostEqual(yy[2],(1-a)**2)

    def test_decision_requires_all_levels_and_both_questions(self):
        rows=[dict(level_db=l,gain_shape=dict(max_relative_rms=.02),best_simple_gain4=dict(relative_rms=.02,family='linear')) for l in c.LEVELS]
        self.assertEqual(c.decision(rows)['status'],'needs_noise_recovery_before_eeg')
        rows[0]['gain_shape']['max_relative_rms']=.0099
        self.assertEqual(c.decision(rows)['reasons'][0]['reason'],'gain_shape_below_one_percent')
        rows[0]['gain_shape']['max_relative_rms']=.02
        rows[2]['best_simple_gain4']['relative_rms']=.01
        self.assertEqual(c.decision(rows)['reasons'][0]['reason'],'simple_model_matches_frozen_nmm')

    def test_budget_and_reused_reservation_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);p=root/'budget.json'
            c.write(p,dict(protocol_sha256='p',source_manifest_sha256='s',hard_limit=1000,reservations=[]))
            self.assertEqual(runner.reserve(p,root/'model','p','s'),'t000')
            with self.assertRaises(ValueError):runner.reserve(p,root/'model','p','s')
            ledger=c.load(p);ledger['reservations'][0]['trajectories']=704;c.write(p,ledger)
            with self.assertRaises(ValueError):runner.reserve(p,root/'replay','p','s')
            ledger['reservations'][0]['trajectories']=-1;c.write(p,ledger)
            with self.assertRaises(ValueError):runner.reserve(p,root/'replay','p','s')

    def test_trace_tamper_and_path_traversal(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);f=root/'x.f64';np.array([1.,2.],dtype='<f8').tofile(f)
            spec=dict(file=f.name,samples=2,sha256=c.sha(f));c.trace(root,spec)
            f.write_bytes(b'changed')
            with self.assertRaises(ValueError):c.trace(root,spec)
            spec['file']='../x.f64'
            with self.assertRaises(ValueError):c.trace(root,spec)


class KV2TMGainBridgeTests(unittest.TestCase):
    """All cases are rejected before simulate_ear; no trajectory budget spent."""
    def test_invalid_requests_fail_before_simulation(self):
        binary=c.ROOT/'target/release/p12_kv2tm_gain_bridge'
        if not binary.is_file():self.skipTest('Build release bridge first')
        for mode in ['protocol','budget','ticket','input_hash','claimed_ticket']:
            with self.subTest(mode=mode),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);p=root/'protocol.json';ledger=root/'budget.json';source=root/'source';out=root/'out'
                protocol=c.protocol()
                if mode=='protocol':protocol['new_eeg']=True
                c.write(p,protocol);source.mkdir()
                if mode in ['input_hash','claimed_ticket']:
                    raw=np.zeros(14000,dtype='<f8').tobytes();digest=hashlib.sha256(raw).hexdigest();rows=[]
                    for cond in c.conditions():
                        filename=cond['id']+'.f64';(source/filename).write_bytes(raw)
                        rows.append(dict(condition=cond,input=dict(file=filename,samples=14000,sha256=digest)))
                    c.write(source/'manifest.json',dict(protocol_sha256=c.sha(p),upstream_model_sha256=protocol['upstream_model_sha256'],conditions=rows))
                    if mode=='input_hash':(source/rows[0]['input']['file']).write_bytes(b'bad')
                    else:(root/'t000.started').touch()
                reservations=[] if mode=='ticket' else [dict(ticket='t000',output=str(out),trajectories=297)]
                if mode=='budget':reservations.append(dict(ticket='t001',output=str(root/'other'),trajectories=1000))
                c.write(ledger,dict(protocol_sha256=c.sha(p),source_manifest_sha256=c.sha(source/'manifest.json') if (source/'manifest.json').exists() else 'unused',hard_limit=1000,reservations=reservations))
                result=subprocess.run([str(binary),'--protocol',str(p),'--source',str(source),'--output-dir',str(out),'--ledger',str(ledger),'--ticket','t000'],capture_output=True,text=True,timeout=10)
                self.assertNotEqual(result.returncode,0)
                self.assertFalse(out.exists())
                expected=dict(protocol='unsupported protocol',budget='budget or protocol mismatch',ticket='invalid execution ticket',input_hash='source input hash mismatch',claimed_ticket='exists')[mode]
                self.assertIn(expected,result.stderr)


if __name__=='__main__':unittest.main()
