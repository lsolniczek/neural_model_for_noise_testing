import copy
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
from scipy import signal
from tools.public_eeg_benchmarks import paired_burst as c
from tools.public_eeg_benchmarks import run_paired_burst as runner


def passing_rows():
    return [dict(level_db=l, history_fraction=.02, families={f:dict(error_response=.03, error_history=.02) for f in c.FAMILIES}) for l in c.LEVELS]


def training_fixture():
    rng = np.random.default_rng(43)
    first = rng.normal(size=250)
    cond = rng.normal(size=(5, 250))
    history = .1*rng.normal(size=(5, 250))
    iso = cond-history
    target = dict(first=3*first, conditional=3*cond, history=3*history, isolated=3*iso)
    variants = dict(first=np.array([first, first**2]), conditional=np.stack([cond, cond**2], axis=1),
        history=np.stack([history, history**2], axis=1), isolated=np.stack([iso, iso**2], axis=1))
    return variants, target


class StimulusTests(unittest.TestCase):
    def test_protocol_grid_and_budget(self):
        c.validate_protocol(c.protocol())
        self.assertEqual({p:len(c.conditions(p)) for p in c.PHASES}, c.COUNTS)
        self.assertEqual(len(c.audio_conditions()), 74)
        self.assertEqual(len({x['id'] for x in c.audio_conditions()}), 74)
        self.assertEqual(2*sum(c.COUNTS.values()), 152)
        self.assertEqual(2*sum(c.COUNTS[p] for p in c.PHASES[:3]), 80)
        self.assertEqual([len(v) for v in c.labels().values()], [1, 1, 23, 9, 207])
        for key, value in [('gain',8), ('new_eeg',True), ('threshold',.02), ('gaps_ms',[50]), ('max_compute_seconds',900)]:
            p = c.protocol(); p[key] = value
            with self.assertRaises(ValueError): c.validate_protocol(p)

    def test_burst_copies_timing_and_active_rms(self):
        for real in [0,1]:
            for level in c.LEVELS:
                b = c.burst(real,level)
                self.assertEqual(b[0],0); self.assertEqual(b[-1],0)
                self.assertAlmostEqual(np.sqrt(np.mean(b.astype(float)**2)),10**((level-100)/20),places=9)
                for gap in c.GAPS:
                    cond = c.condition(real,level,'pair',gap)
                    x = c.waveform(cond); a = 2000*48; start_b = (2050+gap)*48
                    np.testing.assert_array_equal(x[a:a+2400],b)
                    np.testing.assert_array_equal(x[start_b:start_b+2400],b)
                    self.assertTrue(np.all(x[a+2400:start_b]==0))
                    stats = c.audio_stats(x,cond)
                    self.assertLess(stats['out_of_band_power_fraction'],.01)
                    self.assertAlmostEqual(stats['whole_rms']/stats['active_rms'],np.sqrt(.1/4),places=12)

    def test_seed_and_long_prefix_do_not_renormalize(self):
        np.testing.assert_array_equal(c.burst(0,70),c.burst(0,70))
        self.assertFalse(np.array_equal(c.burst(0,70),c.burst(1,70)))
        short = c.waveform(c.condition(0,70,'pair',25))
        long = c.waveform(c.condition(0,70,'pair',25,True))
        np.testing.assert_array_equal(short,long[96000:])
        np.testing.assert_allclose(c.burst(0,73),c.burst(0,70)*10**(.15),rtol=2e-7)

    def test_audio_corruption_and_manifest_integrity(self):
        cond=c.condition(0,70,'pair',100); original=c.waveform(cond)
        for change in ['nan','clip','outside','level','different']:
            x=original.copy()
            if change=='nan':x[96001]=np.nan
            elif change=='clip':x[96001]=1.
            elif change=='outside':x[10]=.1
            elif change=='level':x*=.5
            else:x[(2150*48)+100]*=-1
            with self.subTest(change=change),self.assertRaises(ValueError):c.audio_stats(x,cond)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); p=root/'p.json';c.write(p,c.protocol())
            c.prepare_audio(root/'audio',p);c.validate_audio(root/'audio',p)
            m=c.load(root/'audio/manifest.json');file=root/'audio'/m['audio'][0]['file'];file.write_bytes(b'bad')
            with self.assertRaises(ValueError):c.validate_audio(root/'audio',p)


class ReadoutTests(unittest.TestCase):
    def test_linear_memory_overlap_is_not_interaction(self):
        a=np.zeros(4000);b=a.copy();a[2000:2050]=1;b[2075:2125]=1
        h=lambda x:signal.lfilter([.01],[1,-.99],x)
        initial=.2*np.exp(-np.arange(4000)/200)
        y0=initial;ya=h(a)+initial;yb=h(b)+initial;yab=h(a+b)+initial
        r=c.readout(y0,ya,yb,yab,2075)
        self.assertGreater(ya[2075],.1)
        np.testing.assert_allclose(r['conditional'],r['isolated'],atol=2e-15)
        np.testing.assert_allclose(r['history'],0,atol=2e-15)

    def test_readout_window_and_no_local_baseline_or_peak_alignment(self):
        t=np.arange(4000,dtype=float);base=4+.01*t
        a=base+np.sin(t);b=base+np.cos(t);ab=a+b-base+np.cos(t*.7)
        r=c.readout(base,a,b,ab,2200)
        np.testing.assert_allclose(r['history'],np.cos(t[2200:2450]*.7),atol=2e-14)
        ab[:2200]=1e10;ab[2450:]=-1e10
        np.testing.assert_allclose(c.readout(base,a,b,ab,2200)['history'],r['history'])
        for bad,start in [(np.zeros(10),2200),(np.full(4000,np.nan),2200),(base,3800),(base,2200.)]:
            with self.assertRaises(ValueError):c.readout(base,a,b,bad,start)

    def test_frontend_interaction_with_linear_kernel_is_not_neural_evidence(self):
        a=np.zeros(4000);b=a.copy();a[2000:2200]=.3;b[2075:2275]=.3
        frontend=lambda x:x/(1+x)
        h=lambda x:signal.lfilter([0,.1],[1,-.9],x)
        x=[frontend(v) for v in [np.zeros(4000),a,b,a+b]]
        r=c.readout(*[h(v) for v in x],2075)
        self.assertGreater(np.linalg.norm(r['history']),.01)
        expected=h(x[3]-x[1]-x[2]+x[0])[2075:2325]
        np.testing.assert_allclose(r['history'],expected,atol=2e-15)

    def test_compression_before_subtraction(self):
        lm=c.tangent.linearization(c.expected_snapshot())
        a=np.full(4000,.2);b=np.full(4000,.3);zero=np.zeros(4000)
        arrays=[c.baselines(v,lm)['compressor'] for v in [zero,a,b,a+b]]
        r=c.readout(*arrays,2075)
        ci=c.CS.index(1.)
        expected=.5/1.5-.2/1.2-.3/1.3
        np.testing.assert_allclose(r['history'][ci],expected,atol=1e-15)
        self.assertGreater(abs(expected),.01)
        with self.assertRaises(ValueError):c.baselines(-a,lm)

    def test_linearized_response_and_own_silence(self):
        lm=c.tangent.linearization(c.expected_snapshot());x=np.zeros(4000);x[2000]=.1
        values=c.baselines(x,lm);z=c.baselines(np.zeros(4000),lm)
        actual=values['linear'][-1]-z['linear'][-1]
        state=np.zeros(2);ad=np.array(lm['Ad']);bd=np.array(lm['Bd'])[:,0];read=np.array(lm['C'])[0]
        expected=[]
        for u in x:
            expected.append(float(read@state));state=ad@state+bd*u
        np.testing.assert_allclose(actual,expected,atol=1e-14)
        self.assertAlmostEqual(actual[2000],0.,places=14)
        self.assertGreater(actual[2001],0.)
        index=c.CS.index(1.)*23+22
        np.testing.assert_allclose(values['compressor_linear'][index],c.tangent.linear_trace(x,c.tangent.kernel(lm,4000),True),atol=1e-15)

    def test_warmup_check_detects_initialization_effect(self):
        short={'silence4':dict(response=np.zeros(4000))};long={'silence6':dict(response=np.zeros(6000))}
        for l in c.LEVELS:
            x=np.zeros(4000);x[2000:2200]=.1
            short[c.condition(0,l,'pair',25)['id']]=dict(response=x)
            long[c.condition(0,l,'pair',25,True)['id']]=dict(response=np.r_[np.zeros(2000),x])
        self.assertEqual(c.warmup(short,long,0)['level_checks'][0]['relative_error'],0)
        long[c.condition(0,70,'pair',25,True)['id']]['response'][4100]+=.01
        with self.assertRaisesRegex(ValueError,'warmup changes'):c.warmup(short,long,0)
        short['silence4']['response'][1750]=1e-5
        with self.assertRaisesRegex(ValueError,'unstable silence'):c.warmup(short,long,0)


class FitAndDecisionTests(unittest.TestCase):
    def test_scaled_curve_and_independent_lstsq(self):
        variants,target=training_fixture();folds=c.fit_folds(variants,target);pred=c.predict_folds(variants,folds)
        self.assertLess(c.score(target,pred)['error_response'],1e-14)
        for i,f in enumerate(folds):
            self.assertEqual(f['variant_index'],0);self.assertAlmostEqual(f['scale'],3.)
            self.assertNotIn(c.GAPS[i],f['train_gaps_ms'])
            x=np.concatenate([variants['first'][0],*[variants['conditional'][j,0] for j in range(5) if j!=i]])
            y=np.concatenate([target['first'],*[target['conditional'][j] for j in range(5) if j!=i]])
            self.assertAlmostEqual(f['scale'],np.linalg.lstsq(x[:,None],y,rcond=None)[0][0],places=13)

    def test_held_gap_and_b_only_do_not_affect_its_fit(self):
        variants,target=training_fixture();original=c.fit_folds(variants,target)
        target['conditional'][2]*=1000;target['isolated']*=200;target['history']*=100
        modified=c.fit_folds(variants,target)
        self.assertEqual(original[2],modified[2])

    def test_confirmation_reuses_development_fits(self):
        v,t=training_fixture(); variants={f:v for f in c.FAMILIES}
        first=c.evaluate_panel(t,t,variants)
        frozen={f:first['families'][f]['folds'] for f in c.FAMILIES}
        altered=copy.deepcopy(t);altered['conditional']*=100;altered['history']*=100
        with patch.object(c,'fit_folds',side_effect=AssertionError('Confirmation refitted')):
            confirmation=c.evaluate_panel(altered,t,variants,frozen)
        for f in c.FAMILIES:
            self.assertEqual(first['families'][f]['folds'],confirmation['families'][f]['folds'])
            self.assertEqual(first['families'][f]['predictions'],confirmation['families'][f]['predictions'])

    def test_zeros_ties_signed_values_and_invalid_inputs(self):
        fit=c.select_variant(np.zeros((2,4)),np.ones(4));self.assertEqual(fit['variant_index'],0);self.assertEqual(fit['scale'],0)
        fit=c.select_variant(np.array([[-1.,2.,-3.]]),np.array([2.,-4.,6.]));self.assertEqual(fit['scale'],0.)
        for x,y in [(np.zeros((0,4)),np.ones(4)),(np.zeros((2,4)),np.ones(3)),(np.ones((1,4)),[np.nan]*4)]:
            with self.assertRaises(ValueError):c.select_variant(x,y)
        v,t=training_fixture();t['isolated'][0]=0
        with self.assertRaisesRegex(ValueError,'insufficient_response'):c.score(t,c.predict_folds(v,c.fit_folds(v,t)))

    def test_score_uses_isolated_response_not_tiny_history(self):
        iso=np.ones((5,250));target=dict(isolated=iso,conditional=iso*1.001,history=iso*.001)
        prediction=dict(conditional=iso,history=iso*0)
        s=c.score(target,prediction)
        self.assertAlmostEqual(s['error_response'],.001)
        self.assertAlmostEqual(s['error_history'],.001)
        self.assertAlmostEqual(s['history_fraction'],.001)

    def test_gates_require_every_level_family_and_both_metrics(self):
        for level in range(3):
            for f in c.FAMILIES:
                for key in ['error_response','error_history']:
                    rows=passing_rows();rows[level]['families'][f][key]=.01
                    self.assertFalse(c.gate(rows)['passed'])
        rows=passing_rows();self.assertTrue(c.gate(rows)['passed'])
        rows[2]['history_fraction']=.01;self.assertFalse(c.gate(rows)['passed'])
        with self.assertRaises(ValueError):c.gate(rows[:-1])
        rows=passing_rows();rows[0]['families']['zero']['error_history']=np.nan
        with self.assertRaises(ValueError):c.gate(rows)

    def test_decision_and_stop_prevent_confirmation_after_failure(self):
        failed=dict(passed=False);passed=dict(passed=True)
        self.assertEqual(c.final_decision(failed)['status'],'not_informative_for_current_nmm')
        with self.assertRaises(ValueError):c.final_decision(failed,passed)
        self.assertEqual(c.final_decision(passed)['status'],'confirmation_required')
        self.assertEqual(c.final_decision(passed,failed)['status'],'not_replicated')
        self.assertEqual(c.final_decision(passed,passed)['status'],'candidate_for_noise_recovery')
        self.assertEqual(runner.expected_phases(dict(gate=failed)),c.PHASES[:3])

    def test_budget_reuse_identity_negative_and_overflow(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);p=root/'budget.json'
            empty=dict(protocol_sha256='p',audio_manifest_sha256='a',hard_limit=200,reservations=[])
            c.write(p,empty);self.assertEqual(runner.reserve(p,'development',root/'d','p','a'),'t000')
            with self.assertRaises(ValueError):runner.reserve(p,'development',root/'d','p','a')
            for n in [-1,0,True,2**64,170]:
                ledger=copy.deepcopy(empty);ledger['reservations']=[dict(ticket='t000',phase='development',output=str(root/'d'),trajectories=n)]
                c.write(p,ledger)
                with self.assertRaises(ValueError):runner.reserve(p,'development',root/'r','p','a')
            c.write(p,empty)
            with self.assertRaises(ValueError):runner.reserve(p,'development',root/'r','wrong','a')


class BridgeTests(unittest.TestCase):
    def test_invalid_requests_are_rejected_before_simulation(self):
        binary=c.ROOT/'target/release/p12_paired_burst_bridge'
        if not binary.is_file():self.skipTest('Build release bridge first')
        modes=['protocol','budget','negative_budget','ticket','hash','nonfinite','clipping','grid','claimed','existing','level','outside','pair']
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);p=root/'protocol.json';audio=root/'audio';ledger=root/'budget.json'
            c.write(p,c.protocol());c.prepare_audio(audio,p);original=c.load(audio/'manifest.json')
            row=next(r for r in original['audio'] if r['condition']['id']=='d_l67_pair_g25')
            file=audio/row['file'];raw=file.read_bytes()
            for mode in modes:
                with self.subTest(mode=mode):
                    out=root/('out_'+mode);proto=c.protocol();m=copy.deepcopy(original);file.write_bytes(raw)
                    if mode=='protocol':proto['new_eeg']=True
                    c.write(p,proto);m['protocol_sha256']=c.sha(p)
                    if mode=='grid':m['audio'].pop()
                    if mode in ['hash','nonfinite','clipping','level','outside','pair']:
                        x=np.frombuffer(raw,dtype='<f4').copy()
                        if mode=='hash':x[96001]*=2
                        elif mode=='nonfinite':x[96001]=np.nan
                        elif mode=='clipping':x[96001]=1.
                        elif mode=='level':x*=.5
                        elif mode=='outside':x[10]=.1
                        else:x[2075*48+100]*=-1
                        x.tofile(file)
                        if mode!='hash':
                            next(r for r in m['audio'] if r['file']==file.name)['sha256']=c.sha(file)
                    c.write(audio/'manifest.json',m)
                    entries=[] if mode=='ticket' else [dict(ticket='t000',phase='development',output=str(out),trajectories=34)]
                    if mode=='budget':entries.append(dict(ticket='t001',phase='development',output=str(root/'other'),trajectories=200))
                    if mode=='negative_budget':entries[0]['trajectories']=-1
                    c.write(ledger,dict(protocol_sha256=c.sha(p),audio_manifest_sha256=c.sha(audio/'manifest.json'),hard_limit=200,reservations=entries))
                    if mode=='claimed':(root/'t000.started').touch()
                    if mode=='existing':out.mkdir()
                    result=subprocess.run([str(binary),'--protocol',str(p),'--audio',str(audio),'--output-dir',str(out),
                        '--ledger',str(ledger),'--ticket','t000','--phase','development'],capture_output=True,text=True,timeout=20)
                    self.assertNotEqual(result.returncode,0)
                    self.assertFalse(out.exists() and any(out.iterdir()))
                    expected=dict(protocol='unsupported protocol',budget='budget or protocol mismatch',negative_budget='invalid reservation',
                        ticket='invalid execution ticket',hash='audio hash or duration mismatch',nonfinite='clipped/nonfinite audio',
                        clipping='clipped/nonfinite audio',grid='audio grid/protocol mismatch',claimed='exists',existing='refusing existing output',
                        level='active level mismatch',outside='audio outside stimulus window',pair='different paired bursts')[mode]
                    self.assertIn(expected,result.stderr)
                    if mode=='claimed':(root/'t000.started').unlink()
                    else:self.assertFalse((root/'t000.started').exists())


if __name__=='__main__':unittest.main()
