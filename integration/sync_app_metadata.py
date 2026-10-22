"""Bounded metadata intake for a Codex app heartbeat, not a Desktop event tap.

The caller uses supported list_threads/list_projects and list_agents tools. This
module has no app credentials, private database access or execution endpoint.
"""
from pathlib import Path
import argparse
import hashlib
import json
import sys
import unicodedata
sys.path.insert(0, str(Path(__file__).resolve().parent))
import activity
import backend
import native_builder
import workspace


def normalize(raw, projects):
    if raw.get('source') != 'codex-app-tools-poll':
        raise ValueError('Supported tool poll required')
    if workspace.age(raw.get('observed_at')) == float('inf'):
        raise ValueError('Valid observation time required')
    if raw.get('collection_mode') not in {'explicit', 'app-heartbeat'}:
        raise ValueError('Explicit collection mode required')
    known = {p['project_id'] for p in projects}
    roots = {unicodedata.normalize('NFC', str(p.get('canonical_root', '')).rstrip('/')): p['project_id']
             for p in projects if p.get('canonical_root')}
    observer = workspace.clean(raw.get('observer_thread_id'), 100) if raw['collection_mode'] == 'app-heartbeat' else ''
    if raw['collection_mode'] == 'app-heartbeat' and not observer:
        raise ValueError('Heartbeat observer thread ID required')
    sessions, seen = [], set()
    for row in raw.get('sessions', [])[:250]:
        tid = workspace.clean(row.get('thread_id'), 100)
        kind = row.get('source_kind')
        host = workspace.clean(row.get('host_id'), 100) or None
        key = (kind, host, tid)
        if not tid or kind not in {'codex', 'chatgpt'} or key in seen:
            continue
        seen.add(key)
        pid = row.get('project_id')
        if pid not in known:
            pid = roots.get(unicodedata.normalize('NFC', str(row.get('project_path', '')).rstrip('/')))
        sessions.append({'thread_id': tid, 'source_kind': kind, 'host_id': host,
            'project_id': pid if pid in known else None,
            'project_label': workspace.clean(row.get('project_label')) or '프로젝트 미지정',
            'title': workspace.clean(row.get('title')),
            'reported_status': workspace.STATUSES.get(row.get('status'), 'unknown'),
            'agent_id': None, 'role': None, 'role_source': None,
            'collector_self_observation': tid == observer,
            'source_channel': 'codex-app-tools-poll', 'verification': 'supported-tool-reported'})
    agents = []
    scope = workspace.clean(raw.get('agent_scope_thread_id'), 100)
    if raw.get('agents_source') == 'collaboration-list_agents' and scope:
        for row in raw.get('agents', [])[:100]:
            aid = workspace.clean(row.get('agent_name'), 160)
            if not aid or any(a['agent_id'] == aid for a in agents):
                continue
            # Tool names are real tree identities, not globally unique app IDs.
            agents.append({'agent_id': aid, 'thread_id': scope,
                'reported_status': workspace.STATUSES.get(row.get('agent_status'), 'unknown'),
                'role': None, 'role_source': None, 'source_channel': 'collaboration-list_agents',
                'collector_self_observation': scope == observer and aid == '/root',
                'scope': 'current-chat-tree-only'})
    return {'schema_version': 2, 'source': 'codex-app-tools-poll',
        'observed_at': raw['observed_at'], 'ttl_seconds': 420,
        'collection_mode': raw['collection_mode'], 'poll_interval_seconds': 300,
        'observer_thread_id': observer or None,
        'scope': 'list_threads: all pinned + at most 50 recent; not all app chats',
        'all_app_chats_covered': False, 'all_app_agents_covered': False,
        'unavailable': [workspace.clean(x, 100) for x in raw.get('unavailable', [])[:20]],
        'agents_source_connected': raw.get('agents_source') == 'collaboration-list_agents' and bool(scope),
        'agent_scope_thread_id': scope or None, 'agent_scope': 'current-chat-tree-only',
        'sessions': sessions, 'agents': agents}


def with_changes(snapshot, previous=None):
    previous = previous or {}
    if previous and workspace.age(snapshot['observed_at']) > workspace.age(previous.get('observed_at')):
        raise ValueError('Out-of-order poll rejected')
    changes = list(previous.get('changes', []))[-500:]
    for kind, field, ident in [('chat', 'sessions', 'thread_id'), ('agent', 'agents', 'agent_id')]:
        def key(row):
            return ((row.get('source_kind'), row.get('host_id'), row[ident]) if kind == 'chat'
                    else (row.get('thread_id'), row[ident]))
        old = {key(row): row for row in previous.get(field, [])}
        for row in snapshot[field]:
            if row.get('collector_self_observation'):
                continue
            before = old.get(key(row))
            if before and before['reported_status'] != row['reported_status']:
                record = {'kind': kind, 'identity': row[ident], 'thread_id': row.get('thread_id'),
                    'project_id': row.get('project_id'), 'from': before['reported_status'],
                    'to': row['reported_status'], 'observed_at': snapshot['observed_at'],
                    'previous_observed_at': previous['observed_at'],
                    'source': snapshot['source'], 'meaning': 'observed-between-polls-not-exact-transition-time'}
                record['change_id'] = hashlib.sha256(json.dumps([kind, key(row), record['from'], record['to'], snapshot['observed_at']]).encode()).hexdigest()
                if not any(x['change_id'] == record['change_id'] for x in changes):
                    changes.append(record)
        # Missing rows are outside this page, never silently marked completed.
    return {**snapshot, 'changes': changes[-500:]}


def write_snapshot(raw, source_root, output):
    output = Path(output)
    if any(p.is_symlink() for p in (output, *output.parents)):
        raise ValueError('Symlink output rejected')
    snapshot = normalize(raw, backend.registry(source_root))
    prior = None
    if output.exists():
        prior = json.loads(activity.regular(output))
        if prior.get('source') != 'codex-app-tools-poll':
            raise ValueError('Refuse overwriting unrelated data')
    snapshot = with_changes(snapshot, prior)
    native_builder.atomic_bytes(output, (json.dumps(snapshot, ensure_ascii=False, indent=2)+'\n').encode())
    return snapshot


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    raw = sys.stdin.buffer.read(200_001)
    if len(raw) > 200_000:
        raise ValueError('Metadata too large')
    snapshot = write_snapshot(json.loads(raw), args.source_root, args.output)
    print(json.dumps({'sessions': len(snapshot['sessions']), 'agents_in_current_tree': len(snapshot['agents']),
        'changes': len(snapshot['changes']), 'observed_at': snapshot['observed_at'],
        'all_app_chats_covered': False, 'all_app_agents_covered': False}))


if __name__ == '__main__':
    main()
