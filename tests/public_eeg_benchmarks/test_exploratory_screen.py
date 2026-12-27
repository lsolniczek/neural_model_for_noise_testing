import copy
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np
from scipy import signal

from tools.public_eeg_benchmarks import assr2_pilot as pilot
from tools.public_eeg_benchmarks import exploratory_screen as screen
from tools.public_eeg_benchmarks import run_exploratory_screen as runner


class CommonMeasurementTests(unittest.TestCase):
    def setUp(self):
        self.c=screen.protocol()["measurement"]
        self.fs=1000
        self.t=np.arange(15000)/self.fs
        self.x=3e-4*np.sin(2*np.pi*40.96*self.t)+7e-5*self.t

    def test_common_estimator_matches_independent_scipy_periodogram(self):
        actual=screen.measure(self.x,self.fs,40.96,self.c)
        spectra=[]
        for start in (2000,8250):
            f,p=signal.periodogram(self.x[start:start+6250],fs=self.fs,window="hann",detrend="linear",scaling="density")
            spectra.append(p)
        p=np.mean(spectra,axis=0)
        self.assertAlmostEqual(actual["target_psd"]/p[256],1.,places=12)
        self.assertAlmostEqual(actual["neighbor_noise_psd"]/np.mean(p[256+np.array(self.c["noise_bin_offsets"])]),1.,places=7)

    def test_common_estimator_matches_frozen_EEG_measurement_in_physical_units(self):
        p=json.loads((runner.ROOT/"benchmarks/p12/assr2_pilot/protocol.json").read_text())
        p["eeg_windows_per_block"]=2
        noisy=self.x+np.random.default_rng(4).normal(0,1e-4,len(self.x))
        original=pilot.measure_windows(noisy[2000:14500],np.zeros(12500,dtype=bool),self.fs,40.96,p)
        new=screen.measure(noisy,self.fs,40.96,self.c)
        self.assertAlmostEqual(new["target_psd"]*1e12/original["target_psd_uv2_per_hz"],1.,places=12)
        self.assertAlmostEqual(new["snr_db_diagnostic_only"],original["target_snr_db"],places=10)

    def test_amplitude_scaling_and_offset_invariance(self):
        a=screen.measure(self.x,self.fs,40.96,self.c)
        b=screen.measure(2*self.x+2.5,self.fs,40.96,self.c)
        self.assertAlmostEqual(b["target_psd"]/a["target_psd"],4.,places=9)
        self.assertAlmostEqual(b["target_log_power_db"]-a["target_log_power_db"],20*np.log10(2),places=9)

    def test_missing_samples_nonfinite_and_frequency_rounding_are_rejected(self):
        for x,rate in ((self.x[:14000],40.96),(self.x*np.nan,40.96),(self.x,35.),(self.x,81.92)):
            with self.assertRaises(ValueError):
                screen.measure(x,self.fs,rate,self.c)

    def test_psd_means_before_log_and_inputs_unchanged(self):
        x=self.x.copy(); x[8250:14500]*=3
        saved=x.tobytes()
        r=screen.measure(x,self.fs,40.96,self.c)
        self.assertAlmostEqual(r["target_psd"],np.mean(r["window_target_psd"]),places=18)
        self.assertAlmostEqual(r["target_log_power_db"],10*np.log10(np.mean(r["window_target_psd"])))
        self.assertEqual(x.tobytes(),saved)

    def test_linear_filter_superposition_and_delay(self):
        x=np.random.default_rng(7).normal(size=500)
        for order in (1,2):
            a=screen.linear_response(x,self.fs,.01,order)
            b=screen.linear_response(x*3,self.fs,.01,order)
            np.testing.assert_allclose(b,3*a,atol=1e-15)
        impulse=np.zeros(5); impulse[0]=1
        y=screen.linear_response(impulse,self.fs,.01,1)
        self.assertEqual(y[0],0.)
        self.assertAlmostEqual(y[1],1-np.exp(-.1))

    def test_linear_filter_frequency_response_matches_transfer_function(self):
        a=screen.measure(self.x,self.fs,40.96,self.c)["target_psd"]
        for tau in (.0025,.04):
            decay=np.exp(-1/(self.fs*tau))
            _,h=signal.freqz([0.,1-decay],[1.,-decay],worN=[2*np.pi*40.96/self.fs])
            for order in (1,2):
                filtered=screen.linear_response(self.x,self.fs,tau,order)
                measured=screen.measure(filtered,self.fs,40.96,self.c)["target_psd"]
                self.assertAlmostEqual(measured/a,abs(h[0])**(2*order),places=8)


class RecoveryTests(unittest.TestCase):
    def test_exact_affine_prediction_extrapolates_to_unseen_conditions(self):
        x=np.array([[0.,1.,2.,3.,4.,5.]])
        predicted=screen.fitted_predictions(x,np.array([[2.,5.,8.,11.]]),[0,1,2,3],[4,5])
        np.testing.assert_allclose(predicted,[[14.,17.]],atol=1e-12)

    def test_variant_selection_uses_training_only(self):
        x=np.array([[0.,1.,2.,3.,4.],[0.,1.,4.,9.,-200.]])
        # The second variant fits training perfectly, even though test prediction is absurd.
        result=screen.fitted_predictions(x,np.array([[0.,1.,4.,9.]]),[0,1,2,3],[4])
        np.testing.assert_allclose(result,[[-200.]],atol=1e-10)

    def test_nonidentifiable_filter_ties_are_averaged_not_first_variant(self):
        x=np.array([[0.,1.,3.],[0.,1.,9.]])
        expected=screen.fitted_predictions(x,np.array([[0.,1.]]),[0,1],[2])
        np.testing.assert_allclose(expected,[[6.]])
        np.testing.assert_allclose(screen.fitted_predictions(x[::-1],np.array([[0.,1.]]),[0,1],[2]),expected)

    def test_test_feature_scaling_does_not_refit_training(self):
        x=np.array([[0.,1.,2.,3.]])
        a=screen.fitted_predictions(x,np.array([[2.,3.,4.]]),[0,1,2],[3])
        x[0,3]=30
        b=screen.fitted_predictions(x,np.array([[2.,3.,4.]]),[0,1,2],[3])
        np.testing.assert_allclose(a,[[5.]])
        np.testing.assert_allclose(b,[[32.]])

    def test_overlapping_or_insufficient_split_is_rejected(self):
        with self.assertRaises(ValueError):
            screen.fitted_predictions(np.ones((1,3)),np.ones((1,2)),[0,1],[1,2])
        with self.assertRaises(ValueError):
            screen.grouped_errors({"a":np.ones((1,4))},np.ones((2,3,4)),[1,1,2,2])

    def test_leave_person_out_predicts_without_using_their_intercept(self):
        x=np.arange(6,dtype=float)[None,:]
        y=np.stack([x[0],x[0]+6],axis=0)[None,:,:]
        errors=screen.grouped_errors({"true":x},y,[1,1,2,2,3,3])
        np.testing.assert_allclose(errors["true"],[6.],atol=1e-12)

    def test_grouped_score_distinguishes_shapes_without_noise(self):
        x=np.arange(6,dtype=float)[None,:]
        y=np.tile((1+2*x)[None,:,:],(4,3,1))
        result=screen.grouped_errors({"true":x,"wrong":np.exp(x)},y,[1,1,2,2,3,3])
        np.testing.assert_allclose(result["true"],0.,atol=1e-12)
        self.assertTrue((result["wrong"]>0.1).all())

    def test_recovery_is_deterministic_and_never_counts_ties_as_success(self):
        x=np.arange(6,dtype=float)
        f={"constant_mean":np.ones((1,6)),"acoustic_envelope":x[None,:],
           "linear_filter":np.tile(x,(10,1)),"candidate":x[None,:]}
        c=screen.protocol(); c["recovery"]["runs_per_source"]=3
        a=screen.recovery(f,[1,1,2,2,3,3],x,c)
        b=screen.recovery(f,[1,1,2,2,3,3],x,c)
        self.assertEqual(a,b)
        self.assertFalse(a["all_nonconstant_sources_meet_target"])
        for row in a["rows"]:
            self.assertEqual(sum(row["selection_counts"].values()),3)
            for name in ("candidate","linear_filter","acoustic_envelope"):
                self.assertEqual(row["selection_counts"][name],0)


class TraceAndProtectionTests(unittest.TestCase):
    def test_trace_hash_size_and_paths_are_verified(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); path=root/"trace.f64"
            np.arange(8,dtype="<f8").tofile(path)
            desc={"file":"trace.f64","samples":8,"dtype":"float64_le","sha256":pilot.sha256(path)}
            np.testing.assert_array_equal(screen.load_trace(root,desc),np.arange(8))
            for change in ({"samples":7},{"sha256":"0"*64},{"file":"../outside"},{"dtype":"float32"}):
                with self.assertRaises(ValueError): screen.load_trace(root,dict(desc,**change))

    def test_old_and_existing_outputs_and_overlapping_cache_are_protected(self):
        for p in runner.PROTECTED:
            for out in (p,p.parent,p/"nested"):
                with self.assertRaises(ValueError): runner.fresh(out)
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            with self.assertRaises(ValueError): runner.fresh(root/"cache",others=(root,))
            (root/"keep").write_text("existing")
            with self.assertRaises(ValueError): runner.fresh(root)


if __name__=="__main__":
    unittest.main()
