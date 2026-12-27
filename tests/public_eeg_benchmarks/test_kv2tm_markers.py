import copy
import io
import itertools
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from tools.public_eeg_benchmarks import kv2tm_source as s, kv2tm_markers as m
from tools.public_eeg_benchmarks import kv2tm_eeg as old, kv2tm_eeg_repaired as revised
from tools.public_eeg_benchmarks import run_kv2tm_marker_repair as runner


def fixture(offset=-.050, sync=(0., .15, .30)):
    logged = np.r_[sync, 1.5 + 14.1*np.arange(60)]
    observed = .99986*logged
    observed[3:] += offset
    positions = np.rint(observed*1000).astype(int) + 1000
    rows = [{"log_time_seconds": float(t), "synchronization": i < 3} for i,t in enumerate(logged)]
    return positions, rows


def reference():
    blocks = []
    for i, offset in enumerate((-.050, -.051, -.0505), 1):
        found, rows = fixture(offset)
        blocks.append({"block": i, "markers": found, "mapping": rows})
    return m.reference(blocks)


class MarkerTests(unittest.TestCase):
    def test_old_results_source_cache_and_nested_outputs_are_protected(self):
        for output,cache,source_cache in (
            (runner.BASE/'child',Path('/tmp/new-kv2tm'),Path('/tmp/old-kv2tm')),
            (Path('/tmp/report'),runner.BASE,Path('/tmp/old-kv2tm')),
            (runner.ATTEMPT,Path('/tmp/new-kv2tm'),Path('/tmp/old-kv2tm')),
            (Path('/tmp/old-kv2tm/new'),Path('/tmp/new-kv2tm'),Path('/tmp/old-kv2tm')),
            (Path('/tmp/report'),Path('/tmp/old-kv2tm/new'),Path('/tmp/old-kv2tm'))):
            with self.assertRaises(ValueError): runner.paths(output,cache,source_cache)

    def test_repair_is_restricted_to_qualified_participant_and_block(self):
        for participant,block in (("S1",3),("S3",2)):
            with self.assertRaises(s.SourceError):
                revised.analyze_person('/not/opened','S3','/not/created',{'participant':participant,'block':block})

    def test_all_nonempty_sync_subsets_recover_same_sixty_trial_boundaries(self):
        found, rows = fixture()
        before = found.copy(), copy.deepcopy(rows)
        for size in (0, 1, 2):
            for deleted in itertools.combinations(range(3), size):
                damaged = np.delete(found, deleted)
                q = m.qualify(damaged, rows, reference())
                self.assertEqual(q["missing_sync_indices"], list(deleted))
                identities = dict(zip(q["mapped_row_indices"], damaged))
                self.assertEqual([identities[i] for i in range(3,63)], found[3:].tolist())
        np.testing.assert_array_equal(found, before[0])
        self.assertEqual(rows, before[1])

    def test_missing_any_stimulus_or_mixed_missing_events_are_rejected(self):
        found, rows = fixture()
        for index in range(3,63):
            for missing in ([index], [0,index], [0,1,index]):
                with self.assertRaises(s.SourceError): m.qualify(np.delete(found,missing), rows,reference())

    def test_no_sync_extra_markers_and_double_width_are_rejected(self):
        found, rows = fixture()
        for broken in (found[3:], np.sort(np.r_[found,2000]), np.r_[found[0],found[0]+1,found[2:]], np.r_[found[0],found[0],found[2:]]):
            with self.assertRaises(s.SourceError): m.qualify(broken,rows,reference())

    def test_wrong_clock_and_one_bad_timestamp_are_rejected(self):
        found, rows = fixture()
        for delta in (.02, 14.1):
            broken = found.copy(); broken[25] += round(delta*1000)
            with self.assertRaises(s.SourceError): m.qualify(broken,rows,reference())
        found,_ = fixture(offset=-.070)
        with self.assertRaises(s.SourceError): m.qualify(found[2:],rows,reference())

    def test_ambiguous_sync_assignment_is_not_resolved_by_best_fit(self):
        found, rows = fixture(sync=(0.,.002,.004))
        candidates = m.hypotheses(found[2:],rows,reference())
        self.assertGreater(sum(c["admissible"] for c in candidates),1)
        with self.assertRaisesRegex(s.SourceError,"unique"):
            m.qualify(found[2:],rows,reference())

    def test_uncertain_or_insufficient_reference_is_rejected(self):
        blocks=[]
        for i,offset in enumerate((-.050,-.051,-.065)):
            f,r=fixture(offset); blocks.append({"block":i,"markers":f,"mapping":r})
        with self.assertRaises(s.SourceError): m.reference(blocks[:2])
        with self.assertRaisesRegex(s.SourceError,"disagree"): m.reference(blocks)

    def test_amplitudes_cannot_change_qualification_and_wrong_trigger_code_rejected(self):
        found,rows=fixture(); damaged=found[2:]
        data=np.zeros((found[-1]+12000,3)); data[damaged,1]=1
        expected={"observed_markers":61,"marker_samples":damaged.tolist(),"qualification":m.qualify(damaged,rows,reference())}
        a=m.match_qualified(data,rows,reference(),expected)
        data[:,2]=np.nan
        b=m.match_qualified(data,rows,reference(),expected)
        self.assertEqual(a[1:],b[1:])
        data[damaged[10],1]=2
        with self.assertRaises(s.SourceError): m.match_qualified(data,rows,reference(),expected)

    def test_changed_frozen_markers_or_qualification_rejected(self):
        found,rows=fixture(); damaged=found[2:]
        data=np.zeros((found[-1]+12000,2)); data[damaged,1]=1
        expected={"observed_markers":61,"marker_samples":damaged.tolist(),"qualification":m.qualify(damaged,rows,reference())}
        for change in ("marker_samples","qualification"):
            broken=copy.deepcopy(expected)
            if change=="marker_samples": broken[change][5]+=1
            else: broken[change]["missing_sync_indices"]=[1,2]
            with self.assertRaises(s.SourceError): m.match_qualified(data,rows,reference(),broken)

    def test_complete_record_matches_original_reader(self):
        found,rows=fixture(); data=np.zeros((found[-1]+12000,2)); data[found,1]=1
        original,a=s.align_triggers(data,rows)
        qualified=m.qualify(found,rows,reference())
        np.testing.assert_array_equal(original,found[qualified["mapped_row_indices"]])
        self.assertEqual(a["clock_scale"],qualified["clock_scale"])
        self.assertEqual(a["software_timestamp_offset_ms"],qualified["software_timestamp_offset_ms"])

    def test_source_injection_checks_cover_24_recoveries_and_480_refusals(self):
        blocks=[]
        for i in range(4):
            f,r=fixture(-.050-i*.0002); blocks.append({"block":i,"markers":f,"mapping":r})
        checks=m.corruption_checks(blocks)
        self.assertEqual(checks["positive_cases"],24)
        self.assertEqual(checks["negative_cases"],480)
        self.assertTrue(checks["reference_excludes_tested_block"])

    def test_extraction_preserves_labels_epochs_QC_and_coefficients_after_sync_loss(self):
        # Tiny source archive + deterministic numeric blocks exercises both complete
        # extractors. Gzip/CSV parsing is independently covered by frozen v1 tests.
        found,rows=fixture(); n=found[-1]+12000
        data=np.zeros((n,11)); data[:,0]=np.arange(n); data[found,1]=1
        t=np.arange(200)/1000
        wave=np.sin(2*np.pi*40*t)+.5*np.sin(2*np.pi*35*t)
        data[:,2:]=np.resize(wave,n)[:,None]*np.arange(1,10)[None,:]
        damage=[False]
        def read_block(stream,destination):
            block=int(stream.read())
            data[found[:2],1]=0 if damage[0] and block==3 else 1
            data.astype('<f8',copy=False).tofile(destination)
            return {"samples":n,"sha256":s.sha256(destination),"channels":list(s.ROI)}
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); archive=root/'S3.tar'
            lines=['Block,Trigger,Time,Condition,Level,TargetSide']
            with tarfile.open(archive,'w') as tf:
                for block in range(1,6):
                    member=tarfile.TarInfo(f'S3/20160303_{1200+block}.csv.gz'); member.size=1
                    tf.addfile(member,io.BytesIO(str(block).encode()))
                    for i,row in enumerate(rows):
                        c=0 if i<3 else (i-3)//10+1
                        level=0 if i<3 else ((i-3)%10)//2+1
                        lines.append(f'{block},{len(lines)},{row["log_time_seconds"]},{c},{level},0')
                payload=('\n'.join(lines)+'\n').encode()
                member=tarfile.TarInfo('S3/S3triggertimes.csv'); member.size=len(payload)
                tf.addfile(member,io.BytesIO(payload))
            meta=s.metadata(archive,'S3'); mapping=[r for r in meta['trials'] if r['block']==3]
            q={'participant':'S3','block':3,'trial_table_sha256':meta['trial_table_sha256'],
               'observed_markers':61,'marker_samples':found[2:].tolist(),'reference':reference(),
               'qualification':m.qualify(found[2:],mapping,reference())}
            record={'name':'S3.tar','bytes':archive.stat().st_size,'hashes':{'sha256':s.sha256(archive)}}
            with patch.object(s,'read_block',side_effect=read_block),patch.object(s,'record',return_value=record):
                a=old.analyze_person(archive,'S3',root/'old')
                damage[0]=True
                b=revised.analyze_person(archive,'S3',root/'new',q)
            self.assertEqual(a['trials'],b['trials'])
            self.assertEqual(a['measurements'],b['measurements'])
            self.assertEqual(b['blocks'][2]['triggers'],61)
            with np.load(root/'old/S3_coefficients.npz') as x,np.load(root/'new/S3_coefficients.npz') as y:
                np.testing.assert_array_equal(x['coefficients'],y['coefficients'])


if __name__ == '__main__':
    unittest.main()
