"""A configured heartbeat is not evidence of a run or of project progress."""
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'integration'))
import supervision


class Supervision(unittest.TestCase):
    def test_settings_run_and_work_are_independent(self):
        now = datetime(2026, 11, 4, 3, tzinfo=timezone.utc)
        with tempfile.TemporaryDirectory() as folder:
            config, proof = (Path(folder) / name for name in ('automation.toml', 'receipt.json'))
            config.write_text('id="director"\nkind="heartbeat"\nstatus="ACTIVE"\n'
                              'target_thread_id="supervisor"\nrrule="FREQ=MINUTELY;INTERVAL=30"\n'
                              'prompt="PRIVATE PROMPT"\n')
            get = lambda: supervision.projection('p', config, proof, now=now)
            row = get()
            self.assertEqual((row['configuration'], row['schedule_minutes']), ('active', 30))
            self.assertEqual(row['receipt_state'], 'missing')
            self.assertIsNone(row['last_run'])
            self.assertIsNone(row['last_work'])
            self.assertNotIn('PRIVATE', json.dumps(row))
            receipt = {'schema_version': 1, 'project_id': 'p', 'automation_id': 'director',
                       'supervisor_thread_id': 'supervisor', 'run_id': 'turn-1',
                       'started_at': '2026-11-04T02:40:00Z', 'observed_at': '2026-11-04T02:45:00Z',
                       'decision': 'no_change', 'body': 'PRIVATE BODY'}
            proof.write_text(json.dumps(receipt))
            row = get()
            self.assertEqual(row['last_run']['decision'], 'no_change')
            self.assertIsNone(row['last_work'])
            receipt['last_work'] = {'verified_at': '2026-11-04T02:43:00Z', 'commit_sha': 'a' * 40,
                                    'step_id': 'evidence-check', 'result': 'pass'}
            proof.write_text(json.dumps(receipt))
            row = get()
            self.assertEqual(row['last_work']['commit_sha'], 'a' * 40)
            self.assertNotIn('PRIVATE', json.dumps(row))
            receipt['automation_id'] = 'unrelated'
            proof.write_text(json.dumps(receipt))
            row = get()
            self.assertEqual(row['configuration'], 'active')
            self.assertEqual(row['receipt_state'], 'invalid')
            self.assertIsNone(row['last_work'])
            config.unlink()
            self.assertEqual(get()['configuration'], 'unknown')
