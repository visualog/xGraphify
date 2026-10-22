"""Receipt trust boundaries, canonical freshness, and non-promotion regressions."""
from pathlib import Path
import json
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'integration'))
import activity
import mcp_server


class ActivityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        (self.root/'runtime').mkdir()
        (self.root/'graphify-out').mkdir()
        self.lesson = {'lesson_id':'lesson-one','status':'candidate','source_projects':['p'],
                       'applies_to':{'conditions':['exact revision only']},'does_not_apply_to':['other revisions'],
                       'verification':{'result':'partial'},'body':{'resolution':'check source SHA'}}
        self.file = self.root/'canonical.md'
        self.file.write_text('```json\n'+json.dumps(self.lesson)+'\n```')
        self.sha = activity.digest(self.file.read_bytes())
        (self.root/'runtime/observed-sources.json').write_text(json.dumps({'lessons':{'lesson-one':{'absolute_path':str(self.file),'sha256':self.sha,'status':'candidate'}}}))
        (self.root/'graphify-out/graph.json').write_text(json.dumps({'nodes':[{'id':'native-lesson','lesson_id':'lesson-one','status':'candidate','source_sha256':self.sha}],'links':[]}))

    def review(self, channel='mcp'):
        result = activity.canonical(self.root, 'lesson-one', self.sha)
        return activity.observe(self.root,'review_learning',{},result,channel=channel)

    def attestation(self):
        event = self.review()
        folder = self.root/'runtime/reuse-evidence';folder.mkdir()
        artifact=folder/'check.json';artifact.write_text('{"applied":"source SHA gate","passed":true}')
        return {'lesson_id':'lesson-one','expected_sha256':self.sha,'review_event_id':event['event_id'],
                'applicability_checked':True,'exclusions_checked':True,'adopted':True,
                'artifact':'runtime/reuse-evidence/check.json','artifact_sha256':activity.digest(artifact.read_bytes()),
                'action':'Applied canonical freshness guard to this isolated test artifact.'}

    def test_no_query_body_secrets_or_exception_text_in_receipts(self):
        activity.observe(self.root,'search_documents',{'query':'PRIVATE_QUERY'}, {'results':[{'lesson_id':'lesson-one','status':'candidate','snippet':'SECRET_BODY'}]})
        activity.observe(self.root,'record_learning',{'lesson':{'body':'SECRET_LESSON'}},error=ValueError('SECRET_ERROR SHA mismatch'))
        raw=(self.root/'runtime/activity.json').read_text()
        for value in ('PRIVATE_QUERY','SECRET_BODY','SECRET_LESSON','SECRET_ERROR'):
            self.assertNotIn(value,raw)
        self.assertIn('SHA_MISMATCH',raw)

    def test_empty_denied_pending_index_and_duplicate_are_not_new_success_nodes(self):
        empty=activity.observe(self.root,'search_documents',{}, {'results':[]})
        denied=activity.observe(self.root,'record_learning',{},error=ValueError('authorization'))
        pending=activity.observe(self.root,'record_learning',{'lesson':{'source_projects':['p']}}, {'lesson_id':'not-indexed','status':'candidate','indexed':False})
        self.assertEqual([empty['result'],denied['result'],pending['result']],['empty','rejected','pending-index'])
        self.assertFalse(denied['refs'])
        self.assertFalse(any(e['mapped'] for e in activity.view(self.root)['events']))

    def test_receipt_deduplication_collision_and_bounded_cursor(self):
        a=activity.observe(self.root,'search_documents',{}, {'results':[]},call_id='same')
        b=activity.observe(self.root,'search_documents',{}, {'results':[]},call_id='same')
        self.assertEqual(a['event_id'],b['event_id'])
        with self.assertRaisesRegex(ValueError,'collision'):
            activity.observe(self.root,'search_documents',{}, {'results':[{}]},call_id='same')
        with patch.object(activity,'MAX_EVENTS',3):
            for i in range(5):activity.observe(self.root,'search_documents',{}, {'results':[]})
        v=activity.view(self.root,after=4)
        self.assertEqual([e['seq'] for e in v['events']],[5,6])
        self.assertEqual(len(activity.read(self.root)['events']),3)

    def test_search_and_canonical_check_do_not_attest_adoption(self):
        activity.observe(self.root,'search_documents',{}, {'results':[{'lesson_id':'lesson-one','sha256':self.sha,'status':'candidate'}]})
        self.review()
        events=activity.view(self.root)['events']
        self.assertTrue(all(not e['semantic_adoption'] for e in events))
        self.assertEqual(events[0]['node_ids'],['native-lesson'])
        self.assertEqual(self.lesson['status'],'candidate')

    def test_explicit_reuse_requires_conditions_fresh_canonical_and_artifact(self):
        args=self.attestation()
        for values in ({**args,'adopted':False},{**args,'review_event_id':'wrong'},
                       {**args,'artifact':'../outside'}, {**args,'artifact_sha256':'0'*64}):
            with self.assertRaises(ValueError):activity.acknowledge(self.root,values)
        result=activity.acknowledge(self.root,args)
        event=activity.observe(self.root,'acknowledge_reuse',args,result)
        self.assertEqual(event['result'],'attested')
        self.assertEqual(result['status'],'candidate')
        self.assertFalse(result['promoted'])
        self.assertEqual(json.loads(self.file.read_text().split('```json\n')[1].split('\n```')[0])['status'],'candidate')
        self.file.write_text(self.file.read_text()+'\nchanged')
        with self.assertRaisesRegex(ValueError,'SHA mismatch'):activity.acknowledge(self.root,args)

    def test_other_channel_and_symlink_artifact_are_rejected(self):
        args=self.attestation()
        with self.assertRaisesRegex(ValueError,'same channel'):activity.acknowledge(self.root,args,channel='observed-app')
        artifact=self.root/args['artifact'];artifact.unlink();artifact.symlink_to(self.file)
        with self.assertRaisesRegex(ValueError,'symlink'):activity.acknowledge(self.root,args)

    def test_actual_mcp_wrapper_logs_success_and_rejection_without_inventing_record(self):
        with patch.object(mcp_server.backend,'call',return_value={'results':[]}):
            out=mcp_server.call(self.root,'search_documents',{'query':'absent'})
        self.assertEqual(out['_activity']['result'],'empty')
        with patch.object(mcp_server.backend,'call',side_effect=ValueError('explicit project authorization')):
            with self.assertRaises(ValueError):mcp_server.call(self.root,'record_learning',{'lesson':{}})
        self.assertEqual(activity.read(self.root)['events'][-1]['code'],'AUTHORIZATION_REQUIRED')
        self.assertFalse(activity.read(self.root)['events'][-1]['refs'])

    def test_activity_runtime_symlinks_fail_closed(self):
        root=self.root/'linked';root.mkdir();(root/'runtime').symlink_to(self.root/'runtime')
        with self.assertRaisesRegex(ValueError,'symlink'):
            activity.observe(root,'search_documents',{}, {'results':[]})

    def test_stale_graph_lesson_is_not_highlighted_as_current_canonical(self):
        activity.observe(self.root,'search_documents',{}, {'results':[{'lesson_id':'lesson-one','sha256':'0'*64,'status':'candidate'}]})
        self.assertFalse(activity.view(self.root)['events'][0]['mapped'])

    def test_receipt_failure_after_success_does_not_report_tool_failure(self):
        with patch.object(mcp_server.backend,'call',return_value={'lesson_id':'saved','status':'candidate','indexed':True}), patch.object(activity,'observe',side_effect=OSError('disk full')):
            result=mcp_server.call(self.root,'record_learning',{'lesson':{}},{'project_id':'p','central_learning_authorized':True})
        self.assertEqual(result['lesson_id'],'saved')
        self.assertEqual(result['_activity_error'],'LOCAL_RECEIPT_UNAVAILABLE')


if __name__=='__main__':unittest.main()
