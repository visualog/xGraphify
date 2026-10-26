"""State and safety contracts, independent of real conversations or projects."""
from pathlib import Path
from datetime import datetime, timezone, timedelta
import json
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'integration'))
import workspace as w
import native_builder as builder


class Workspace(unittest.TestCase):
 def test_snapshot_ttl_unknown_role_and_no_chat_body_or_fake_agent(self):
  raw={'source':'codex-app-list_threads','observed_at':w.stamp(),'sessions':[
   {'thread_id':'one','project_id':'p','title':'<script>inert</script>','status':'active','summary':'PRIVATE','agent_id':'invented','role':'invented'},
   {'thread_id':'two','project_id':'p','status':'waitingForInput'},
   {'thread_id':'one','project_id':'p','status':'idle'},
   {'thread_id':'no','project_id':'other','status':'active'}]}
  clean=w.normalize_snapshot(raw,[{'project_id':'p'}]);self.assertEqual(len(clean['sessions']),2)
  self.assertIsNone(clean['sessions'][0]['agent_id']);self.assertIsNone(clean['sessions'][0]['role']);self.assertNotIn('PRIVATE',json.dumps(clean))
  self.assertEqual(clean['sessions'][1]['reported_status'],'waiting')
  with tempfile.TemporaryDirectory() as temp:
   path=Path(temp).resolve()/'snapshot.json';raw['observed_at']=(datetime.now(timezone.utc)-timedelta(seconds=121)).isoformat();path.write_text(json.dumps(raw))
   read=w.read_snapshot(path,[{'project_id':'p'}]);self.assertFalse(read['fresh']);self.assertTrue(all(s['status']=='unknown' for s in read['sessions']))
  raw['observed_at']=(datetime.now(timezone.utc)+timedelta(hours=1)).isoformat()
  with self.assertRaises(ValueError):w.normalize_snapshot(raw,[{'project_id':'p'}])
 def test_duplicate_out_of_order_and_expiry_never_complete_active_chat(self):
  base={'at':w.stamp(),'channel':'mcp','stage':'source','tool':'open_source','project_id':'p','instance_id':'i','refs':[]}
  done={**base,'seq':2,'event_id':'d','call_id':'c','phase':'complete','result':'success'}
  start={**base,'seq':3,'event_id':'s','call_id':'c','phase':'start','result':'running'}
  self.assertEqual(w.fold_calls([done,start,done],[])[0]['status'],'completed')
  start={**start,'call_id':'live'};lease={'instance_id':'i','state':'running','tool':'open_source','last_seen':w.stamp()}
  self.assertEqual(w.fold_calls([start],[lease])[0]['status'],'running')
  self.assertEqual(w.fold_calls([start],[])[0]['status'],'unknown')
  replay={**start,'event_id':'r','channel':'replay'}
  self.assertEqual(w.fold_calls([replay],[lease])[0]['status'],'unknown')
  failure={**done,'result':'rejected'};self.assertEqual(w.fold_calls([failure],[])[0]['status'],'error')
 def test_safe_files_and_urls(self):
  for path in ['../README.md','/tmp/a','a\\b','.env','.git/config','node_modules/a','a/private.key','credentials.json','secret-file','a/.codex/config.toml']:
   self.assertFalse(w.safe_relative(path),path)
  self.assertTrue(w.safe_relative('docs/가이드.md'))
  self.assertIsNone(w.safe_url('javascript:alert(1)'));self.assertIsNone(w.safe_url('https://user:password@example.com/path'))
  self.assertEqual(w.safe_url('https://example.com/docs?q=secret#token'),'https://example.com/docs')
  self.assertIsNone(w.safe_url('https://example.com/token/abc'))
 def test_file_metadata_is_not_content_index_or_agent_attribution(self):
  with tempfile.TemporaryDirectory() as temp:
   root=Path(temp).resolve();project=root/'project';project.mkdir()
   subprocess.run(['git','init',str(project)],capture_output=True,check=True)
   (project/'README.md').write_text('original');(project/'.env').write_text('PRIVATE');(project/'linked.md').symlink_to(project/'README.md')
   subprocess.run(['git','-C',str(project),'add','.'],check=True,capture_output=True)
   (project/'README.md').write_text('changed')
   builder.write_json(root/'input/projects.json',{'projects':[{'project_id':'p','enabled':True,'canonical_root':str(project)}]})
   builder.write_json(root/'input/source-registry.json',{'documents':[{'project_id':'p','relative_path':'README.md','sha256':'a'*64}]})
   result=w.file_list(root,'p');self.assertEqual([x['name'] for x in result['entries']],['README.md'])
   row=result['entries'][0];self.assertTrue(row['indexed']);self.assertTrue(row['git_changed']);self.assertIsNone(row['agent_attribution']);self.assertNotIn('content',row)
   with self.assertRaises(ValueError):w.file_list(root,'p','../')
 def test_projection_keeps_multiple_sessions_and_mcp_processes_separate(self):
  with tempfile.TemporaryDirectory() as temp:
   root=Path(temp).resolve();builder.write_json(root/'graphify-out/graph.json',{'nodes':[],'links':[]})
   snap=root/'snapshot.json';snap.write_text(json.dumps({'source':'codex-app-list_threads','observed_at':w.stamp(),'sessions':[{'thread_id':'a','project_id':'p','status':'active'},{'thread_id':'b','project_id':'p','status':'waitingForInput'}]}))
   with patch.object(w.backend,'sources',return_value={'documents':[]}),patch.object(w.backend,'registry',return_value=[{'project_id':'p','label':'Project'}]),patch.object(w.activity,'view',return_value={'events':[],'producers':[{'project_id':'p','instance_id':'i','last_seen':w.stamp()}]}):
    result=w.projection(root,snap)
   p=result['projects'][0];self.assertEqual(p['running_sessions'],1);self.assertEqual(p['waiting_sessions'],1);self.assertEqual(p['mcp_processes'],1);self.assertIsNone(p['agent_count']);self.assertEqual(result['agents'],[])
 def test_non_git_root_falls_back_only_to_existing_allowlist(self):
  with tempfile.TemporaryDirectory() as temp:
   root=Path(temp).resolve();project=root/'notes';project.mkdir()
   (project/'README.md').write_text('allowed');(project/'private-notes.md').write_text('not allowlisted')
   builder.write_json(root/'input/projects.json',{'projects':[{'project_id':'p','enabled':True,'canonical_root':str(project)}]})
   builder.write_json(root/'input/source-registry.json',{'documents':[{'project_id':'p','relative_path':'README.md','sha256':'a'*64}]})
   result=w.file_list(root,'p');self.assertFalse(result['git_metadata_available']);self.assertEqual([x['name'] for x in result['entries']],['README.md'])
   self.assertNotIn('private-notes',json.dumps(result));self.assertNotIn('allowed',json.dumps(result));self.assertIsNone(result['entries'][0]['agent_attribution'])
 def test_buffer_queue_retention_and_snapshot_is_not_a_live_collector(self):
  script=r'''
const assert=require('node:assert/strict');const {EventBuffer,EffectQueue}=require(process.argv[1]);
const b=new EventBuffer(5),event=n=>({event_id:'e'+n,seq:n,project_id:n%2?'a':'b',channel:'mcp'});
assert.equal(b.ingest({stream_id:'s',last_seq:2,events:[event(2),event(1)]}).history,true);
let v=b.ingest({stream_id:'s',last_seq:6,events:[event(6),event(3),event(4),event(5),event(3)]});assert.deepEqual(v.fresh.map(e=>e.seq),[3,4,5,6]);assert.equal(b.rows.size,5);
assert.deepEqual(b.timeline('a').map(e=>e.seq),[5,3]);
assert.equal(b.ingest({stream_id:'s',last_seq:10,truncated_before:9,events:[event(10)]}).gaps,1);
assert.equal(b.ingest({stream_id:'new',last_seq:1,events:[event(1)]}).reset,true);assert.equal(b.last,1);
const q=new EffectQueue(2);q.add([1,2,3,4]);assert.equal(q.next(),1);assert.equal(q.aggregated,2);assert.equal(q.items.length,1);
'''
  done=subprocess.run(['node','-e',script,str(ROOT/'integration/workspace_state.js')],capture_output=True,text=True)
  self.assertEqual(done.returncode,0,done.stderr)
 def test_dom_uses_text_and_has_accessible_project_first_controls(self):
  html=(ROOT/'integration/workspace.html').read_text();js=(ROOT/'integration/workspace_ui.js').read_text()
  self.assertIn('lang="ko"',html);self.assertIn('id="projects"',html);self.assertIn('id="motion"',html)
  self.assertNotIn('innerHTML',js);self.assertNotIn('location.reload',js);self.assertNotIn('getApp(',js)
  self.assertIn('역할 미지정',js);self.assertIn('id="connection-details"',html)
 def test_dom_interaction_and_large_burst_contracts_without_claiming_rendering(self):
  done=subprocess.run(['node',str(ROOT/'tests/workspace_ui_contract.cjs')],capture_output=True,text=True,timeout=10)
  self.assertEqual(done.returncode,0,done.stderr)
  self.assertIn('NOT browser rendering',done.stdout)

if __name__=='__main__':unittest.main()
