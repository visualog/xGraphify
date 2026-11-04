"""One evidence-bounded project status for dashboard, graph and detail.

This is a view, never a collector. A chat report, a tool call and an identified
agent are independent observations; counts never imply whole-app coverage.
"""
from datetime import datetime, timezone

UI_VERSION = 'supervision-20261104-v1'


def seconds(value, now=None):
    try:
        delta = (now or datetime.now(timezone.utc).timestamp()) - datetime.fromisoformat(value.replace('Z', '+00:00')).timestamp()
        return delta if delta >= -5 else float('inf')
    except (AttributeError, ValueError, TypeError):
        return float('inf')


def summarize(pid, snapshot, calls, now=None):
    all_own = [s for s in snapshot.get('sessions', []) if s.get('project_id') == pid]
    own = list({(s.get('source_kind'), s.get('host_id'), s.get('thread_id', str(i))): s
                for i,s in enumerate(all_own) if not s.get('collector_self_observation')}.values())
    fresh = bool(snapshot.get('fresh')) and seconds(snapshot.get('observed_at'), now) <= snapshot.get('ttl_seconds', 120)
    states = [s.get('status', 'unknown') for s in own] if fresh else []
    exact = bool(own) and fresh and 'unknown' not in states
    running = states.count('running') if fresh and own else None
    waiting = states.count('waiting') if fresh and own else None
    coverage = ('missing' if not snapshot.get('connected') else 'not-in-page' if not all_own else
                'expired' if not fresh else 'not-in-page' if not own else 'partial-status' if not exact else 'observed-subset')
    actual = [c for c in calls if c.get('project_id') == pid and c.get('source_channel') == 'mcp' and not c.get('historical')]
    active = [c for c in actual if c['status'] == 'running']
    recent = [c for c in actual if c['status'] in {'completed', 'error'} and seconds(c.get('observed_at'), now) <= 60]
    recent.sort(key=lambda c: c.get('observed_at', ''), reverse=True)
    issues = [c for c in recent if c['status'] == 'error']
    chat_issues = sum(s in {'error', 'blocked'} for s in states)
    # Error on one call/chat never paints the entire project as failed.
    status = ('running' if active or running else 'waiting' if waiting else
              'unknown' if not exact else 'completed' if all(s == 'completed' for s in states) else
              'not_loaded' if all(s == 'not_loaded' for s in states) else
              'stopped' if all(s == 'stopped' for s in states) else
              'idle' if all(s in {'idle', 'completed', 'not_loaded', 'stopped'} for s in states) else 'unknown')
    source = 'mcp' if active else 'app' if status != 'unknown' else 'unconfirmed'
    label = (active[0]['title'] + ' 중 · 도구에서 확인' if active else
             {'running':'작업 중 · 앱에서 확인', 'waiting':'답변 필요 · 앱에서 확인',
              'idle':'유휴 · 앱에서 확인', 'completed':'완료 보고 · 앱에서 확인',
              'not_loaded':'로드되지 않음 · 앱 보고', 'stopped':'종료 보고 · 앱에서 확인',
              'unknown':'현재 상태 확인 불가'}[status])
    tids = {s.get('thread_id') for s in all_own if s.get('thread_id')}
    agents = [a for a in snapshot.get('agents', []) if a.get('thread_id') in tids
              and a.get('agent_id') and not a.get('collector_self_observation')]
    return {'status':status, 'label':label, 'source':source, 'coverage':coverage,
            'running_chats':running, 'waiting_chats':waiting, 'counts_exact':exact,
            'unknown_chats':states.count('unknown') if fresh and own else None,
            'observed_chats':len(own), 'excluded_observer_chats':len(all_own)-len(own),
            'running_calls':len(active), 'actions':[c['title'] for c in active],
            'tasks':[{'thread_id':s.get('thread_id'), 'title':s.get('title'), 'status':s.get('status') if fresh else 'unknown'}
                     for s in own if fresh and s.get('status') in {'running','waiting'}],
            'scoped_issues':len(issues)+chat_issues,
            'recent_completion':recent[0] if recent else None,
            'app_observed_at':snapshot.get('observed_at') if all_own else None,
            'observed_at':active[0]['observed_at'] if active else snapshot.get('observed_at') if all_own else None,
            'last_mcp_at':max((c['observed_at'] for c in actual), default=None),
            'agent_ids':[a['agent_id'] for a in agents], 'agent_scope':'current-chat-tree-only',
            'agent_note':('현재 채팅 트리에서 식별된 에이전트만 표시 · 프로젝트 전체 인원 아님' if agents else
                          '프로젝트 작업 중은 확인, 세부 에이전트 정보 미연결' if status=='running' else '세부 에이전트 정보 미연결'),
            'attribution_note':'도구 활동은 프로젝트 단위 계측이며 채팅·에이전트별 작업 주체는 미확인',
            'poll_interval_seconds':snapshot.get('poll_interval_seconds',300),
            'ttl_seconds':snapshot.get('ttl_seconds',120)}
