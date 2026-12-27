import copy
import io
import json
from pathlib import Path
import tempfile
import unittest

from tools.public_eeg_benchmarks import lenaig_source as s


class Response(io.BytesIO):
    def __init__(self, data, status, headers):
        super().__init__(data)
        self.status, self.headers = status, headers


class RangeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.data = bytes(range(250))*4
        self.requests = []
        self.mutate = lambda response: response
        self.reader = s.RangeReader('https://example.test/file', len(self.data), Path(self.temp.name)/'ranges',
                                    page_size=32, max_bytes=128, max_requests=4, opener=self.open)
        self.addCleanup(self.reader.close)

    def open(self, request, timeout):
        self.requests.append(request)
        a, b = map(int, request.headers['Range'][6:].split('-'))
        body = self.data[a:b+1]
        return self.mutate(Response(body, 206, {'Content-Range': f'bytes {a}-{b}/{len(self.data)}',
            'ETag': '"stable"', 'Content-Length': str(len(body))}))

    def test_cross_page_seek_cache_and_receipt(self):
        self.reader.seek(20)
        self.assertEqual(self.reader.read(30), self.data[20:50])
        self.reader.seek(-25, 1)
        self.assertEqual(self.reader.read(12), self.data[25:37])
        self.assertEqual(len(self.requests), 2)
        self.assertEqual(self.requests[1].headers['If-match'], '"stable"')
        receipt = self.reader.receipt()
        self.assertEqual(receipt['downloaded_bytes'], 64)
        self.assertFalse(receipt['full_archive_checksum_verified'])
        self.assertFalse(receipt['EEG_samples_decoded'])

    def test_end_seek_and_short_last_page(self):
        self.reader.seek(-5, 2)
        self.assertEqual(self.reader.read(100), self.data[-5:])
        count = len(self.requests)
        self.assertEqual(self.reader.read(), b'')
        self.assertEqual(len(self.requests), count)

    def test_bounds_and_bulk_reads(self):
        for offset, whence in [(-1, 0), (1, 2), (0, 9)]:
            with self.assertRaises(s.SourceError):
                self.reader.seek(offset, whence)
        with self.assertRaisesRegex(s.SourceError, 'budget'):
            self.reader.read()
        self.assertEqual(len(self.requests), 0)

    def test_request_budget(self):
        for position in (0, 64, 128, 192):
            self.reader.seek(position)
            self.reader.read(1)
        self.reader.seek(256)
        with self.assertRaisesRegex(s.SourceError, 'budget'):
            self.reader.read(1)
        self.assertEqual(len(self.requests), 4)

    def test_byte_budget(self):
        self.reader.max_requests = 99
        self.reader.max_bytes = 32
        self.reader.read(32)
        with self.assertRaisesRegex(s.SourceError, 'budget'):
            self.reader.read(1)

    def test_ignored_range_rejected_without_reading_full_file(self):
        def full(response):
            response.status = 200
            return response
        self.mutate = full
        with self.assertRaisesRegex(s.SourceError, 'range'):
            self.reader.read(1)
        self.assertEqual(self.reader.fetched, 0)

    def test_wrong_range_and_compression_rejected(self):
        for key, value in [('Content-Range', 'bytes 0-31/9999'), ('Content-Encoding', 'gzip'),
                           ('Content-Length', '1000'), ('ETag', 'W/"weak"')]:
            def altered(response):
                response.headers[key] = value
                return response
            self.mutate = altered
            with self.assertRaises(s.SourceError):
                self.reader.read(1)

    def test_changed_etag_rejected(self):
        self.reader.read(1)
        self.reader.seek(64)
        def changed(response):
            response.headers['ETag'] = '"changed"'
            return response
        self.mutate = changed
        with self.assertRaisesRegex(s.SourceError, 'ETag'):
            self.reader.read(1)

    def test_missing_etag_requires_explicit_snapshot_mode(self):
        def missing(response):
            response.headers.pop('ETag')
            return response
        self.mutate = missing
        with self.assertRaisesRegex(s.SourceError, 'ETag'):
            self.reader.read(1)
        self.reader.allow_missing_etag = True
        self.assertEqual(self.reader.read(40), self.data[:40])
        self.assertFalse(self.reader.receipt()['object_ETag_verified'])
        self.assertFalse(self.reader.receipt()['full_archive_checksum_verified'])

    def test_truncated_and_oversized_response_rejected(self):
        for n in (31, 33):
            def wrong_body(response):
                return Response(bytes(n), response.status, response.headers)
            self.mutate = wrong_body
            with self.assertRaisesRegex(s.SourceError, 'body'):
                self.reader.read(1)

    def test_cache_corruption_rejected(self):
        self.reader.read(1)
        path = self.reader.cache / self.reader.ranges[0]['file']
        path.write_bytes(b'x'*32)
        self.reader.seek(0)
        with self.assertRaisesRegex(s.SourceError, 'Cached'):
            self.reader.read(1)


class QualificationTests(unittest.TestCase):
    def entry(self, path):
        return {'path': path, 'size': 20, 'compressed_size': 10, 'directory': False, 'symlink': False}

    def test_complete_eeg_archive_does_not_imply_audio(self):
        entries = [self.entry(f'EEG_24Chan_AudioStim/EXP{1 if p <= 24 else 2}/S1/R{r}/{p:02}_R{r}.gdf')
                   for p in range(1, 49) for r in (1, 2)]
        result = s.classify_entries(entries)
        self.assertTrue(result['EEG_paths_complete'])
        self.assertEqual(result['category_counts'], {'EEG': 96})
        self.assertFalse(s.classify_entries(entries[:-1])['EEG_paths_complete'])

    def test_audio_code_and_unknown_payloads_distinguished(self):
        result = s.classify_entries([self.entry(n) for n in ['readme', 'audio.wav', 'generate.m', 'mixed.mat']])
        self.assertEqual(result['category_counts'], {'audio': 1, 'code': 1, 'documentation': 1,
                                                   'unknown_requires_inspection': 1})

    def test_unsafe_duplicate_and_link_entries_fail(self):
        for path in ('../x', '/etc/passwd', 'a/../../x', 'C:/data', 'a\\b'):
            with self.assertRaises(s.SourceError):
                s.classify_entries([self.entry(path)])
        with self.assertRaises(s.SourceError):
            s.classify_entries([self.entry('x'), self.entry('x')])
        link = self.entry('x')
        link['symlink'] = True
        with self.assertRaises(s.SourceError):
            s.classify_entries([link])

    def test_missing_or_false_evidence_blocks_simulation(self):
        evidence = dict.fromkeys(['EEG_paths_complete', 'exact_audio_available', 'stimulus_condition_mapping_verified',
                                 'presentation_levels_reconstructable', 'measurement_protocol_defined'], True)
        self.assertTrue(s.qualify(evidence)['exact_stimulus_simulation_allowed'])
        self.assertFalse(s.qualify(evidence)['new_human_EEG_analysis_allowed'])
        for key in evidence:
            changed = dict(evidence, **{key: False})
            result = s.qualify(changed)
            self.assertEqual(result['failed_gates'], [key])
            self.assertFalse(result['exact_stimulus_simulation_allowed'])
            changed[key] = None
            with self.assertRaises(s.SourceError):
                s.qualify(changed)

    def test_record_identity_is_pinned(self):
        record = {'id': 21156618, 'doi': '10.5281/zenodo.21156618', 'metadata': {'description': 'x'},
                  'files': [{'key': 'EEG_24Chan_AudioStim.rar', 'size': s.ARCHIVE_BYTES,
                             'checksum': 'md5:'+s.ARCHIVE_MD5, 'links': {'self': s.ARCHIVE_URL}}]}
        self.assertEqual(s.pinned_record(json.dumps(record))['id'], 21156618)
        for field, value in [('size', 1), ('checksum', 'wrong'), ('key', 'other.rar')]:
            changed = copy.deepcopy(record)
            changed['files'][0][field] = value
            with self.assertRaises(s.SourceError):
                s.pinned_record(json.dumps(changed))


if __name__ == '__main__':
    unittest.main()
