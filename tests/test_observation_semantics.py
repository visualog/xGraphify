"""Regressions for observed-zero/unknown, source counts and minimal event intake."""
from pathlib import Path
import json
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'integration'))
import workspace as w
import observations as o

class Semantics(unittest.TestCase):
 def project(self, sessions, fresh=True):
  with tempfile.TemporaryDirectory() as folder:
   root=Path(folder).resolve();(root/'graphify-out').mkdir()
   nodes=[{'id':str(n),'kind':'document','project_id':'p'} for n in range(4)]
   nodes += [{'id':'l'+str(n),'kind':'lesson','lesson_id':'lesson-one','source_projects':['p']} for n in range(2)]
   (root/'graphify-out/graph.json').write_text(json.dumps({'nodes':nodes}))
   snapshot={'sessions':sessions,'connected':True,'fresh':fresh,'observed_at':w.stamp()}
   docs=[{'project_id':'p','relative_path':p} for p in ['README.md','README.md','docs/a.md']]
   with patch.object(w.backend,'registry',return_value=[{'project_id':'p','label':'P'},{'project_id':'q','label':'Q'}]),patch.object(w.backend,'sources',return_value={'documents':docs}),patch.object(w.activity,'view',return_value={'events':[],'producers':[]}),patch.object(w,'read_snapshot',return_value=snapshot):
    return w.projection(root)
 def test_unique_sources_are_not_graph_sections_or_duplicate_lessons(self):
  data=self.project([]);p=data['projects'][0]
  self.assertEqual((p['documents'],p['document_nodes'],p['lessons']),(2,4,1))
  self.assertEqual(data['knowledge_counts']['documents'],2)
 def test_missing_expired_partial_and_observed_zero_are_distinct(self):
  p=self.project([])['projects'][0];self.assertIsNone(p['running_sessions']);self.assertEqual(p['session_coverage'],'not-in-page')
  idle={'project_id':'p','status':'idle'}
  p=self.project([idle])['projects'][0];self.assertEqual(p['running_sessions'],0);self.assertTrue(p['session_counts_exact_within_observed_subset'])
  p=self.project([idle],False)['projects'][0];self.assertIsNone(p['running_sessions']);self.assertEqual(p['session_coverage'],'expired')
  self.assertEqual(p['status'],'unknown')
  p=self.project([],False)['projects'][0];self.assertEqual(p['session_coverage'],'not-in-page')
  p=self.project([{'project_id':'p','status':'running'},{'project_id':'p','status':'unknown'}])['projects'][0]
  self.assertEqual(p['status'],'running');self.assertIsNone(p['waiting_sessions']);self.assertEqual(p['session_coverage'],'partial-status')
 def test_receipts_never_invent_chat_turn_agent_or_preserve_raw_content(self):
  raw={'event_id':'receipt-1','project_id':'p','call_id':'call-1','at':w.stamp(),'stage':'source','result':'success','pid':123,'agent_id':'fake','summary':'PRIVATE','output':'PRIVATE','refs':[{'relative_path':'README.md','sha256':'a'*64},{'relative_path':'.env'}]}
  v=o.normalize(raw,channel='mcp',projects={'p'},sources={('p','README.md')})
  self.assertIsNone(v['thread_id']);self.assertIsNone(v['task_id']);self.assertIsNone(v['agent_id'])
  self.assertNotIn('PRIVATE',json.dumps(v));self.assertNotIn('.env',json.dumps(v));self.assertEqual(v['observation_level'],'read-integrity')
  self.assertEqual(v['references'][0]['relative_path'],'README.md')
 def test_external_failure_and_manual_input_cannot_claim_automatic_adoption(self):
  raw={'event_id':'e','project_id':'p','at':w.stamp(),'stage':'external-read','result':'failed','thread_id':'t','task_id':'turn-1','agent_id':'a','role':'reviewer','role_source':'explicit-assignment','source':'mcp','refs':[{'url':'https://example.com/doc?token=SECRET#fragment'},{'url':'https://user:pass@example.com/x'}]}
  v=o.normalize(raw,channel='operator-import',projects={'p'})
  self.assertEqual(v['state'],'error');self.assertEqual(v['observation_level'],'failed');self.assertFalse(v['transport_connected']);self.assertEqual(v['source_mode'],'manual-unverified')
  self.assertEqual(v['references'],[{'url':'https://example.com/doc'}]);self.assertEqual(v['role'],'reviewer')
  self.assertNotIn('SECRET',json.dumps(v));self.assertNotIn('pass@',json.dumps(v))
 def test_receiver_deduplicates_with_bounded_retention_and_identity_collision(self):
  r=o.Receiver({'p'},limit=2)
  raw={'event_id':'a','project_id':'p','at':w.stamp(),'stage':'test-run','result':'success'}
  self.assertTrue(r.receive(raw,channel='replay'));self.assertFalse(r.receive(raw,channel='replay'))
  with self.assertRaises(ValueError):r.receive({**raw,'result':'failed'},channel='replay')
  for n in ['b','c']:r.receive({**raw,'event_id':n},channel='replay')
  self.assertEqual([x['event_id'] for x in r.rows.values()],['b','c'])
  self.assertTrue(all(not x['transport_connected'] for x in r.rows.values()))

if __name__=='__main__':unittest.main()
