"""Read-only project/activity projection. App snapshots are never live collectors."""
from __future__ import annotations
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
import hashlib
import json
import re
import subprocess
import time
import threading

import activity
import backend
import observations
import project_activity
import supervision

SNAPSHOT_TTL = 120
MAX_EVENTS = 500
_file_cache = {}
_cache_lock = threading.Lock()
STAGES = {'search': '자료 검색', 'source': '원문 확인', 'record': '학습 후보 기록',
          'canonical': '학습 조건·SHA 확인', 'reuse': '학습 재사용 확인'}
STATUSES = {'active': 'running', 'running': 'running', 'idle': 'idle',
            'notLoaded': 'not_loaded', 'not_loaded': 'not_loaded',
            'waitingForInput': 'waiting', 'waiting_for_input': 'waiting',
            'waiting': 'waiting', 'shutdown': 'stopped', 'stopped': 'stopped',
            'completed': 'completed', 'error': 'error', 'blocked': 'blocked'}


def stamp():
    return datetime.now(timezone.utc).isoformat()


def age(value, now=None):
    try:
        delta = (now or time.time()) - datetime.fromisoformat(str(value).replace('Z', '+00:00')).timestamp()
        return delta if delta >= -5 else float('inf')
    except (ValueError, TypeError, OverflowError):
        return float('inf')


def clean(value, limit=160):
    return re.sub(r'[\x00-\x1f\x7f]', '', str(value or ''))[:limit]


def safe_url(value):
    from urllib.parse import urlsplit, urlunsplit
    try:
        u = urlsplit(value)
        if u.scheme not in {'https', 'http'} or not u.hostname or u.username or u.password:
            return None
        # No query/fragment is persisted. Encoded path tokens are not accepted.
        if '%' in u.path or re.search(r'(?i)(token|secret|password|api[_-]?key|auth)', u.path):
            return None
        return urlunsplit((u.scheme, u.netloc, u.path[:500], '', ''))
    except ValueError:
        return None


def normalize_snapshot(raw, projects):
    """Only metadata from an explicitly supplied supported tool snapshot survives."""
    if raw.get('source') != 'codex-app-list_threads' or age(raw.get('observed_at')) == float('inf'):
        raise ValueError('Supported source and valid observation time required')
    known = {p['project_id'] for p in projects}
    sessions, seen = [], set()
    for row in raw.get('sessions', [])[:100]:
        tid, pid = clean(row.get('thread_id'), 100), row.get('project_id')
        if not tid or tid in seen or pid not in known:
            continue
        seen.add(tid)
        sessions.append({'thread_id': tid, 'project_id': pid, 'title': clean(row.get('title')),
                         'reported_status': STATUSES.get(row.get('status'), 'unknown'),
                         'agent_id': None, 'role': None, 'role_source': None,
                         'source_channel': 'codex-app-snapshot', 'verification': 'direct-tool-snapshot'})
    return {'schema_version': 1, 'source': 'codex-app-list_threads',
            'observed_at': raw['observed_at'], 'ttl_seconds': SNAPSHOT_TTL,
            'scope': 'one bounded list_threads response; not all chats', 'sessions': sessions}


def read_snapshot(path, projects):
    if not path or not Path(path).exists():
        return {'sessions': [], 'connected': False, 'fresh': False, 'observed_at': None,
                'scope': 'Codex 채팅 상태 스냅샷 미연결'}
    raw = json.loads(activity.regular(path))
    if raw.get('source') == 'codex-app-tools-poll':
        import sync_app_metadata
        # Re-validate the persisted allowlisted shape without extending its age.
        incoming = {**raw, 'sessions': [{**r, 'status': r.get('reported_status')} for r in raw.get('sessions', [])],
                    'agents_source': 'collaboration-list_agents' if raw.get('agents_source_connected') else None,
                    'agents': [{'agent_name': r.get('agent_id'), 'agent_status': r.get('reported_status')} for r in raw.get('agents', [])]}
        snapshot = sync_app_metadata.normalize(incoming, projects)
        snapshot['changes'] = raw.get('changes', [])[-500:]
    else:
        snapshot = normalize_snapshot(raw, projects)
    fresh = age(snapshot['observed_at']) <= snapshot['ttl_seconds']
    for row in snapshot['sessions'] + snapshot.get('agents', []):
        row['status'] = row['reported_status'] if fresh and not row.get('collector_self_observation') else 'unknown'
        row['fresh'] = fresh
        row['observed_at'] = snapshot['observed_at']
    return {**snapshot, 'connected': True, 'fresh': fresh}


def fold_calls(events, producers, now=None):
    live = {p['instance_id']: p for p in producers if age(p.get('last_seen'), now) <= 20}
    unique = {e['event_id']: e for e in events if e.get('event_id')}
    calls = {}
    for e in sorted(unique.values(), key=lambda x: x['seq']):
        cid = e.get('call_id')
        if not cid:
            continue
        prior = calls.get(cid)
        if prior and prior.get('phase') != 'start' and e.get('phase') == 'start':
            continue
        calls[cid] = e
    rows = []
    for cid, event in calls.items():
        stored = event.get('channel') != 'mcp'
        if event.get('phase') == 'start':
            producer = live.get(event.get('instance_id'))
            active = producer and producer.get('state') == 'running' and producer.get('tool') == event.get('tool')
            newer = any(x.get('instance_id') == event.get('instance_id') and x.get('call_id') != cid and x.get('seq', 0) > event['seq'] for x in calls.values())
            active = active and not newer
            status = 'running' if active and not stored and age(event['at'], now) <= 180 else 'unknown'
        else:
            status = 'error' if event['result'] == 'rejected' else 'completed'
        rows.append({'call_id': cid, 'project_id': event.get('project_id'),
                     'kind': 'mcp-call', 'title': STAGES.get(event['stage'], '도구 호출'),
                     'status': status, 'source_channel': event['channel'], 'historical': stored,
                     'instance_id': event.get('instance_id'), 'agent_id': None, 'role': None,
                     'observed_at': event['at'], 'event_id': event['event_id'],
                     'seq': event['seq'], 'event': event})
    return sorted(rows, key=lambda r: r['seq'], reverse=True)


def projection(root, snapshot_path=None, supervision_link=None):
    root = Path(root)
    projects = backend.registry(root)
    graph = json.loads(activity.regular(root / 'graphify-out/graph.json'))
    current = activity.view(root)
    try:
        snapshot = read_snapshot(snapshot_path, projects)
    except (ValueError, OSError, KeyError, TypeError):
        snapshot = {'sessions': [], 'connected': False, 'fresh': False, 'observed_at': None,
                    'scope': '스냅샷 무결성/형식 오류 · 현재 상태 확인 불가'}
    calls = fold_calls(current['events'], current['producers'])
    sessions = snapshot['sessions']
    agents = snapshot.get('agents', [])
    automatic = snapshot.get('collection_mode') == 'app-heartbeat'
    nodes = graph['nodes']
    # Native graph document nodes include sections/concepts. Count source identities.
    documents = backend.sources(root).get('documents', [])
    receiver = observations.Receiver([p['project_id'] for p in projects],
                                    [(d['project_id'], d['relative_path']) for d in documents])
    for event in current['events']:
        try:
            receiver.receive(event, channel='operator-import' if event['channel'] == 'observed-app' else event['channel'])
        except (ValueError, KeyError, TypeError):
            continue
    rows = []
    for p in projects:
        pid = p['project_id']
        own = [s for s in sessions if s['project_id'] == pid]
        own_calls = [c for c in calls if c['project_id'] == pid]
        observed = project_activity.summarize(pid, snapshot, own_calls)
        running, waiting = observed['running_chats'], observed['waiting_chats']
        counts_known, coverage, status = observed['counts_exact'], observed['coverage'], observed['status']
        rows.append({'project_id': pid, 'label': p['label'], 'status': status,
                     'activity': observed,
                     'running_sessions': running if counts_known else None,
                     'waiting_sessions': waiting if counts_known else None,
                     'session_coverage': coverage, 'session_counts_exact_within_observed_subset': counts_known,
                     'observed_sessions': len(own), 'agent_count': None,
                     'running_mcp_calls': sum(c['status'] == 'running' and not c['historical'] for c in own_calls),
                     'mcp_processes': sum(x['project_id'] == pid for x in current['producers']),
                     'last_activity': own_calls[0]['observed_at'] if own_calls else None,
                     'last_status_check': snapshot['observed_at'] if own else None,
                     'documents': len({d['relative_path'] for d in documents if d['project_id'] == pid}),
                     'document_nodes': sum(n.get('kind') == 'document' and n.get('project_id') == pid for n in nodes),
                     'lessons': len({n['lesson_id'] for n in nodes if n.get('kind') == 'lesson' and n.get('lesson_id') and pid in n.get('source_projects', [])})})
    if supervision_link:
        project_id, config_path, receipt_path, label = supervision_link
        for row in rows:
            if row['project_id'] == project_id:
                row['supervision'] = supervision.projection(project_id, config_path, receipt_path, label=label)
                break
    return {'schema_version': 2, 'ui_version': project_activity.UI_VERSION, 'served_at': stamp(), 'projects': rows, 'sessions': sessions,
            'calls': calls, 'agents': agents, 'agent_source_connected': snapshot.get('agents_source_connected', False),
            'external_source_connected': False, 'snapshot': {k:v for k,v in snapshot.items() if k not in {'sessions', 'agents'}},
            'observations': list(receiver.rows.values()),
            'activity': current, 'knowledge_counts': {'documents': sum(p['documents'] for p in rows),
                'definition': 'enabled project + unique source-registry relative_path; graph sections and lessons excluded'},
            'collection': [
                {'name': 'Graphify 도구 활동', 'mode': '자동', 'connected': bool(current['producers']), 'reason': '검색·원문·학습 5단계만 계측; MCP 연결은 채팅 상태와 별개'},
                {'name': '앱 채팅 상태', 'mode': '5분 주기 앱 도구 조회' if automatic else '수동 스냅샷', 'connected': snapshot['connected'] and snapshot['fresh'], 'reason': '고정 채팅 + 최근 최대 50개 · 전체 채팅 보장 없음 · 서버 새로 읽기는 앱 재조회가 아님'},
                {'name': '실제 에이전트', 'mode': '현재 채팅 트리 조회' if snapshot.get('agents_source_connected') else '미연결', 'connected': snapshot.get('agents_source_connected', False) and snapshot['fresh'], 'reason': 'list_agents의 명시적 ID·상태만 표시 · 다른 채팅의 에이전트·역할·turn은 미연결'},
                {'name': '일반 코딩·테스트·외부 자료', 'mode': '미연결', 'connected': False, 'reason': 'Graphify MCP 밖의 도구 행동은 관찰하지 않음'}],
            'scope': ('Graphify 활동 자동 수신 · 앱 도구 5분 주기 조회 · 고정 + 최근 최대 50개 채팅 · 에이전트는 현재 채팅 트리만 · 전체 앱 미보장' if automatic else f"Graphify 활동 자동 수신 · 앱 명시적 조회({snapshot.get('ttl_seconds', 120)}초 유효) · 미수집/만료는 0건이 아님")}


def project_detail(root, project_id):
    root = Path(root)
    project = next((p for p in backend.registry(root) if p['project_id'] == project_id), None)
    if not project:
        raise ValueError('Unknown registered project')
    graph = json.loads(activity.regular(root / 'graphify-out/graph.json'))
    own = [n for n in graph['nodes'] if n.get('project_id') == project_id or project_id in n.get('source_projects', [])]
    ids = {n['id'] for n in own}
    relationships = [e for e in graph['links'] if e['source'] in ids or e['target'] in ids]
    labels = {n['id']:n.get('label',n['id']) for n in graph['nodes']}
    return {'project_id': project_id, 'nodes': [{k:n.get(k) for k in ('id','label','kind','status','lesson_id','source_sha256','original_relative_path')} for n in own],
            'relations': [{**e, 'source_label':labels.get(e['source']), 'target_label':labels.get(e['target']),
                           'relation_basis':'knowledge-structure-not-execution'} for e in relationships[:200]],
            'relations_truncated':len(relationships)>200}


def safe_relative(value):
    p = PurePosixPath(value)
    denied = {'node_modules','build','dist','deriveddata','__pycache__','coverage','vendor',
              'credentials','auth.json','secrets','package-lock.json'}
    if p.is_absolute() or '..' in p.parts or '\\' in value:
        return False
    return all(not part.startswith('.') and part.lower() not in denied and
               not re.search(r'(?i)(^id_(rsa|ed25519)$|secret|credential|\.pem$|\.key$|\.p12$|\.mobileprovision$)',part) for part in p.parts)


def file_list(root, project_id, folder=''):
    projects = backend.registry(root)
    project = next((p for p in projects if p['project_id']==project_id),None)
    if not project or (folder and not safe_relative(folder)):
        raise ValueError('Unknown project or unsafe folder')
    base = Path(project['canonical_root'])
    if not base.is_absolute() or any(p.is_symlink() for p in (base,*base.parents)):
        raise ValueError('Unsafe registered root')
    key = (str(root),project_id)
    with _cache_lock:
        cached = _file_cache.get(key)
        if not cached or time.monotonic()-cached[0]>30:
            git=['git','-c','core.fsmonitor=false','-c','core.hooksPath=/dev/null','-C',str(base)]
            cmd=git+['ls-files','-z','--cached']
            try:
                with subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL) as process:
                    raw=process.stdout.read(2_000_001)
                    if len(raw)>2_000_000:
                        process.kill();raise ValueError('Tracked metadata exceeds limit')
                    process.wait(timeout=5)
                    git_available=process.returncode==0
                paths=[s for s in raw.decode('utf-8').split('\0') if s and safe_relative(s)][:15000]
            except (OSError,subprocess.TimeoutExpired):
                raise ValueError('Git metadata unavailable') from None
            # --untracked-files=no avoids scanning unknown/private untracked trees.
            if not git_available:
                paths=[d['relative_path'] for d in backend.sources(root)['documents']
                       if d['project_id']==project_id and safe_relative(d['relative_path'])]
            changed_raw=(subprocess.run(git+['status','--porcelain=v1','-z','--untracked-files=no'],capture_output=True,timeout=5).stdout if git_available else b'')
            changed=set()
            if len(changed_raw)<=2_000_000:
                parts=iter(changed_raw.decode('utf-8','replace').split('\0'))
                for item in parts:
                    if len(item)<4:continue
                    changed.add(item[3:])
                    if item[0] in 'RC':next(parts,None)
            cached=(time.monotonic(),paths,stamp(),changed,git_available);_file_cache[key]=cached
    docs={(d['project_id'],d['relative_path']):d for d in backend.sources(root)['documents']}
    reads={}
    for event in activity.read(root)['events']:
        if event['stage']=='source' and event['result']=='success' and event.get('phase')!='start':
            for ref in event['refs']:
                if ref.get('project_id')==project_id:
                    reads[(ref.get('relative_path'),ref.get('sha256'))]={'event_id':event['event_id'],'observed_at':event['at'],'call_id':event['call_id']}
    prefix=folder.rstrip('/')+'/' if folder else ''
    entries={}
    for rel in cached[1]:
        if not rel.startswith(prefix):continue
        path=base/rel
        if any(p.is_symlink() for p in (path,*path.parents)) or not path.is_file():continue
        tail=rel[len(prefix):];name=tail.split('/')[0]
        if '/' in tail:
            entries[name]={'name':name,'path':prefix+name,'kind':'folder'};continue
        indexed=docs.get((project_id,rel))
        unchanged=(hashlib.sha256(activity.regular(path)).hexdigest()==indexed['sha256'] if indexed and path.stat().st_size<=5_000_000 else None)
        read=reads.get((rel,indexed['sha256'])) if indexed and unchanged else None
        entries[name]={'name':name,'path':rel,'kind':'file','bytes':path.stat().st_size,
                       'indexed':bool(indexed),'evidence_state':('계측된 원문 확인 이력 있음' if read else '검색 색인됨' if indexed else '목록만 확인'),
                       'current_source_unchanged':unchanged,'read_evidence':read,
                       'git_changed':rel in cached[3],
                       'modified_at':datetime.fromtimestamp(path.stat().st_mtime,timezone.utc).isoformat(),
                       'agent_attribution':None}
    ordered=sorted(entries.values(),key=lambda x:(x['kind']!='folder',x['name']))
    return {'project_id':project_id,'folder':folder,'entries':ordered[:200],
            'truncated':len(ordered)>200 or len(cached[1])>=15000,'observed_at':cached[2],
            'source':('Git tracked names + filesystem metadata' if cached[4] else 'Git metadata unavailable: registered document allowlist names only'),
            'git_metadata_available':cached[4], 'agent_attribution':None}
