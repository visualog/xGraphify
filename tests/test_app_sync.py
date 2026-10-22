"""Metadata privacy, bounded coverage and stale-state regression contracts."""
from pathlib import Path
import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone, timedelta
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'integration'))
import sync_app_metadata as s
import workspace as w


class AppSync(unittest.TestCase):
    def raw(self):
        return {'source': 'codex-app-tools-poll', 'observed_at': w.stamp(), 'collection_mode': 'app-heartbeat',
            'observer_thread_id': 'tree-one', 'agent_scope_thread_id': 'tree-one', 'agents_source': 'collaboration-list_agents',
            'agents': [{'agent_name': '/root', 'agent_status': 'running', 'role': 'invented', 'summary': 'PRIVATE'}],
            'sessions': [{'thread_id': 'one', 'source_kind': 'codex', 'project_id': 'p', 'title': '<img inert>',
                'status': 'active', 'body': 'PRIVATE', 'agent_id': 'invented'},
                {'thread_id': 'two', 'source_kind': 'chatgpt', 'project_id': 'unregistered', 'status': 'notLoaded'}]}

    def test_minimal_metadata_keeps_unregistered_chat_but_no_fabricated_agent(self):
        value = s.normalize(self.raw(), [{'project_id': 'p'}])
        self.assertEqual(len(value['sessions']), 2)
        self.assertIsNone(value['sessions'][1]['project_id'])
        self.assertEqual(value['sessions'][1]['reported_status'], 'not_loaded')
        self.assertIsNone(value['sessions'][0]['agent_id'])
        self.assertIsNone(value['agents'][0]['role'])
        self.assertNotIn('PRIVATE', json.dumps(value))
        self.assertFalse(value['all_app_chats_covered'])
        self.assertFalse(value['all_app_agents_covered'])

    def test_scope_dedupe_status_diff_and_missing_is_not_completed(self):
        raw = self.raw();raw['sessions'].append(raw['sessions'][0])
        first = s.with_changes(s.normalize(raw, [{'project_id': 'p'}]))
        self.assertEqual(len(first['sessions']), 2)
        raw['observed_at'] = (datetime.now(timezone.utc)+timedelta(seconds=1)).isoformat()
        raw['sessions'] = [{**raw['sessions'][0], 'status': 'idle'}]
        second = s.with_changes(s.normalize(raw, [{'project_id': 'p'}]), first)
        self.assertEqual([(x['from'], x['to']) for x in second['changes']], [('running', 'idle')])
        self.assertEqual(len(s.with_changes(second, second)['changes']), 1)
        with self.assertRaises(ValueError):s.with_changes(first, second)

    def test_stale_sessions_and_real_agent_tree_become_unknown(self):
        raw = self.raw();raw['observed_at'] = (datetime.now(timezone.utc)-timedelta(seconds=421)).isoformat()
        snapshot = s.with_changes(s.normalize(raw, [{'project_id': 'p'}]))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp).resolve()/'snapshot.json';path.write_text(json.dumps(snapshot))
            value = w.read_snapshot(path, [{'project_id': 'p'}])
        self.assertFalse(value['fresh'])
        self.assertTrue(all(x['status'] == 'unknown' for x in value['sessions']+value['agents']))
        self.assertEqual(value['observed_at'], raw['observed_at'])

    def test_agent_source_and_scope_are_required(self):
        raw = self.raw();raw['agents_source'] = 'process-list'
        value = s.normalize(raw, [{'project_id': 'p'}])
        self.assertFalse(value['agents_source_connected']);self.assertEqual(value['agents'], [])
        raw = self.raw();raw['agent_scope_thread_id'] = ''
        self.assertFalse(s.normalize(raw, [{'project_id': 'p'}])['agents_source_connected'])

    def test_heartbeat_waking_itself_is_not_user_work_progress(self):
        raw = self.raw();raw['sessions'].append({'thread_id': 'tree-one', 'source_kind': 'codex', 'project_id': 'p', 'status': 'active'})
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp).resolve()/'snapshot.json';path.write_text(json.dumps(s.normalize(raw, [{'project_id': 'p'}])))
            value = w.read_snapshot(path, [{'project_id': 'p'}])
        self.assertEqual(value['sessions'][-1]['reported_status'], 'running')
        self.assertEqual(value['sessions'][-1]['status'], 'unknown')
        self.assertEqual(value['agents'][0]['status'], 'unknown')
        self.assertFalse(value['sessions'][0]['collector_self_observation'])
        before = s.normalize(raw, [{'project_id': 'p'}]);before['agents'][0]['reported_status'] = 'idle'
        self.assertEqual(s.with_changes(s.normalize(raw, [{'project_id': 'p'}]), before)['changes'], [])

    def test_unrelated_file_and_symlink_are_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve();(root/'input').mkdir()
            (root/'input/projects.json').write_text(json.dumps({'projects': [{'project_id': 'p', 'enabled': True}]}))
            target = root/'unrelated.json';target.write_text('{}')
            with self.assertRaises(ValueError):s.write_snapshot(self.raw(), root, target)
            link = root/'link.json';link.symlink_to(target)
            with self.assertRaises(ValueError):s.write_snapshot(self.raw(), root, link)
            self.assertEqual(target.read_text(), '{}')
            output = root/'new-snapshot.json'
            value = s.write_snapshot(self.raw(), root, output)
            self.assertEqual(json.loads(output.read_text()), value)


if __name__ == '__main__':unittest.main()
