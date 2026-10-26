/* Only bounded server receipts drive this view. No decorative activity loop. */
(function () {
'use strict';
const graphStamp = __ACTIVITY_GRAPH__;
if (typeof fetch !== 'function') return;
const style = document.createElement('style');
style.textContent = `
#activity-panel{position:fixed;z-index:4;bottom:12px;left:12px;width:calc(100vw - 400px);max-height:43vh;overflow:auto;background:var(--panel);border:1px solid var(--border);border-radius:10px;box-shadow:0 5px 24px #0003;padding:12px;font-size:12px;box-sizing:border-box}
#activity-panel summary{font-size:14px;font-weight:650;cursor:pointer}#activity-panel p{line-height:1.5;margin:7px 0;color:var(--text-2)}
.activity-controls{display:flex;gap:8px;flex-wrap:wrap;margin:8px 0;align-items:center}.activity-controls select,.activity-controls button{font:inherit;background:var(--bg);color:var(--text);border:1px solid var(--border);padding:6px;border-radius:5px}
#activity-list{display:grid;gap:6px;max-height:220px;overflow:auto}.activity-row{font:inherit;color:var(--text);text-align:left;background:var(--bg);border:1px solid var(--border);border-left:3px solid #71baa1;border-radius:5px;padding:8px;cursor:pointer;overflow-wrap:anywhere}.activity-row[data-result=rejected]{border-left-color:#f78080}.activity-row[data-result=empty],.activity-row[data-result=pending-index]{border-left-color:#e5b75b}.activity-row[aria-pressed=true]{outline:2px solid #85bdea}.activity-row small{display:block;color:var(--text-2);line-height:1.5;margin-top:3px}
#activity-detail{line-height:1.5;white-space:pre-wrap;overflow-wrap:anywhere;max-height:180px;overflow:auto;border-top:1px solid var(--border);margin-top:8px;padding-top:7px}
@media(max-width:760px){body{display:flex;flex-direction:column;height:auto;overflow:auto}body #graph{height:45vh;min-height:300px;flex:none;width:100%}body #sidebar{order:2;width:100%;max-width:none;min-height:600px;overflow:visible;box-sizing:border-box}#activity-panel{order:1;position:static;width:auto;margin:8px;max-height:none}#activity-list{max-height:230px}#project-legend-wrap{max-height:180px;flex:none}#info-panel{max-height:43vh}}
@media(prefers-reduced-motion:reduce){#activity-panel *{animation:none!important;transition:none!important}}
`;
document.head.append(style);
const make=(tag,text)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;return n;};
const panel=make('details');panel.id='activity-panel';panel.open=false;
panel.append(make('summary','실제 도구 활동'));
const connection=make('p','로컬 활동 영수증 연결 중…');connection.id='activity-connection';connection.setAttribute('role','status');panel.append(connection);
const help=make('p','원문 열기/SHA 일치는 의미 채택과 구분합니다. 후보 검색은 재사용 완료가 아닙니다. 저장된 지식 관계와 일시적인 영수증 연결은 다릅니다. 선은 원문 열기·새 후보 저장·명시 재사용의 직접 근거가 있을 때만 표시합니다.');panel.append(help);
const flow=make('div');flow.id='activity-flow';flow.setAttribute('aria-label','저장된 실제 MCP 영수증의 단계별 종료 건수 · 현재 실행 수 아님');panel.append(flow);
const live=make('p');live.id='activity-live';live.setAttribute('role','status');panel.append(live);
const controls=make('div');controls.className='activity-controls';
const channel=make('select');channel.id='activity-channel';channel.setAttribute('aria-label','활동 출처');
for(const [value,label] of [['','모든 영수증'],['mcp','MCP 자동 계측'],['observed-app','현재 앱 관찰 영수증'],['replay','별도 데모/재생 입력']]){const o=make('option',label);o.value=value;channel.append(o);}
const pause=make('button','모션 정지');pause.id='activity-pause';pause.type='button';pause.setAttribute('aria-pressed','false');
const motionLabel=make('label');const motion=make('input');motion.type='checkbox';motion.id='activity-reduced';
const media=matchMedia('(prefers-reduced-motion: reduce)');motion.checked=media.matches;motionLabel.append(motion,make('span',' 모션 줄이기'));
const replay=make('button','선택 영수증 재생');replay.id='activity-replay';replay.type='button';
const followLabel=make('label'),follow=make('input');follow.type='checkbox';follow.id='activity-follow';followLabel.append(follow,make('span',' 실행 따라가기'));
controls.append(channel,pause,motionLabel,followLabel,replay);panel.append(controls);
const status=make('p','아직 선택한 활동 없음');status.id='activity-status';status.setAttribute('aria-live','polite');panel.append(status);
const list=make('div');list.id='activity-list';list.setAttribute('aria-label','최근 활동');panel.append(list);
const detail=make('div');detail.id='activity-detail';panel.append(detail);document.body.append(panel);
const stages={search:'검색',source:'원문 SHA 확인',record:'학습 후보 저장',canonical:'canonical SHA·조건 조회',reuse:'재사용 명시 확인'};
const results={running:'실행 시작',success:'성공',empty:'결과 없음',rejected:'거부·실패','pending-index':'저장됨 · 색인 대기',attested:'작업자 확인 · 근거 SHA 일치'};
const channels={mcp:'MCP 자동 계측','observed-app':'현재 앱 관찰 영수증',replay:'데모/재생 입력'};
const rows=new Map(),rowButtons=new Map();let selected=null,paused=false,animation=null,raf=0,stream=null,last=0,resume=null;
let pending=[],aggregated=0,queueTimer=0;
function enqueue(events){if(document.hidden||paused){aggregated+=events.length;return;}for(const e of events){if(pending.length<20)pending.push(e);else aggregated++;}drain();}
function drain(){if(paused||queueTimer||!pending.length)return;const e=pending.shift();choose(e,false);queueTimer=setTimeout(()=>{queueTimer=0;drain();},motion.checked?0:700);}
try{const r=JSON.parse(sessionStorage.getItem('graphify-activity-resume')||'null');sessionStorage.removeItem('graphify-activity-resume');if(r&&Date.now()-r.at<30000)resume=r;}catch{}
function cancelMotion(){animation=null;document.dispatchEvent(new CustomEvent('graphify-evidence-clear'));}
function visible(id){const n=nodesDS.get(id);return n&&!n.hidden;}
function inScope(e){const pid=document.getElementById('project-filter').value;return !pid||e.project_id===pid||e.refs.some(r=>r.project_id===pid);}
function eligible(e){return (!channel.value||channel.value===e.channel)&&inScope(e);}
function render(){
  const events=[...rows.values()].filter(eligible);
  flow.textContent=Object.entries(stages).map(([stage,label])=>`${label} ${events.filter(e=>e.channel==='mcp'&&e.stage===stage&&e.phase!=='start'&&['success','attested','pending-index'].includes(e.result)).length}`).join(' → ');
  const scroll=list.scrollTop;const calls=GraphifyUI.calls([...rows.values()].filter(eligible),stream).slice(0,80),filtered=calls.map(c=>c.event);
  if(!filtered.length){list.replaceChildren(make('p','이 출처·프로젝트 범위의 활동이 없습니다.'));}
  else{for(const child of [...list.children])if(!child.dataset?.eventId)child.remove();}
  const visibleIds=new Set(filtered.map(e=>e.event_id));for(const [id,b]of rowButtons)b.hidden=!visibleIds.has(id);
  for(const e of filtered){let b=rowButtons.get(e.event_id);if(!b){b=make('button',`${new Date(e.at).toLocaleString('ko-KR')} · ${stages[e.stage]} · ${results[e.result]||e.result}`);b.type='button';b.className='activity-row';b.dataset.eventId=e.event_id;b.dataset.result=e.result;b.append(make('small',`${channels[e.channel]} · ${e.refs.map(r=>r.relative_path||r.lesson_id||r.project_id).join(' · ')||e.code||'반환 노드 없음'}`));b.addEventListener('click',()=>{choose(e,true);const call=GraphifyUI.calls([...rows.values()],stream).find(c=>c.receipts.some(r=>r.event_id===e.event_id));if(call)detail.textContent+='\n\n호출 원시 영수증 (시작/결과 보존)\n'+JSON.stringify(call.receipts,null,2);});rowButtons.set(e.event_id,b);list.prepend(b);}b.hidden=false;b.setAttribute('aria-pressed',String(selected===e.event_id));}
  for(const [id,b]of rowButtons)if(!rows.has(id)){b.remove();rowButtons.delete(id);}
  list.scrollTop=scroll;
}
function choose(e,isReplay){
  const previousSelected=selected,previousDetail=detail.textContent;
  cancelMotion();selected=e.event_id;
  const ids=e.node_ids.filter(visible), prefix=isReplay?'과거 기록 재생 · 원래 시각 유지 · 지금 도구 실행 아님':'새 도구 결과 수신';
  status.textContent=`${prefix} · ${stages[e.stage]} · ${results[e.result]||e.result}${ids.length?'': ' · 현재 필터/그래프에서 매핑된 노드 없음'}`;
  const lines=[`출처: ${channels[e.channel]}${e.channel==='observed-app'?' (작업자 전달, 서버 서명 아님 · 자동 상시 연결 아님)':''}`,`시각: ${e.at}`,`단계/결과: ${stages[e.stage]} / ${results[e.result]||e.result}`,`영수증: ${e.event_id}`,`연결 호출: ${e.call_id}`];
  if(e.elapsed_ms!==undefined)lines.push(`실제 처리 시간: ${e.elapsed_ms} ms`);
  if(e.phase==='start')lines.push('실행 시작 신호 · 완료 또는 채택을 뜻하지 않음');
  if(e.candidate_count)lines.push(`검색된 candidate ${e.candidate_count}건 · 재사용 아님`);
  if(e.duplicate)lines.push('기존 UUID의 재시도 · 신규 후보 노드 생성 아님');
  if(e.sha_checked)lines.push('SHA 일치 확인 · 의미 검토/채택을 자동 추정하지 않음');
  if(e.channel==='observed-app'&&['canonical','reuse'].includes(e.stage))lines.push('이 단계는 별도 로컬 파일 검증/작업자 확인 · 기존 앱 MCP 도구 아님');
  if(e.code)lines.push(`실패 코드: ${e.code}`);
  for(const r of e.refs){lines.push(`출처: ${r.project_id||''} / ${r.relative_path||r.lesson_id||''}`,`SHA256: ${r.sha256||'없음'} · 줄: ${r.line_start||'—'}–${r.line_end||'—'} · 상태: ${r.status||'문서'}`);}
  if(e.stage==='reuse')lines.push(`채택 근거: 작업자 명시 확인 + ${e.artifact}`,`작업 근거 SHA256: ${e.artifact_sha256}`,`canonical 영수증: ${e.review_event_id}`,'의미 채택 자체는 독립 검증 아님 · candidate 상태 유지');
  if(!e.mapped)lines.push('그래프에 매핑 없음 · 성공 노드나 관계를 생성하지 않음');
  detail.textContent=lines.join('\n');render();
  if(!isReplay&&!follow.checked&&previousSelected){selected=previousSelected;detail.textContent=previousDetail;render();}
  if(ids.length&&(isReplay||follow.checked)){network.selectNodes(ids);showInfo(ids[0]);if(follow.checked)network.fit({nodes:ids,animation:!paused&&!motion.checked});}
  document.dispatchEvent(new CustomEvent('graphify-evidence-effect',{detail:{receipt:e,replay:isReplay}}));
}
pause.addEventListener('click',()=>{document.getElementById('project-motion-pause')?.click();paused=pause.getAttribute('aria-pressed')==='true';pause.textContent=paused?'모션 재개':'모션 정지';pause.setAttribute('aria-pressed',String(paused));cancelMotion();if(!paused)drain();status.textContent=paused?'모션 정지 · 새 영수증 수신은 계속':'모션 재개 · 새 이벤트에만 짧게 표시';});
motion.addEventListener('change',()=>{const control=document.getElementById('project-reduce-motion');if(control){control.checked=motion.checked;control.dispatchEvent(new Event('change'));}});
document.addEventListener('graphify-motion-change',e=>{paused=e.detail.paused;motion.checked=e.detail.reduced;pause.setAttribute('aria-pressed',String(paused));pause.textContent=paused?'모션 재개':'모션 정지';pending=[];clearTimeout(queueTimer);queueTimer=0;});
panel.addEventListener('toggle',()=>{if(!panel.open)cancelMotion();});
channel.addEventListener('change',()=>{selected=null;detail.textContent='';cancelMotion();render();});
document.addEventListener('graphify-view-changed',()=>{cancelMotion();if(selected&&!eligible(rows.get(selected))){selected=null;detail.textContent='필터가 바뀌어 이전 활동 선택을 지웠습니다.';}render();});
replay.addEventListener('click',()=>{const e=rows.get(selected);if(e)choose(e,true);else status.textContent='재생할 영수증을 먼저 선택하세요.';});
function receive(workspace){
 try{const payload=workspace.activity;let previousLast=last;
 if(stream&&stream!==payload.stream_id){rows.clear();pending=[];last=0;previousLast=0;selected=null;detail.textContent='활동 스트림 변경 · 이전 실행 상태 확인 불가';}
 stream=payload.stream_id;const fresh=payload.events.filter(e=>!rows.has(e.event_id)&&e.seq>previousLast).sort((a,b)=>a.seq-b.seq);
 const hasNew=payload.events.some(e=>!rows.has(e.event_id));for(const e of payload.events){rows.set(e.event_id,e);last=Math.max(last,e.seq);}while(rows.size>500)rows.delete(rows.keys().next().value);
 connection.textContent='Graphify 실제 MCP 영수증 · 앱 관찰과 별도 · 현재 그래프와 새 구조 차이는 위 업데이트 안내에서 확인';
 if(previousLast!==0)enqueue(fresh.filter(eligible));if(hasNew)render();
 live.textContent=`MCP 프로세스 연결 ${(payload.producers||[]).length}개 (에이전트 수 아님) · 최근 MCP 영수증 ${payload.events.at(-1)?.at||'없음'} · 효과 대기 ${pending.length} · 집계 ${aggregated}`;
 }catch{connection.textContent='활동 데이터 확인 불가 · 이전 영수증만 표시';}
}
document.addEventListener('graphify-workspace',event=>receive(event.detail));
try{const saved=JSON.parse(sessionStorage.getItem('graphify-activity-view')||'null');if(saved){if(!location.search)document.getElementById('project-filter').value=saved.project||'';channel.value=saved.channel||'';follow.checked=Boolean(saved.follow);selected=saved.selected||null;if(!location.search)document.getElementById('project-filter').dispatchEvent(new Event('change'));if(!location.search&&saved.position&&saved.scale&&typeof network.moveTo==='function')network.moveTo({position:saved.position,scale:saved.scale,animation:false});}}catch{}
render();
})();
