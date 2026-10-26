"""Evidence bounds: partial reports, observer exclusion, expiry and scoped calls."""
from pathlib import Path
import sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'integration'))
import project_activity as a

class ProjectActivity(unittest.TestCase):
 def snapshot(self,rows,**kw):
  return dict(connected=True,fresh=True,observed_at='2026-10-23T04:00:00Z',ttl_seconds=420,sessions=rows,**kw)
 def row(self,id,status,**kw):return dict(project_id='p',thread_id=id,status=status,title=id,**kw)
 def test_observer_is_excluded_without_hiding_other_project_work(self):
  s=self.snapshot([self.row('observer','unknown',collector_self_observation=True),self.row('other','running'),self.row('unseen','unknown')])
  p=a.summarize('p',s,[],1792728001)
  self.assertEqual((p['status'],p['running_chats'],p['waiting_chats']),('running',1,0))
  self.assertFalse(p['counts_exact']);self.assertEqual(p['unknown_chats'],1)
  self.assertEqual([x['thread_id'] for x in p['tasks']],['other'])
 def test_unknown_is_not_observed_zero_and_expiry_does_not_extend_on_serve(self):
  s=self.snapshot([self.row('idle','idle')]);t=1792728001
  p=a.summarize('p',s,[],t);self.assertEqual(p['running_chats'],0);self.assertTrue(p['counts_exact'])
  p=a.summarize('q',s,[],t);self.assertIsNone(p['running_chats']);self.assertEqual(p['coverage'],'not-in-page')
  p=a.summarize('p',s,[],t+421);self.assertIsNone(p['running_chats']);self.assertEqual(p['status'],'unknown')
 def test_error_and_replay_do_not_make_whole_project_fail_or_run(self):
  s=self.snapshot([self.row('idle','idle')]);call=dict(project_id='p',source_channel='mcp',status='error',title='source',observed_at=s['observed_at'])
  p=a.summarize('p',s,[call],1792728001);self.assertEqual(p['status'],'idle');self.assertEqual(p['scoped_issues'],1)
  p=a.summarize('p',s,[{**call,'status':'running','historical':True}],1792728001);self.assertEqual(p['status'],'idle')
 def test_tool_start_and_agent_identity_are_separate_observations(self):
  s=self.snapshot([self.row('known','idle')],agents=[dict(thread_id='known',agent_id='/root',collector_self_observation=True),dict(thread_id='known',agent_id='/root/probe'),dict(thread_id='other-tree',agent_id='not-in-scope')])
  call=dict(project_id='p',source_channel='mcp',status='running',title='원문 SHA 확인',observed_at=s['observed_at'])
  p=a.summarize('p',s,[call],1792728001);self.assertEqual(p['source'],'mcp');self.assertEqual(p['agent_ids'],['/root/probe']);self.assertEqual(p['running_chats'],0)

if __name__=='__main__':unittest.main()
