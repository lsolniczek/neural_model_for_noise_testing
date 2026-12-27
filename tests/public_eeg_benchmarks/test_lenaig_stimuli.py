import copy
import hashlib
import io
import unittest
import tempfile
from pathlib import Path

import numpy as np
from scipy.io import wavfile

from tools.public_eeg_benchmarks import lenaig_stimuli as s


class SourceTests(unittest.TestCase):
    def tree(self):
        return {'sha': s.TREE_SHA, 'truncated': False, 'tree': [
            {'path': p, 'mode': '100644', 'size': 1920044 if p.endswith('.wav') else 609,
             'type': 'blob', 'sha': 'a'*40} for p in ['README.md', *s.WAVS]]}

    def test_tree_commit_identity_and_complete_files(self):
        tree = self.tree()
        self.assertEqual(len(s.file_list(tree)), 5)
        for change in [{'sha': s.COMMIT}, {'truncated': True}, {'tree': tree['tree'][:-1]}]:
            with self.assertRaises(s.source.SourceError):
                s.file_list({**tree, **change})

    def test_blob_checksum_and_size(self):
        data = b'original waveform bytes'
        record = {'size': len(data), 'sha': hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()}
        self.assertEqual(s.check_blob(data, record), hashlib.sha256(data).hexdigest())
        for body in (b'x'*len(data), data[:-1]):
            with self.assertRaises(s.source.SourceError):
                s.check_blob(body, record)

    def test_download_bounds_duplicates_and_paths(self):
        for field, value in [('path', '../outside.wav'), ('size', 10**9), ('mode', '120000')]:
            tree = self.tree()
            tree['tree'][1][field] = value
            with self.assertRaises(s.source.SourceError):
                s.file_list(tree)
        tree = self.tree()
        tree['tree'].append(copy.deepcopy(tree['tree'][0]))
        with self.assertRaises(s.source.SourceError):
            s.file_list(tree)
        tree = self.tree()
        for r in tree['tree']:r['size'] = 2**21
        with self.assertRaises(s.source.SourceError):
            s.file_list(tree)

    def inventory(self, prefix):
        return {'entries': [{'category': 'EEG', 'path': f'{prefix}EXP{1 if p <= 24 else 2}/S1/R{r}/{p:02}_R{r}.gdf'}
                            for p in range(1, 49) for r in (1, 2)]}

    def test_actual_root_and_adapter_root_have_same_logical_coverage(self):
        for prefix in ('', 'EEG_24Chan_AudioStim/'):
            result = s.source_inventory(self.inventory(prefix))
            self.assertTrue(result['complete_48_ids_two_runs'])
            self.assertEqual(result['adapter_expected_root_present'], bool(prefix))
            self.assertFalse(result['unique_human_count_verified'])
        incomplete = self.inventory('')
        incomplete['entries'].pop()
        self.assertFalse(s.source_inventory(incomplete)['complete_48_ids_two_runs'])

    def test_source_layout_rejects_alias_duplicates_and_wrong_runs(self):
        inv = self.inventory('')
        inv['entries'].append({'category': 'EEG', 'path': 'EEG_24Chan_AudioStim/EXP1/S1/R1/01_R1.gdf'})
        with self.assertRaises(s.source.SourceError):
            s.source_inventory(inv)
        for path in ('arbitrary/EXP1/S1/R1/01_R1.gdf', 'EXP1/S1/R1/01_R2.gdf', 'EXP2/S1/R1/01_R1.gdf'):
            inv = {'entries': [{'category': 'EEG', 'path': path}]}
            with self.assertRaises(s.source.SourceError):
                s.source_inventory(inv)


class AudioTests(unittest.TestCase):
    def wav(self, x, fs=48000):
        stream = io.BytesIO()
        wavfile.write(stream, fs, x)
        return stream.getvalue()

    def test_known_am40_rms_and_spectral_coverage(self):
        t = np.arange(480000)/48000
        x = .2*(1+np.cos(2*np.pi*40*t))*np.cos(2*np.pi*1000*t)
        result = s.audit_wav(self.wav(x.astype(np.float32)))
        row = result['channel_diagnostics'][0]
        self.assertEqual(result['duration_seconds'], 10.)
        self.assertEqual(result['channels'], 1)
        self.assertAlmostEqual(row['rms_dbfs'], 20*np.log10(.2*np.sqrt(.75)), places=6)
        self.assertAlmostEqual(row['hilbert_envelope_40hz_amplitude_over_dc'], 1., places=6)
        self.assertGreater(row['energy_fraction_50_8000_hz'], .999999)
        self.assertFalse(result['physical_SPL_inferred'])

    def test_pcm_integer_scaling_stereo_and_out_of_band_energy(self):
        t = np.arange(480000)/48000
        x = .2*np.sin(2*np.pi*9000*t)
        raw = np.rint(x*32768).astype(np.int16)
        result = s.audit_wav(self.wav(np.column_stack([raw, raw])))
        self.assertTrue(result['stereo_channels_identical'])
        row = result['channel_diagnostics'][0]
        self.assertAlmostEqual(row['rms_dbfs'], 20*np.log10(.2/np.sqrt(2)), places=3)
        self.assertGreater(row['energy_fraction_above_8000_hz'], .999)
        different = s.audit_wav(self.wav(np.column_stack([raw, -raw])))
        self.assertFalse(different['stereo_channels_identical'])

    def test_bad_duration_channels_and_nonfinite_audio_rejected(self):
        for x in (np.zeros(48000, np.float32), np.zeros((480000, 3), np.float32),
                  np.full(480000, np.nan, np.float32)):
            with self.assertRaises(s.source.SourceError):
                s.audit_wav(self.wav(x))


class QualificationTests(unittest.TestCase):
    def evidence(self):
        gates = dict.fromkeys(('EEG_paths_complete', 'exact_audio_available',
            'stimulus_condition_mapping_verified', 'presentation_levels_reconstructable',
            'measurement_protocol_defined'), True)
        return {'gates': gates, 'reasons': dict.fromkeys(gates, 'documented evidence')}

    def evaluate(self, evidence, audits=None):
        inventory = {'complete_48_ids_two_runs': True, 'unique_human_count_verified': False}
        return s.evaluate_evidence(evidence, inventory, dict.fromkeys(s.WAVS, {}) if audits is None else audits)

    def test_missing_calibration_blocks_despite_original_audio(self):
        evidence = self.evidence()
        evidence['gates']['presentation_levels_reconstructable'] = False
        result = self.evaluate(evidence)
        self.assertEqual(result['status'], 'not_qualified')
        self.assertEqual(result['failed_gates'], ['presentation_levels_reconstructable'])
        self.assertFalse(result['exact_stimulus_simulation_allowed'])
        self.assertFalse(result['new_human_EEG_analysis_allowed'])
        self.assertFalse(result['unique_human_count_verified'])

    def test_manual_evidence_cannot_override_verified_files(self):
        for field in ('EEG_paths_complete', 'exact_audio_available'):
            evidence = self.evidence()
            evidence['gates'][field] = False
            with self.assertRaises(s.source.SourceError):
                self.evaluate(evidence)
        with self.assertRaises(s.source.SourceError):
            self.evaluate(self.evidence(), audits={})
        evidence = self.evidence()
        evidence['reasons'].pop('presentation_levels_reconstructable')
        with self.assertRaises(s.source.SourceError):
            self.evaluate(evidence)

    def test_reference_snapshot_corruption_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'paper.pdf'
            path.write_bytes(b'reference bytes')
            evidence = {'reference_receipts': [{'cache_file': str(path), 'bytes': path.stat().st_size,
                'sha256': s.sha256(path)}]}
            s.check_references(evidence)
            path.write_bytes(b'changed content')
            with self.assertRaises(s.source.SourceError):
                s.check_references(evidence)


if __name__ == '__main__':
    unittest.main()
