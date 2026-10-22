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
const panel=make('details');panel.id='activity-panel';panel.open=true;
panel.append(make('summary','실제 도구 활동'));
const connection=make('p','로컬 활동 영수증 연결 중…');connection.id='activity-connection';connection.setAttribute('role','status');panel.append(connection);
const help=make('p','원문 열기/SHA 일치는 의미 채택과 구분합니다. 후보 검색은 재사용 완료가 아닙니다. 강조 경로는 실제 그래프 관계이며 함수 실행 경로가 아닙니다.');panel.append(help);
const flow=make('div');flow.id='activity-flow';flow.setAttribute('aria-label','단계별 실제 완료 건수');panel.append(flow);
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
const rows=new Map();let selected=null,paused=false,animation=null,raf=0,stream=null,last=0,resume=null;
let pending=[],aggregated=0,queueTimer=0;
function enqueue(events){for(const e of events){if(pending.length<20)pending.push(e);else aggregated++;}drain();}
function drain(){if(paused||queueTimer||!pending.length)return;const e=pending.shift();choose(e,false);queueTimer=setTimeout(()=>{queueTimer=0;drain();},motion.checked?0:700);}
try{const r=JSON.parse(sessionStorage.getItem('graphify-activity-resume')||'null');sessionStorage.removeItem('graphify-activity-resume');if(r&&Date.now()-r.at<30000)resume=r;}catch{}
function cancelMotion(){animation=null;cancelAnimationFrame(raf);raf=0;network.redraw();}
function visible(id){const n=nodesDS.get(id);return n&&!n.hidden;}
function inScope(e){const pid=document.getElementById('project-filter').value;return !pid||e.project_id===pid||e.refs.some(r=>r.project_id===pid);}
function eligible(e){return (!channel.value||channel.value===e.channel)&&inScope(e);}
function render(){
  const events=[...rows.values()].filter(eligible);
  flow.textContent=Object.entries(stages).map(([stage,label])=>`${label} ${events.filter(e=>e.stage===stage&&e.phase!=='start'&&['success','attested','pending-index'].includes(e.result)).length}`).join(' → ');
  const scroll=list.scrollTop;list.replaceChildren();const filtered=[...rows.values()].filter(eligible).sort((a,b)=>b.seq-a.seq).slice(0,80);
  if(!filtered.length)list.append(make('p','이 출처·프로젝트 범위의 활동이 없습니다.'));
  for(const e of filtered){const b=make('button',`${new Date(e.at).toLocaleTimeString()} · ${stages[e.stage]} · ${results[e.result]||e.result}`);b.type='button';b.className='activity-row';b.dataset.result=e.result;b.setAttribute('aria-pressed',String(selected===e.event_id));b.append(make('small',`${channels[e.channel]} · ${e.refs.map(r=>r.relative_path||r.lesson_id||r.project_id).join(' · ')||e.code||'반환 노드 없음'}`));b.addEventListener('click',()=>choose(e,true));list.append(b);}
  list.scrollTop=scroll;
}
function choose(e,isReplay){
  const previousSelected=selected,previousDetail=detail.textContent;
  cancelMotion();selected=e.event_id;
  const ids=e.node_ids.filter(visible), prefix=isReplay?'저장된 영수증 재생 · 지금 도구 실행 아님':'새 도구 결과 수신';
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
  if(ids.length&&!paused&&!motion.checked&&e.result!=='rejected'&&e.result!=='empty'){
    // Returned evidence nodes only. An adjacent knowledge edge is NOT a trace.
    animation={ids,start:performance.now()};
    const tick=()=>{if(!animation)return;if(performance.now()-animation.start>1400){cancelMotion();return;}network.redraw();raf=requestAnimationFrame(tick);};raf=requestAnimationFrame(tick);
  }
}
network.on('afterDrawing',ctx=>{
  if(!animation||paused||motion.checked)return;
  const t=Math.min(1,(performance.now()-animation.start)/1400), positions=network.getPositions(animation.ids);
  ctx.save();ctx.strokeStyle='#8fe2c0';ctx.fillStyle='#8fe2c0';ctx.lineWidth=3/network.getScale();
  for(const id of animation.ids){if(!visible(id)||!positions[id])continue;const p=positions[id];ctx.beginPath();ctx.arc(p.x,p.y,18+8*Math.sin(t*Math.PI),0,2*Math.PI);ctx.stroke();}
  ctx.restore();
});
pause.addEventListener('click',()=>{paused=!paused;pause.textContent=paused?'모션 재개':'모션 정지';pause.setAttribute('aria-pressed',String(paused));cancelMotion();if(!paused)drain();status.textContent=paused?'모션 정지 · 새 영수증 수신은 계속':'모션 재개 · 새 이벤트에만 짧게 표시';});
motion.addEventListener('change',cancelMotion);media.addEventListener('change',e=>{motion.checked=e.matches;cancelMotion();});
panel.addEventListener('toggle',()=>{if(!panel.open)cancelMotion();});
channel.addEventListener('change',()=>{selected=null;detail.textContent='';cancelMotion();render();});
document.addEventListener('graphify-view-changed',()=>{cancelMotion();if(selected&&!eligible(rows.get(selected))){selected=null;detail.textContent='필터가 바뀌어 이전 활동 선택을 지웠습니다.';}render();});
replay.addEventListener('click',()=>{const e=rows.get(selected);if(e)choose(e,true);else status.textContent='재생할 영수증을 먼저 선택하세요.';});
async function poll(){
  try{
    let previousLast=last;const response=await fetch('/api/activity?after='+last,{cache:'no-store'});if(!response.ok)throw Error('unavailable');
    const payload=await response.json();
    if(payload.graph_revision!==graphStamp.revision){try{sessionStorage.setItem('graphify-activity-view',JSON.stringify({project:document.getElementById('project-filter').value,channel:channel.value,follow:follow.checked,selected,position:typeof network.getViewPosition==='function'?network.getViewPosition():null,scale:typeof network.getScale==='function'?network.getScale():null}));sessionStorage.setItem('graphify-activity-resume',JSON.stringify({last_seq:last,stream_id:stream||payload.stream_id,at:Date.now()}));}catch{}location.reload();return;}
    if(stream&&stream!==payload.stream_id){rows.clear();pending=[];last=0;previousLast=0;selected=null;detail.textContent='활동 스트림 변경 · 이전 실행 상태 확인 불가';}
    stream=payload.stream_id;
    if(resume){if(resume.stream_id===stream)previousLast=resume.last_seq;resume=null;}
    const fresh=payload.events.filter(e=>!rows.has(e.event_id)&&e.seq>previousLast).sort((a,b)=>a.seq-b.seq);
    const hasNew=payload.events.some(e=>!rows.has(e.event_id));
    for(const e of payload.events){rows.set(e.event_id,e);last=Math.max(last,e.seq);}
    while(rows.size>500)rows.delete(rows.keys().next().value);
    connection.textContent=`화면 데이터 연결됨 · ${payload.config.dataset} · ${payload.config.notice||'실제 도구 호출을 자동 계측합니다. 요청이 없으면 새 활동을 만들지 않습니다.'}`;
    if(payload.truncated_before>previousLast+1&&previousLast)status.textContent='보관 경계에 따른 누락 구간 · 현재 이력만 표시';
    if(previousLast===0){const history=payload.events.filter(eligible).at(-1);if(history&&selected===null)choose(history,true);}else enqueue(fresh.filter(eligible));
    if(hasNew)render();
    const producers=(payload.producers||[]).filter(p=>!document.getElementById('project-filter').value||p.project_id===document.getElementById('project-filter').value);
    const running=producers.filter(p=>p.state==='running');
    live.textContent=(producers.length?`MCP 프로세스 연결 ${producers.length}개 · ${running.length?running.map(p=>stages[{'search_documents':'search','open_source':'source','record_learning':'record','review_learning':'canonical','acknowledge_reuse':'reuse'}[p.tool]]||p.tool).join(', ')+' 실행 중':'요청 대기'} · 마지막 연결 확인 ${new Date(payload.served_at).toLocaleTimeString()}`:'계측 MCP 연결 없음 · 저장된 이력만 표시 · 기존 앱 연결은 재시작 후 확인')+` · 효과 대기 ${pending.length} · 집계 ${aggregated} (기록은 보존)`;
  }catch{live.textContent='실시간 연결 상태를 확인할 수 없음';connection.textContent='활동 연결 실패 · 이전 영수증만 표시 · 실시간 정상으로 표시하지 않음';}
  setTimeout(poll,1500);
}
try{const saved=JSON.parse(sessionStorage.getItem('graphify-activity-view')||'null');if(saved){document.getElementById('project-filter').value=saved.project||'';channel.value=saved.channel||'';follow.checked=Boolean(saved.follow);selected=saved.selected||null;document.getElementById('project-filter').dispatchEvent(new Event('change'));if(saved.position&&saved.scale&&typeof network.moveTo==='function')network.moveTo({position:saved.position,scale:saved.scale,animation:false});}}catch{}
render();poll();
})();
