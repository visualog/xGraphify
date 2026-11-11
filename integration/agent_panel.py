"""Bounded Codex Desktop turn observations, independent of app-sync."""
import argparse
import fcntl
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import re
import sys
from tempfile import NamedTemporaryFile
import time

SOURCE = 'codex-app-wait_threads'
TTL = 420
MAX_BYTES = 32768
MAX_ROWS = 8
THREAD = re.compile(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}')
TERMINAL = {'completed', 'failed', 'interrupted'}
PHASES = TERMINAL | {'running', 'waiting', 'unknown'}
ACTIVITY = {'commandExecution': '명령 실행', 'fileChange': '파일 변경',
            'mcpToolCall': 'MCP 도구', 'webSearch': '웹 검색',
            'collabAgentToolCall': '에이전트 도구'}
WAITING = {'waitingOnApproval', 'waitingOnUserInput'}


def label(value):
    return ''.join(c for c in value if c.isprintable()).strip()[:160] if isinstance(value, str) else ''


def timestamp(value):
    if (type(value) in {int, float} and 0 < value < 253402300799
            and math.isfinite(value)):
        return value
    return None


def normalize(raw, now):
    """Revalidate the persisted allowlist, without refreshing observation time."""
    at = datetime.fromisoformat(raw['observed_at'])
    if (raw.get('source') != SOURCE or at.tzinfo is None
            or at.timestamp() > now + 5 or not 0 < len(raw['rows']) <= MAX_ROWS):
        raise ValueError('Invalid observation')
    rows, seen = [], set()
    for row in raw['rows']:
        tid, phase = row['thread_id'], row['phase']
        when = timestamp(row.get('turn_at'))
        observed_at = row.get('observed_at', raw['observed_at'])
        observed = datetime.fromisoformat(observed_at)
        if observed.tzinfo is None or observed > at:
            raise ValueError('Invalid row observation')
        if (not THREAD.fullmatch(tid) or tid in seen or phase not in PHASES
                or (phase != 'unknown' and (when is None or when > observed.timestamp() + 5))):
            raise ValueError('Invalid row')
        seen.add(tid)
        rows.append({'thread_id': tid, 'phase': phase, 'turn_at': when, 'observed_at': observed_at,
                     'title': label(row['title']), 'project': label(row['project']),
                     'activity': row.get('activity') if row.get('activity') in ACTIVITY else None})
    return {'source': SOURCE, 'observed_at': raw['observed_at'], 'rows': rows}


def from_polls(raw, now):
    rows = []
    for observation in raw['observations']:
        chat, poll = observation['chat'], observation['poll']
        thread, turn = poll['thread'], poll.get('latestTurn') or {}
        if (chat['kind'] != 'codex' or chat['hostId'] != 'local'
                or thread['hostId'] != 'local' or chat['id'] != thread['id']):
            raise ValueError('Only matching local Codex chats are supported')
        status = thread['status']
        phase, when = 'unknown', None
        if turn.get('status') == 'inProgress' and status['type'] == 'active':
            phase = 'waiting' if WAITING.intersection(status.get('activeFlags', [])) else 'running'
            when = turn.get('startedAt')
        elif turn.get('status') in TERMINAL and status['type'] in {'idle', 'notLoaded', 'systemError'}:
            phase, when = turn['status'], turn.get('completedAt')
        marker = poll.get('latestToolMarker') or {}
        rows.append({'thread_id': chat['id'], 'title': chat['title'],
                     'project': observation['project'], 'phase': phase, 'turn_at': when,
                     'activity': marker.get('type') if turn.get('id') and marker.get('turnId') == turn['id'] else None})
    return normalize({'source': SOURCE, 'observed_at': raw['observed_at'], 'rows': rows}, now)


def read_raw(path):
    with path.open('rb') as stream:
        data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError('Snapshot size limit exceeded')
    return json.loads(data)


def read(path, now=None):
    now = time.time() if now is None else now
    try:
        snapshot = normalize(read_raw(path), now) if path else None
    except (OSError, ValueError, KeyError, TypeError, OverflowError):
        snapshot = None
    if snapshot is None:
        return {'observed_at': None, 'fresh': False, 'rows': []}
    fresh = now - datetime.fromisoformat(snapshot['observed_at']).timestamp() <= TTL
    rows = []
    for row in snapshot['rows']:
        row_fresh = now - datetime.fromisoformat(row['observed_at']).timestamp() <= TTL
        phase = row['phase'] if row_fresh or row['phase'] in TERMINAL else 'unknown'
        rows.append({**row, 'phase': phase, 'fresh': row_fresh, 'activity': ACTIVITY.get(row['activity']),
                     'href': 'codex://threads/' + row['thread_id']})
    return {'observed_at': snapshot['observed_at'], 'fresh': fresh, 'rows': rows}


def write(path, raw, now, merge=False, exclude=()):
    snapshot = from_polls(raw, now)
    if any(row['thread_id'] in exclude for row in snapshot['rows']):
        raise ValueError('Collector chat cannot be observed')
    # Serialize read/merge/replace so overlapping runs cannot lose updates.
    lock = path.with_name(path.name + '.lock')
    with os.fdopen(os.open(lock, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)) as stream:
        fcntl.flock(stream.fileno(), fcntl.LOCK_EX)
        if path.exists():
            prior = normalize(read_raw(path), now)
            if datetime.fromisoformat(prior['observed_at']) >= datetime.fromisoformat(snapshot['observed_at']):
                raise ValueError('Observation must be newer than the saved snapshot')
            if merge:
                seen = {row['thread_id'] for row in snapshot['rows']} | set(exclude)
                retained = [row for row in prior['rows'] if row['thread_id'] not in seen]
                retained.sort(key=lambda row: datetime.fromisoformat(row['observed_at']), reverse=True)
                snapshot['rows'] = (snapshot['rows'] + retained)[:MAX_ROWS]
        atomic_write(path, snapshot)


def atomic_write(path, snapshot):
    temporary = None
    try:
        with NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(snapshot, stream, ensure_ascii=False)
        os.replace(temporary, path)
    finally:
        if temporary and temporary.exists():
            temporary.unlink()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--merge', action='store_true', help='Retain unobserved rows with their original observation time')
    parser.add_argument('--exclude-thread', action='append', default=[], help='Collector chat IDs that cannot appear as work')
    args = parser.parse_args()
    try:
        data = sys.stdin.buffer.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise ValueError('Input size limit exceeded')
        write(args.output, json.loads(data), time.time(), args.merge, args.exclude_thread)
    except (OSError, ValueError, KeyError, TypeError, OverflowError) as error:
        parser.exit(2, 'Agent panel intake rejected: ' + str(error) + '\n')
