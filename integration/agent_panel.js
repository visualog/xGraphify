(() => {
  const panel = document.getElementById('agent-panel');
  const feedback = document.getElementById('agent-open-feedback');
  const note = document.getElementById('agent-panel-note');
  const lists = Object.fromEntries(['current', 'last', 'unknown'].map(key =>
    [key, document.getElementById('agent-' + key)]));
  const statuses = {running: '작업 중', waiting: '응답 대기', completed: '완료',
    failed: '실패', interrupted: '중단', unknown: '상태 미확인'};
  const group = {running: 'current', waiting: 'current', completed: 'last',
    failed: 'last', interrupted: 'last', unknown: 'unknown'};
  const idPattern = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/;
  const format = new Intl.DateTimeFormat('ko', {month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit'});
  const time = value => format.format(new Date(value));
  let previous;
  let opening = false;
  async function openChat(event, threadId) {
    if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.altKey || event.shiftKey) return;
    event.preventDefault();
    if (opening) return;
    opening = true;
    feedback.textContent = 'Codex에서 채팅을 여는 중…';
    try {
      const response = await fetch('/api/open-codex-chat', {
        method: 'POST', headers: {'Content-Type': 'application/json', 'X-Graphify-Action': 'open-codex-chat'},
        body: JSON.stringify({thread_id: threadId})
      });
      if (!response.ok || !(await response.json()).dispatched) throw new Error('Launch failed');
      feedback.textContent = 'Codex에 채팅 열기를 요청했습니다.';
    } catch {
      feedback.textContent = 'Codex를 열지 못했습니다. 앱 연결을 확인한 뒤 다시 시도하세요.';
    } finally {
      opening = false;
    }
  }
  const node = (tag, value, className) => {
    const el = document.createElement(tag);
    if (value) el.textContent = value;
    if (className) el.className = className;
    return el;
  };
  globalThis.GraphifyAgentPanel = {
    render(data, unavailable = false) {
      if (data === undefined) data = this.lastData;
      else this.lastData = data;
      const observed = data?.observed_at;
      const fresh = data?.fresh && !unavailable;
      const rows = (data?.rows || []).filter(row => idPattern.test(row.thread_id) &&
        row.href === 'codex://threads/' + row.thread_id).map(row => ({
          ...row, phase: (!fresh && group[row.phase] === 'current') ? 'unknown' : row.phase
        })).sort((a, b) => (b.turn_at || 0) - (a.turn_at || 0));
      const signature = JSON.stringify([observed, fresh, unavailable, data?.launch_enabled, rows]);
      if (signature === previous) return;
      previous = signature;
      const focused = panel.contains(document.activeElement) ? document.activeElement.dataset.thread : null;
      note.textContent = !observed ? 'Codex 작업 관측이 아직 연결되지 않았습니다.' :
        (unavailable ? '서버 연결 끊김 · ' : fresh ? '' : '관측 만료 · ') +
        '마지막 앱 확인 ' + time(observed) + ' · 조회한 채팅 ' + rows.length + '개';
      const links = new Map();
      for (const [key, list] of Object.entries(lists)) {
        const own = rows.filter(row => (group[row.phase] || 'unknown') === key);
        list.parentElement.hidden = key === 'unknown' && own.length === 0;
        list.replaceChildren(...own.map(row => {
          const item = node('li');
          const link = node('a', null, 'agent-chat');
          link.href = row.href;
          link.dataset.thread = row.thread_id;
          if (data?.launch_enabled) link.addEventListener('click', event => openChat(event, row.thread_id));
          const badge = node('span', statuses[row.phase] || statuses.unknown, 'badge');
          badge.dataset.status = row.phase;
          link.append(node('span', (row.project || '프로젝트 미확인') + ' · Codex', 'agent-meta'),
            node('strong', row.title || '제목 없는 채팅'), badge);
          if (row.phase !== 'unknown' && (row.turn_at || row.activity)) {
            link.append(node('span', [row.turn_at ? time(row.turn_at * 1000) : '', row.activity].filter(Boolean).join(' · '), 'agent-meta'));
          }
          link.append(node('span', '채팅 열기 ↗', 'agent-open'));
          links.set(row.thread_id, link);
          item.append(link);
          return item;
        }));
        if (!own.length) list.append(node('li', key === 'current' && !fresh ? '현재 상태 확인 불가' : '조회한 채팅 중 해당 없음', 'muted'));
      }
      links.get(focused)?.focus({preventScroll:true});
    }
  };
  globalThis.GraphifyAgentPanel.render(null);
})();
