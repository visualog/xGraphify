/* Runtime supervision is an overlay, not a knowledge edge or work status. */
(function () {
'use strict';
const configuration = {active: '활성', paused: '일시중지', unknown: '현재 확인 불가'};
const when = value => value ? new Date(value).toLocaleString('ko-KR') : '확인 없음';
function element(tag, text) {
    const node = document.createElement(tag);
    if (text !== undefined) node.textContent = text;
    return node;
}
function render(host, value) {
    const checked = value?.configuration_checked_at;
    const signature = JSON.stringify(value ? {...value, configuration_checked_at: !!checked} : null);
    if (host.dataset.supervision === signature) {
        const timestamp = host.querySelector('[data-supervision-time]');
        if (timestamp) timestamp.textContent = when(checked);
        return;
    }
    host.dataset.supervision = signature;
    host.hidden = !value;
    if (!value) { host.replaceChildren(); return; }
    const {last_run: run, last_work: work} = value;
    const rows = element('dl');
    const add = (label, text) => rows.append(element('dt', label), element('dd', text));
    const status = configuration[value.configuration] || configuration.unknown;
    const period = value.schedule_minutes ? ' · ' + value.schedule_minutes + '분마다' : '';
    add('감독 설정', (value.supervisor_label ? value.supervisor_label + ' · ' : '') + status + period);
    if (checked) {
        const timestamp = element('dd', when(checked));
        timestamp.dataset.supervisionTime = '';
        rows.append(element('dt', '설정 확인'), timestamp);
    }
    add('최근 예약 판단', run ? run.reason + ' · ' + when(run.observed_at) :
        value.receipt_state === 'invalid' ? '실행 기록을 확인할 수 없음' : '첫 실행 미확인');
    add('실제 작업 결과', work ? work.step_id + ' · ' + work.result + ' · ' + when(work.verified_at) : '이 감독 기록에 검증된 작업 없음');
    if (work) add('검증한 커밋', work.commit_sha);
    const heading = element('h3', '프로젝트 감독');
    heading.tabIndex = -1;
    host.classList.add('supervision-detail');
    host.replaceChildren(heading, rows);
}
function stale(value) {
    return value ? {...value, configuration: 'unknown', schedule_minutes: null, configuration_checked_at: null} : value;
}
function caption(value) {
    return value.supervisor_label ? value.supervisor_label + ' 감독' : '감독 설정';
}
const style = element('style');
style.textContent = `
.supervision-detail{margin:10px 0;padding:10px 12px;border:1px solid var(--border);border-radius:8px;overflow-wrap:anywhere}
.supervision-detail h3{font-size:13px;margin:0 0 8px}
.supervision-detail dl{display:grid;grid-template-columns:minmax(4.5em,auto) 1fr;gap:4px 12px;margin:0}
.supervision-detail dt{color:var(--text-2);font-size:.9em}
.supervision-detail dd{margin:0}
.supervision-chip{display:inline-block;border:1px solid #8c78b7;border-radius:1em;padding:2px 8px;font:600 11px/1.5 system-ui;color:var(--text);background:var(--panel);white-space:nowrap}
.supervision-chip[hidden]{display:none}
.graph-supervision-chip{position:absolute;z-index:1;transform:translateX(-50%);cursor:pointer}
`;
document.head.append(style);
window.GraphifySupervision = {render, stale, caption};
})();
