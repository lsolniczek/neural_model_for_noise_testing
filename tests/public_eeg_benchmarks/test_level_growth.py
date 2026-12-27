import copy
import subprocess
import tempfile
import unittest
from pathlib import Path
import numpy as np
from tools.public_eeg_benchmarks import level_growth as c
from tools.public_eeg_benchmarks import run_level_growth as runner


class LevelGrowthTests(unittest.TestCase):
    def test_scaled_curves_have_no_shape_difference(self):
        q=np.array([1.,2.,5.,10.])
        result=c.shape_comparison(np.array([q,37*q,.0002*q]),[1,2,3])
        self.assertEqual(result['status'],'gain_not_identifiable')
        self.assertLess(result['max_relative_rms'],1e-14)
        self.assertAlmostEqual(result['scales'][0][1],1/37)

    def test_shape_matches_independent_least_squares(self):
        q=np.array([[.1,.3,1,3],[.1,.4,2,5],[.5,.1,.2,1]])
        result=c.shape_comparison(q,[1,2,3])
        for i in range(3):
            for j in range(3):
                a=np.linalg.lstsq(q[j][:,None],q[i],rcond=None)[0][0]
                expected=np.linalg.norm(q[i]-a*q[j])/np.linalg.norm(q[i])
                self.assertAlmostEqual(result['relative_rms'][i][j],expected,places=14)
        self.assertEqual(result['status'],'shape_gate_passed')

    def test_gate_either_side_of_one_percent(self):
        for residual,status in [(.0099,'gain_not_identifiable'),(.0101,'shape_gate_passed')]:
            # Angle between [1,0] and [sqrt(1-r^2),r] has sine r.
            q=np.array([[1.,0.],[np.sqrt(1-residual**2),residual]])
            result=c.shape_comparison(q,[1,2])
            self.assertAlmostEqual(result['max_relative_rms'],residual,places=14)
            self.assertEqual(result['status'],status)

    def test_zero_curves_and_invalid_power(self):
        self.assertEqual(c.shape_comparison([[0,0],[0,0]],[1,2])['max_relative_rms'],0)
        self.assertEqual(c.shape_comparison([[0,0],[1,2]],[1,2])['max_relative_rms'],1)
        for q in [[[1,-1],[1,2]],[[np.nan,1],[1,2]],[[np.inf,1],[1,2]],[[1],[2]],[[1,2]]]:
            with self.assertRaises(ValueError):c.shape_comparison(q,[1,2])

    def test_exact_frequency_and_fft_agree(self):
        t=np.arange(20480)/1000
        x=2+.013*np.sin(2*np.pi*39.0625*t+.31)+.2*np.sin(2*np.pi*78.125*t)
        for late,start in [(False,1024),(True,11264)]:
            amp=c.amplitude(x,late)
            independent=2*abs(np.fft.rfft(x[start:start+8192])[320])/8192
            self.assertAlmostEqual(amp,.013,places=13)
            self.assertAlmostEqual(amp,independent,places=13)
        with self.assertRaises(ValueError):c.amplitude(x[:9000])
        x[0]=np.nan
        with self.assertRaises(ValueError):c.amplitude(x)

    def test_waveform_level_and_long_prefix(self):
        short=c.waveform(dict(id='s60',level_db=60,offset_db=0,seconds=10.24))
        long=c.waveform(dict(id='l60',level_db=60,offset_db=0,seconds=20.48))
        np.testing.assert_array_equal(short[:-480],long[:len(short)-480])
        self.assertAlmostEqual(np.sqrt(np.mean(short.astype(float)**2)),.01,places=10)
        for level in [37,60,83]:
            for seconds in [10.24,20.48]:
                x=c.waveform(dict(level_db=level,offset_db=0,seconds=seconds))
                self.assertLess(abs(c.audio_stats(x,len(x))['virtual_level_db']-level),.1)

    def test_conditions_and_budget(self):
        self.assertEqual(len(c.conditions('clean')),9)
        self.assertEqual(len(c.conditions('long')),3)
        self.assertEqual(len(c.conditions('offsets')),18)
        self.assertEqual(2*sum(c.COUNTS[k] for k in ['clean','ou','long','offsets']),864)
        self.assertEqual(2*c.COUNTS['clean']+c.COUNTS['compat'],164)
        self.assertEqual(c.protocol()['max_planned_trajectories'],866)

    def test_protocol_mutations_are_rejected(self):
        for key,value in [('modulation_hz',40.),('hard_limit',10000),('physical_calibration',True),
                          ('shape_threshold',.001),('gains',[1,4,20]),('grid_trajectories_with_replay',100)]:
            p=c.protocol();p[key]=value
            with self.assertRaises(ValueError):c.validate_protocol(p)

    def test_ledger_rejects_over_budget_reuse_and_identity_change(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);p=root/'protocol.json';c.write(p,c.protocol())
            ledger=root/'budget.json'
            c.write(ledger,dict(protocol_sha256=c.sha(p),hard_limit=1000,reservations=[]))
            self.assertEqual(c.reserve(ledger,'clean',root/'model',p),'t000')
            self.assertEqual(c.load(ledger)['reservations'][0]['trajectories'],81)
            with self.assertRaises(ValueError):c.reserve(ledger,'clean',root/'model',p)
            old=c.load(ledger);old['reservations'][0]['trajectories']=999;c.write(ledger,old)
            with self.assertRaises(ValueError):c.reserve(ledger,'compat',root/'new',p)
            old['reservations'][0]['trajectories']=-1;c.write(ledger,old)
            with self.assertRaises(ValueError):c.reserve(ledger,'compat',root/'new',p)
            old['protocol_sha256']='wrong';c.write(ledger,old)
            with self.assertRaises(ValueError):c.reserve(ledger,'clean',root/'new',p)

    def test_steady_state_known_pass_fail_and_near_zero(self):
        clean=[dict(gain_index=0,condition=dict(level_db=60),amplitude=1.)]
        row=dict(gain_index=0,gain=1.,condition=dict(level_db=60),amplitude=1.,late_amplitude=1.005)
        self.assertEqual(c.steady_state(clean,[row])['status'],'steady_state_passed')
        row['late_amplitude']=1.1
        self.assertEqual(c.steady_state(clean,[row])['status'],'steady_state_not_established')
        clean[0]['amplitude']=1e-15;row['late_amplitude']=1e-16
        self.assertEqual(c.steady_state(clean,[row])['max_relative_amplitude_change'],0)

    def test_cached_trace_tampering_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);p=root/'x.f64';np.array([1.,2.],dtype='<f8').tofile(p)
            spec=dict(file=p.name,sha256=c.sha(p),samples=2)
            c.trace(root,spec);p.write_bytes(b'bad')
            with self.assertRaises(ValueError):c.trace(root,spec)

    def test_output_overlap_or_existing_directory_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            with self.assertRaises(ValueError):runner.prior.validate_locations(root,root/'cache')
            with self.assertRaises(ValueError):runner.prior.validate_locations(root/'new',root/'new/cache')


class BridgePreflightTests(unittest.TestCase):
    """Invoke the real binary only on pre-simulation failures: zero trajectories."""
    def test_invalid_budget_ticket_protocol_and_reused_ticket_fail_before_audio(self):
        binary=c.ROOT/'target/release/p12_level_growth_bridge'
        if not binary.is_file():self.skipTest('Build release bridge first')
        for mode in ['empty_ticket','over_budget','changed_protocol','already_claimed']:
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as temp:
                root=Path(temp);p=root/'protocol.json';out=root/'out';ledger=root/'budget.json'
                protocol=c.protocol()
                if mode=='changed_protocol':protocol['modulation_hz']=40
                c.write(p,protocol)
                reservations=[] if mode=='empty_ticket' else [dict(ticket='t000',phase='clean',output=str(out),trajectories=81)]
                if mode=='over_budget':reservations.append(dict(ticket='t001',phase='ou',output=str(root/'other'),trajectories=1000))
                c.write(ledger,dict(protocol_sha256=c.sha(p),hard_limit=1000,reservations=reservations))
                if mode=='already_claimed':(root/'t000.started').touch()
                result=subprocess.run([str(binary),'--protocol',str(p),'--audio',str(root/'no_audio'),
                    '--output-dir',str(out),'--ledger',str(ledger),'--ticket','t000','--phase','clean'],
                    capture_output=True,text=True,timeout=10)
                self.assertNotEqual(result.returncode,0)
                self.assertFalse(out.exists())
                if mode=='empty_ticket':self.assertIn('invalid execution ticket',result.stderr)
                elif mode=='over_budget':self.assertIn('budget or protocol mismatch',result.stderr)
                elif mode=='changed_protocol':self.assertIn('unsupported protocol',result.stderr)
                else:self.assertIn('exists',result.stderr)


if __name__=='__main__':unittest.main()
