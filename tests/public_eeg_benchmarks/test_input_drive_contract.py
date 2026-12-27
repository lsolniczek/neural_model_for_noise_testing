import tempfile
import unittest
from pathlib import Path
import numpy as np
from tools.public_eeg_benchmarks import input_drive_contract as c
from tools.public_eeg_benchmarks import run_input_drive_contract as runner

class InputDriveContractTests(unittest.TestCase):
    def test_design_and_budget(self):
        p=c.protocol(); c.validate_protocol(p)
        self.assertEqual(len(c.conditions()),46)
        self.assertEqual(46*2*5*2,920)
        self.assertLessEqual(p['ear_simulations_with_replay'],p['hard_limit'])
        self.assertEqual(sum(r['rate_hz']==0 for r in c.conditions()),10)
        self.assertEqual(len({r['id'] for r in c.conditions()}),46)

    def test_protocol_changes_fail_closed(self):
        for field,value in [('hard_limit',100000),('run_seed',1),('arousal',.7),
                            ('input_normalization',True),('reference_level_db',90),('new_human_EEG',True)]:
            p=c.protocol();p[field]=value
            with self.assertRaises(ValueError):c.validate_protocol(p)

    def test_waveforms_are_reproducible_paired_and_in_range(self):
        bases=c.carriers(); again=c.carriers()
        for key in bases:np.testing.assert_array_equal(bases[key],again[key])
        for row in c.conditions():
            x=c.waveform(row,bases); stats=c.audio_stats(x)
            if row['level_db'] is None:
                self.assertIsNone(stats['virtual_level_db']);self.assertFalse(np.any(x))
            else:
                self.assertLess(abs(stats['virtual_level_db']-row['level_db']),.1)
                self.assertAlmostEqual(20*np.log10(stats['rms']),row['level_db']-100,places=6)
        lo=c.waveform(c.conditions()[1],bases);hi=c.waveform(c.conditions()[6],bases)
        np.testing.assert_allclose(hi,lo*10,atol=1e-9,rtol=1e-7)

    def test_noise_carrier_band_limits(self):
        f=np.fft.rfftfreq(c.N,1/c.FS)
        for key,x in c.carriers().items():
            if key=='tone':continue
            spectrum=np.fft.rfft(x)
            self.assertLess(np.max(abs(spectrum[(f<200)|(f>6000)])),1e-9)

    def test_invalid_audio_rejected(self):
        for x in [np.zeros(10),np.full(c.N,np.nan),np.ones(c.N)]:
            with self.assertRaises(ValueError):c.audio_stats(x)

    def test_independent_diagnostics_window_and_clipping(self):
        ch=np.full((32,10000),.5); ch[0,:]=-1e-10
        x=np.maximum(ch,0).mean(axis=0)
        d=c.diagnostic_values(ch,x,4.)
        self.assertEqual(d['negative_channel_samples_full'],10000)
        self.assertEqual(d['negative_channel_samples_window'],8994)
        self.assertAlmostEqual(d['input']['mean'],31*.5/32)
        self.assertAlmostEqual(d['stimulus_increment']['mean'],4*x[0]/(1+x[0]))
        self.assertEqual(d['input']['ac_rms'],0)
        d2=c.diagnostic_values(ch,x,4.)
        d2['input']['peak']+=.1
        with self.assertRaises(ValueError):c.compare_numeric(d,d2)

    def test_exact_frequency_measurement(self):
        t=np.arange(10000)/1000
        for rate in [40,80]:
            x=10+.003*np.sin(2*np.pi*rate*t)
            self.assertAlmostEqual(c.amplitude(x,rate),.003,places=13)
            self.assertLess(c.amplitude(x,120-rate),1e-14)

    def test_hash_seal_and_trace_tampering(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);p=root/'x.f64'; np.arange(10,dtype='<f8').tofile(p)
            spec=dict(file=p.name,sha256=c.sha(p),samples=10)
            np.testing.assert_array_equal(c.trace(root,spec),np.arange(10))
            runner.validate_hashes(root,{p.name:c.sha(p)})
            p.write_bytes(b'bad')
            with self.assertRaises(ValueError):c.trace(root,spec)
            with self.assertRaises(ValueError):runner.validate_hashes(root,{p.name:spec['sha256']})
            spec['file']='../x.f64'
            with self.assertRaises(ValueError):c.trace(root,spec)

    def test_existing_output_and_cache_overlap_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for out,cache in [(root,root/'cache'),(root/'out',root/'out/cache'),(root,root.parent/'cache')]:
                with self.assertRaises(ValueError):runner.validate_locations(out,cache)

if __name__=='__main__':unittest.main()
