"""Start/completion correlation, process leases and readonly mirroring."""
from pathlib import Path
from datetime import datetime, timezone, timedelta
import hashlib
import json
import sys
import tempfile
import unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'integration'))
import activity,live_preview,mcp_server

class LiveActivityTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name).resolve()
  (self.root/'runtime').mkdir();(self.root/'graphify-out').mkdir()
  (self.root/'graphify-out/graph.json').write_text('{"nodes":[],"links":[]}')
 def test_start_completion_share_call_and_duration_without_implying_adoption(self):
  with activity.Session(self.root,{'project_id':'p'}) as session:
   with patch.object(mcp_server,'SESSION',session),patch.object(mcp_server.backend,'call',return_value={'results':[]}):
    result=mcp_server.call(self.root,'search_documents',{'query':'NOT_LOGGED'},{'project_id':'p'})
   events=activity.read(self.root)['events']
   self.assertEqual([e['phase'] for e in events],['start','complete']);self.assertEqual(events[0]['call_id'],events[1]['call_id'])
   self.assertEqual(events[1]['instance_id'],session.instance_id);self.assertEqual(events[1]['result'],'empty')
   self.assertGreaterEqual(events[1]['elapsed_ms'],0);self.assertFalse(any(e['semantic_adoption'] for e in events))
   self.assertNotIn('NOT_LOGGED',(self.root/'runtime/activity.json').read_text())
   self.assertEqual(result['_activity']['event_id'],events[1]['event_id']);self.assertEqual(activity.producers(self.root)[0]['state'],'idle')
  self.assertFalse(activity.producers(self.root))
 def test_rejection_completes_started_call_with_failure(self):
  with patch.object(mcp_server.backend,'call',side_effect=ValueError('SECRET SHA mismatch')):
   with self.assertRaises(ValueError):mcp_server.call(self.root,'open_source',{'project':'p','relative_path':'README.md'})
  events=activity.read(self.root)['events'];self.assertEqual(len(events),2);self.assertEqual(events[0]['call_id'],events[1]['call_id'])
  self.assertEqual(events[1]['result'],'rejected');self.assertEqual(events[1]['code'],'SHA_MISMATCH');self.assertFalse(events[1]['refs'])
  self.assertNotIn('SECRET',(self.root/'runtime/activity.json').read_text())
 def test_unavailable_lease_does_not_prevent_actual_tool_results(self):
  with patch.object(activity.Session,'publish',side_effect=OSError('lease unavailable')):
   with activity.Session(self.root,{'project_id':'p'}) as session:
    with patch.object(mcp_server,'SESSION',session),patch.object(mcp_server.backend,'call',return_value={'results':[]}):
     result=mcp_server.call(self.root,'search_documents',{'query':'token'},{'project_id':'p'})
    self.assertEqual(result['results'],[]);self.assertEqual(result['_activity']['result'],'empty')
    self.assertFalse(activity.producers(self.root))
 def test_expired_producer_is_not_shown_as_connected(self):
  with activity.Session(self.root,{'project_id':'p'}) as session:
   path=self.root/'runtime/activity-producers'/f'{session.instance_id}.json';row=json.loads(path.read_text())
   self.assertEqual(len(activity.producers(self.root)),1);row['last_seen']=(datetime.now(timezone.utc)-timedelta(seconds=21)).isoformat()
   path.write_text(json.dumps(row));self.assertFalse(activity.producers(self.root))
 def test_source_mirror_changes_are_copied_automatically_and_never_written_back(self):
  source,dest=self.root/'source',self.root/'cache'
  for rel in live_preview.DISPLAY_FILES:
   path=source/rel;path.parent.mkdir(parents=True,exist_ok=True);path.write_text('{}')
  (source/'runtime/writer.lock').touch()
  def hashes():return {str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in source.rglob('*') if p.is_file()}
  before=hashes();mirror=live_preview.Mirror(source,dest)
  with patch.object(live_preview.builder,'export_html') as export:
   self.assertTrue(mirror.refresh());self.assertFalse(mirror.refresh());self.assertEqual(export.call_count,1);self.assertEqual(before,hashes())
   (source/'graphify-out/graph.json').write_text('{"new":true}');changed=hashes();self.assertTrue(mirror.refresh())
   self.assertEqual((dest/'graphify-out/graph.json').read_text(),'{"new":true}');self.assertEqual(changed,hashes())
  self.assertFalse((dest/'canonical.md').exists());self.assertFalse((dest/'.codex/config.toml').exists())
 def test_mirror_rejects_source_destination_overlap_and_symlink(self):
  with self.assertRaises(ValueError):live_preview.Mirror(self.root,self.root/'inside')
  target=self.root/'linked';target.symlink_to(self.root,target_is_directory=True)
  with self.assertRaises(ValueError):live_preview.Mirror(target,self.root/'cache')
if __name__=='__main__':unittest.main()
