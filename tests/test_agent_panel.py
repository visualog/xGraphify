from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'integration'))
import agent_panel

NOW = 1793946500
IDS = ('00000000-0000-7000-8000-000000000001', '00000000-0000-7000-8000-000000000002')


def sample(index=0, status='active', turn_status='inProgress', flags=()):
    tid = IDS[index]
    return {'project': ('DigitalPage', 'clone')[index],
            'chat': {'id': tid, 'hostId': 'local', 'kind': 'codex', 'title': 'Fixture',
                     'summary': 'not saved'},
            'poll': {'thread': {'id': tid, 'hostId': 'local',
                                'status': {'type': status, 'activeFlags': list(flags)}},
                     'latestTurn': {'id': 'turn', 'status': turn_status,
                                    'startedAt': NOW - 45, 'completedAt': NOW - 4},
                     'latestToolMarker': {'turnId': 'old-turn', 'type': 'commandExecution'},
                     'latestCommentary': 'not saved'}}


def payload(*rows, at=NOW):
    return {'observed_at': datetime.fromtimestamp(at, timezone.utc).isoformat(), 'observations': rows}


class AgentPanelTest(unittest.TestCase):
    def test_current_last_and_stale(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'turns.json'
            agent_panel.write(path, payload(sample(), sample(1, 'idle', 'completed')), NOW)
            self.assertNotIn('not saved', path.read_text())
            result = agent_panel.read(path, NOW)
            self.assertEqual([r['phase'] for r in result['rows']], ['running', 'completed'])
            self.assertEqual([r['href'] for r in result['rows']], ['codex://threads/'+tid for tid in IDS])
            self.assertIsNone(result['rows'][0]['activity'])
            stale = agent_panel.read(path, NOW + agent_panel.TTL + 1)
            self.assertFalse(stale['fresh'])
            self.assertEqual([r['phase'] for r in stale['rows']], ['unknown', 'completed'])

    def test_waiting_and_inconsistent_observations(self):
        raw = payload(sample(flags=['waitingOnApproval']), sample(1, 'active', 'completed'))
        rows = agent_panel.from_polls(raw, NOW)['rows']
        self.assertEqual([r['phase'] for r in rows], ['waiting', 'unknown'])

    def test_invalid_and_old_write_preserve_snapshot(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'turns.json'
            agent_panel.write(path, payload(sample()), NOW)
            saved = path.read_bytes()
            bad = sample()
            bad['chat']['id'] = 'javascript:alert(1)'
            for raw in [payload(bad), payload(), payload(sample(), at=NOW - 1)]:
                with self.assertRaises(ValueError):
                    agent_panel.write(path, raw, NOW)
                self.assertEqual(path.read_bytes(), saved)
            path.write_text(json.dumps({'source': 'invalid'}))
            self.assertEqual(agent_panel.read(path, NOW)['rows'], [])


    def test_merge_completes_same_chat_and_missing_row_keeps_original_expiry(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'turns.json'
            agent_panel.write(path, payload(sample(), sample(1)), NOW)
            done = sample(0, 'idle', 'completed')
            done['poll']['latestTurn']['completedAt'] = NOW + 40
            agent_panel.write(path, payload(done, at=NOW + 40), NOW + 40, merge=True)
            live = agent_panel.read(path, NOW + 41)
            self.assertEqual([(r['thread_id'], r['phase']) for r in live['rows']],
                             [(IDS[0], 'completed'), (IDS[1], 'running')])
            stale = agent_panel.read(path, NOW + agent_panel.TTL + 1)
            self.assertTrue(stale['fresh'])
            self.assertEqual([(r['phase'], r['fresh']) for r in stale['rows']],
                             [('completed', True), ('unknown', False)])

    def test_excluded_collector_is_never_published(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'turns.json'
            with self.assertRaises(ValueError):
                agent_panel.write(path, payload(sample()), NOW, merge=True, exclude=[IDS[0]])
            self.assertFalse(path.exists())


    def test_native_launcher_accepts_only_the_observed_chat(self):
        from unittest.mock import Mock
        from serve_graph import open_codex_chat
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'turns.json'
            agent_panel.write(path, payload(sample()), NOW)
            runner = Mock()
            self.assertFalse(open_codex_chat(IDS[1], path, runner=runner))
            self.assertFalse(open_codex_chat('https://example.org', path, runner=runner))
            runner.assert_not_called()
            self.assertTrue(open_codex_chat(IDS[0], path, runner=runner))
            self.assertEqual(runner.call_args.args[0],
                             ['/usr/bin/open', '-b', 'com.openai.codex', 'codex://threads/'+IDS[0]])
