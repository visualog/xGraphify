"""Minimal observation receiver. No transport, credentials or conversation reader.

The caller binds the source mode. Operator/fixture input cannot become an
automatic app connection by putting a different source string in its payload.
"""
from datetime import datetime
from pathlib import PurePosixPath
from urllib.parse import urlsplit, urlunsplit
import re

MODES = {'mcp': 'automatic-mcp-receipt', 'operator-import': 'manual-unverified',
         'replay': 'fixture-not-live', 'supported-app-event': 'adapter-unconnected'}
ACTIONS = {'search': 'internal-discovery', 'source': 'source-read', 'record': 'lesson-candidate',
           'canonical': 'canonical-check', 'reuse': 'reuse-attestation'}
EXTRA_ACTIONS = {'turn', 'file-read', 'file-change', 'test-run', 'external-discovery',
                 'external-read', 'external-adoption'}

def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9_.:-]{1,180}', value):
        return None
    return value

def timestamp(value):
    try:
        parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
        return value if parsed.tzinfo is not None else None
    except (AttributeError, TypeError, ValueError):
        return None

def external_url(value):
    try:
        u = urlsplit(value)
        if (u.scheme not in {'https', 'http'} or not u.hostname or u.username or u.password
                or '%' in u.path or re.search(r'(?i)(token|secret|password|api[_-]?key|auth)', u.path)):
            return None
        return urlunsplit((u.scheme, u.netloc, u.path[:500], '', ''))
    except (TypeError, ValueError):
        return None

def normalize(raw, *, channel, projects, sources=()):
    if channel not in MODES or raw.get('project_id') not in projects:
        raise ValueError('Explicit supported source mode and registered project required')
    event_id, observed = identifier(raw.get('event_id')), timestamp(raw.get('at'))
    if not event_id or not observed:
        raise ValueError('Observed event identity and timestamp required')
    stage = raw.get('stage')
    action = ACTIONS.get(stage) or (stage if stage in EXTRA_ACTIONS else None)
    if not action:
        raise ValueError('Unknown observation action')
    result = raw.get('result')
    state = ('running' if result == 'running' else 'error' if result in {'rejected', 'failed'} else
             'cancelled' if result == 'cancelled' else 'completed' if result in {'success', 'empty', 'attested'} else 'unknown')
    references = []
    for row in raw.get('refs', [])[:20]:
        ref = {}
        path = row.get('relative_path')
        if (row.get('project_id', raw['project_id']), path) in sources:
            p = PurePosixPath(path)
            if not p.is_absolute() and '..' not in p.parts and '\\' not in path:
                ref.update(project_id=row.get('project_id', raw['project_id']), relative_path=path)
        lesson_id = identifier(row.get('lesson_id'))
        if lesson_id:
            ref['lesson_id'] = lesson_id
        url = external_url(row.get('url')) if row.get('url') else None
        if url and channel != 'mcp':
            ref['url'] = url
        sha = row.get('sha256')
        if ref and isinstance(sha, str) and re.fullmatch(r'[a-f0-9]{64}', sha):
            ref['sha256'] = sha
        if ref:
            references.append(ref)
    # A failed discovery/read is not proof that content was read or adopted.
    level = ('failed' if state == 'error' else 'discovered' if 'discovery' in action else
             'read-integrity' if action in {'source-read', 'canonical-check'} and state == 'completed' else
             'actor-attestation' if action == 'reuse-attestation' and result == 'attested' else 'metadata-only')
    role = None
    if raw.get('role_source') and channel != 'mcp':
        role = re.sub(r'[\x00-\x1f\x7f]', '', str(raw.get('role') or ''))[:120] or None
    return {'schema_version': 1, 'event_id': event_id, 'project_id': raw['project_id'],
            'thread_id': identifier(raw.get('thread_id')), 'task_id': identifier(raw.get('task_id')),
            'agent_id': identifier(raw.get('agent_id')) if channel != 'mcp' else None,
            'role': role,
            'role_source': identifier(raw.get('role_source')) if channel != 'mcp' else None,
            'call_id': identifier(raw.get('call_id')), 'source': channel, 'source_mode': MODES[channel],
            'observed_at': observed, 'started_at': timestamp(raw.get('started_at')),
            'completed_at': timestamp(raw.get('completed_at')), 'state': state,
            'action_type': action, 'references': references, 'observation_level': level,
            'evidence_pointer': event_id, 'transport_connected': channel == 'mcp',
            'adapter_note': 'Graphify receipt only' if channel == 'mcp' else 'Not an automatic app connection'}

class Receiver:
    """Bounded deduplication boundary for future supported metadata adapters."""
    def __init__(self, projects, sources=(), limit=500):
        self.projects, self.sources = set(projects), set(sources)
        self.limit, self.rows = min(max(int(limit), 1), 500), {}

    def receive(self, raw, *, channel):
        item = normalize(raw, channel=channel, projects=self.projects, sources=self.sources)
        key = (channel, item['event_id'])
        if key in self.rows:
            if self.rows[key] != item:
                raise ValueError('Observation identity collision')
            return False
        self.rows[key] = item
        while len(self.rows) > self.limit:
            del self.rows[next(iter(self.rows))]
        return True
