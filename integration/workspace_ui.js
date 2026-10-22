/* Project-first read-only workspace. textContent only; no conversation import. */
(function(){'use strict';
const $=id=>document.getElementById(id), make=(tag,text)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;return n;};
const {EventBuffer,EffectQueue}=GraphifyWorkspace,buffer=new EventBuffer(500),queue=new EffectQueue(20);
const statuses={running:'작업 중 · 앱/도구 보고',waiting:'사용자 입력 대기',blocked:'차단됨',error:'오류',idle:'유휴',completed:'완료 보고',not_loaded:'로드되지 않음',stopped:'종료 보고',unknown:'확인 불가'};
const stages={search:'자료 검색',source:'원문 SHA·줄 확인',record:'학습 후보 기록',canonical:'학습 조건·SHA 확인',reuse:'재사용 명시 확인'};
const channels={mcp:'자동 MCP 계측','observed-app':'작업자 관찰 전달',replay:'합성/재생 입력'};
const resultText={running:'실행 시작',success:'성공',empty:'결과 없음',rejected:'거부/오류',attested:'작업자 명시 확인','pending-index':'저장됨 · 색인 대기'};
const cards=new Map();let state=null,project=null,tab='work',folder='',selectedEvent=null,paused=false,media=matchMedia('(prefers-reduced-motion: reduce)'),effect=null,timer=null,polling=false,detailVersion=null,fileVersion=null;
let workSignature=null,timelineSignature=null,appSignature=null,evidenceOpener=null;
const coverageText={missing:'앱 상태 수집 미연결','expired':'앱 스냅샷 만료','not-in-page':'조회된 앱 목록에 없음','partial-status':'일부 채팅 상태 미확인','observed-subset':'조회된 채팅 범위'};
function sessionCount(p){return p.running_sessions==null||p.waiting_sessions==null?'채팅 진행·대기 수 확인 불가':`관찰된 채팅 ${p.running_sessions} 진행 · ${p.waiting_sessions} 입력 대기`;}
function coverage(p){return (coverageText[p.session_coverage]||'조회된 채팅 범위')+(p.observed_sessions?' · '+p.observed_sessions+'개 채팅':'');}
$('motion').checked=media.matches;
function motion(){document.body.classList.toggle('reduced',$('motion').checked);}
motion();media.addEventListener('change',e=>{$('motion').checked=e.matches;motion();});$('motion').addEventListener('change',motion);
function when(t){return t?new Date(t).toLocaleString('ko-KR'):'확인 없음';}
function badge(status){const n=make('span',statuses[status]||statuses.unknown);n.className='badge';n.dataset.status=status;return n;}
function empty(parent,text){parent.replaceChildren(make('p',text));parent.firstChild.className='empty';}
async function api(path){const r=await fetch(path,{cache:'no-store'});if(!r.ok)throw Error(r.status===409?'색인 SHA와 원문이 다릅니다. 최신 확인으로 표시하지 않습니다.':'조회 실패 ('+r.status+')');return r.json();}
function readable(data){
 if(typeof data==='string')return data;
 if(typeof data.text==='string')return `원문: ${data.relative_path||'허용 문서'}\nSHA256: ${data.sha256}\n줄: ${data.line_start??'?'}–${data.line_end??'?'}\n\n${data.text}`;
 if(data.lesson_id&&data.body)return `학습: ${data.lesson_id}\n상태: ${data.status} · 조회는 재사용이 아닙니다\nSHA256: ${data.sha256}\n\n증상\n${data.body.symptom}\n\n원인\n${data.body.cause}\n\n해결\n${data.body.resolution}\n\n적용 조건\n${JSON.stringify(data.applies_to,null,2)}\n\n제외 조건\n${JSON.stringify(data.does_not_apply_to,null,2)}\n\n검증과 한계\n${JSON.stringify(data.verification,null,2)}`;
 return JSON.stringify(data,null,2);
}
function evidence(title,data){if($('evidence').hidden)evidenceOpener=document.activeElement;$('evidence-title').textContent=title;$('evidence-body').textContent=readable(data);$('evidence').hidden=false;$('evidence-body').focus({preventScroll:false});}
function closeEvidence(){ $('evidence').hidden=true;evidenceOpener?.focus({preventScroll:true}); }
function row(title,subtitle,action){const b=make('button');b.type='button';b.className='row';b.append(make('strong',title),make('small',subtitle));b.addEventListener('click',action);return b;}
function save(){try{sessionStorage.setItem('xgraphify-workspace',JSON.stringify({project,tab,folder,selectedEvent,channel:$('channel').value,follow:$('follow').checked,motion:$('motion').checked}));}catch{}}
function renderProjects(){
 const query=$('project-query').value.toLocaleLowerCase();
 for(const p of state.projects){
  let b=cards.get(p.project_id);if(!b){b=make('button');b.type='button';b.className='project-row';for(let i=0;i<4;i++)b.append(make('span'));b.addEventListener('click',()=>selectProject(p.project_id));cards.set(p.project_id,b);$('projects').append(b);}
  b.hidden=!p.label.toLocaleLowerCase().includes(query);const cells=b.children;
  cells[0].className='project-name';cells[0].textContent=p.label;
  cells[1].replaceChildren(badge(p.status),make('small',coverage(p)),make('small',p.last_status_check?'앱 확인 '+when(p.last_status_check):'앱 확인 시각 없음'));
  cells[2].textContent=sessionCount(p);
  cells[2].append(make('small',`계측 도구 ${p.running_mcp_calls} 실행 · MCP 연결 ${p.mcp_processes} · 에이전트 수 확인 불가`));
  cells[3].textContent=`원본 문서 ${p.documents} · 학습 ${p.lessons}`;cells[3].append(make('small',`그래프 문서·구간 노드 ${p.document_nodes??'확인 불가'}개`),make('small','최근 MCP 활동 '+when(p.last_activity)));
 }
 $('overview-note').textContent=`등록 ${state.projects.length}개 프로젝트 · 원본 문서 ${state.knowledge_counts?.documents??'확인 불가'}개(고유 허용 경로) · 채팅 수는 조회된 일부 범위이며 미수집은 0건이 아닙니다.`;
}
function renderAppSync(){
 const signature=JSON.stringify([state.snapshot,state.sessions,state.agents]);if(signature===appSignature)return;appSignature=signature;
 const snap=state.snapshot,automatic=snap.collection_mode==='app-heartbeat';
 const positions=['app-sessions','app-changes'].map(id=>[id,$(id).scrollTop]);
 $('app-sync-title').textContent=`앱 도구로 조회된 채팅 ${state.sessions.length}개 · 전체 앱 범위 미보장`;
 $('app-sync-note').textContent=`${automatic?'5분 주기 자동 조회':'명시적 조회 스냅샷'} · ${when(snap.observed_at)} · ${snap.fresh?'유효한 관찰':'만료/미연결: 현재 상태 확인 불가'} · 고정 채팅 + 최근 최대 50개. 목록 밖의 채팅을 완료나 0건으로 세지 않습니다.`;
 $('app-sessions').replaceChildren();if(!state.sessions.length)empty($('app-sessions'),'조회된 앱 채팅이 없습니다.');
 for(const s of state.sessions){const n=make('p');n.className='metadata-row';n.append(make('strong',s.title||s.thread_id),badge(s.status),make('small',`${s.project_label||state.projects.find(p=>p.project_id===s.project_id)?.label||'미연결 프로젝트'} · ${s.source_kind||'codex'} · ${s.thread_id}${s.collector_self_observation?' · 수집기 자신의 실행: 사용자 작업 상태 미확인':''}`));$('app-sessions').append(n);}
 $('agent-scope').textContent=`list_agents가 반환한 현재 채팅 트리만 표시합니다. 다른 채팅의 에이전트·역할은 확인 불가입니다. ${snap.agent_scope_thread_id||''}`;
 $('app-agents').replaceChildren();if(!state.agents?.length)empty($('app-agents'),'실제 에이전트 상태 미수집');
 for(const a of state.agents||[]){const n=make('p');n.className='metadata-row';n.append(make('strong',a.agent_id),badge(a.status),make('small',`현재 채팅 트리 · 역할 미지정 · ${when(a.observed_at)}${a.collector_self_observation?' · 수집기 자신의 실행: 사용자 작업 상태 미확인':''}`));$('app-agents').append(n);}
 const changes=(snap.changes||[]).slice(-30).reverse();$('app-changes').replaceChildren();if(!changes.length)empty($('app-changes'),'아직 관찰된 상태 차이가 없습니다.');
 for(const c of changes){const n=make('p');n.className='metadata-row';const title=c.kind==='chat'?state.sessions.find(s=>s.thread_id===c.identity)?.title:null;n.append(make('strong',`${c.kind==='agent'?'에이전트':'채팅'} ${title||c.identity}`),make('span',`${statuses[c.from]||statuses.unknown} → ${statuses[c.to]||statuses.unknown}`),make('small',`${when(c.previous_observed_at)} ~ ${when(c.observed_at)} 사이 관찰 · 정확한 전환 시각 아님`));$('app-changes').append(n);}
 for(const [id,position] of positions)$(id).scrollTop=position;
}
function selectProject(id){project=id;$('search-results').replaceChildren();folder='';detailVersion=null;fileVersion=null;selectedEvent=null;$('evidence').hidden=true;renderSelection();$('detail-title').focus();save();}
function renderSelection(){
 const p=state?.projects.find(p=>p.project_id===project);if(!p){project=null;$('overview').hidden=false;$('project-detail').hidden=true;return;}
 $('overview').hidden=true;$('project-detail').hidden=false;$('detail-title').textContent=p.label;
 $('project-status').textContent=`${statuses[p.status]} · ${coverage(p)} · ${sessionCount(p)} · 실제 에이전트 미연결`;
 $('search-scope').textContent=p.label+' 내부의 허용 문서·학습만 검색합니다. 원본 문서 '+p.documents+'개, 그래프 구간 노드와 구분합니다.';
 $('native-graph').href='/graph.html?project='+encodeURIComponent(project);
 document.querySelectorAll('[data-tab]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.tab===tab)));
 for(const name of ['work','files','knowledge','relations'])$(name+'-view').hidden=name!==tab;
 renderWork();if(tab==='files'&&fileVersion!==project+folder)loadFiles();if(tab==='relations')loadRelations();
}
function renderWork(){
 if(!state||!project)return;
 const signature=JSON.stringify([project,$('channel').value,state.snapshot,state.sessions,state.calls.map(c=>[c.event_id,c.status])]);
 if(signature===workSignature){renderTimeline();return;}workSignature=signature;
 $('snapshot-note').textContent=state.snapshot.connected?`앱 목록 스냅샷 · ${when(state.snapshot.observed_at)} 확인 · ${state.snapshot.fresh?(state.snapshot.ttl_seconds||120)+'초 유효 범위':'기한 만료: 현재 상태 확인 불가'} · 역할 미지정 · ${state.snapshot.collection_mode==='app-heartbeat'?'앱 자동화가 5분마다 다시 조회합니다.':'새 앱 상태는 Codex에서 스냅샷을 다시 조회해야 합니다.'}`:'앱 채팅 상태 수집 미연결 · 도구 호출은 아래에서 별도 표시';
 const sessions=state.sessions.filter(s=>s.project_id===project);$('sessions').replaceChildren();
 if(!sessions.length)empty($('sessions'),'이 목록 범위에 확인된 채팅이 없습니다.');
 for(const s of sessions){const b=row(s.title,`${statuses[s.status]} · 역할 미지정 · ${when(s.observed_at)} 스냅샷`,()=>evidence('앱이 보고한 채팅 상태',s));b.prepend(badge(s.status));$('sessions').append(b);}
 const calls=state.calls.filter(c=>c.project_id===project&&(!$('channel').value||c.source_channel===$('channel').value)).slice(0,60);$('calls').replaceChildren();
 if(!calls.length)empty($('calls'),'관찰된 도구 호출이 없습니다.');
 for(const c of calls){const e=c.event;const b=row(c.title,`${c.historical?'저장 관찰/재생 · ':''}${statuses[c.status]} · 역할 미지정 · ${when(c.observed_at)}`,()=>selectEvent(e,true));b.dataset.status=c.status;b.dataset.phase=e.phase;b.prepend(badge(c.status));$('calls').append(b);}
 renderTimeline();
}
function renderTimeline(){
 const signature=JSON.stringify([project,$('channel').value,selectedEvent,buffer.stream,buffer.last,buffer.gaps,queue.aggregated]);if(signature===timelineSignature)return;timelineSignature=signature;
 const list=$('timeline'),scroll=list.scrollTop,focused=document.activeElement?.dataset?.eventId;list.replaceChildren();
 const events=buffer.timeline(project,$('channel').value).slice(0,120);
 if(!events.length)empty(list,'이 프로젝트의 Graphify 계측 범위에 활동이 없습니다. 일반 코딩·테스트는 수집 미연결입니다.');
 for(const e of events){const b=row(`${stages[e.stage]||e.stage} · ${resultText[e.result]||e.result}`,`${channels[e.channel]||e.channel} · ${when(e.at)}${e.duplicate?' · 기존 후보 중복 방지':''}`,()=>selectEvent(e,true));b.dataset.eventId=e.event_id;b.setAttribute('aria-pressed',String(e.event_id===selectedEvent));list.append(b);if(focused===e.event_id)b.focus({preventScroll:true});}
 list.scrollTop=scroll;$('retention').textContent=`최대 500 이벤트 보관 · 현재 화면 최근 120개 · 누락/스트림 변경 ${buffer.gaps}회 · 효과 큐 집계 ${queue.aggregated}건. 기록은 남고 효과만 집계합니다.`;
}
function selectEvent(e,replay){
 selectedEvent=e.event_id;const meanings={search:'검색에서 발견 · 원문 열람/채택 아님',source:'허용 원문 확인 · SHA·줄 근거',record:e.duplicate?'기존 학습 후보 중복 방지':'학습 후보 기록 · 자동 검증/승격 아님',canonical:'canonical SHA·조건 조회 · 실제 채택 아님',reuse:'작업자 명시 채택 + 근거 SHA · 의미 효과 독립 검증 아님'};
 evidence((replay?'저장 기록 보기 · 원래 시각 유지':'새 도구 활동')+' / '+(stages[e.stage]||e.stage),{meaning:meanings[e.stage],source:channels[e.channel],observed_at:e.at,verification:e.stage==='reuse'?'actor-attestation-with-artifact-sha':'direct-mcp-metadata',...e});
 if($('follow').checked&&e.project_id&&e.project_id!==project){project=e.project_id;detailVersion=null;renderSelection();}
 renderTimeline();save();
}
function drain(){
 if(paused)return;const e=queue.next();if(!e)return;
 effect=e;$('effects').textContent=`신규 관찰 · ${stages[e.stage]} · ${resultText[e.result]||e.result} · ${when(e.at)}`;
 if($('follow').checked)selectEvent(e,false);
 // No arbitrary graph edge or camera move. The timeline is the execution trace.
 setTimeout(()=>{effect=null;drain();},$('motion').checked?0:700);
}
async function loadFiles(){
 const key=project+folder;fileVersion=key;try{
  const data=await api('/api/files?project='+encodeURIComponent(project)+'&folder='+encodeURIComponent(folder));if(project+folder!==key)return;
  $('file-note').textContent=`${when(data.observed_at)} 확인 · ${data.entries.length}개${data.truncated?' · 보관/페이지 한도에 따라 일부 생략':''} · ${data.git_metadata_available?'Git tracked 목록':'Git 정보 없음: 기존 허용 문서 목록만 표시'} · 변경 주체 확인 불가`;
  $('folders').replaceChildren(make('span',folder||'프로젝트 루트'));
  if(folder){const up=make('button','상위 폴더');up.type='button';up.addEventListener('click',()=>{folder=folder.split('/').slice(0,-1).join('/');fileVersion=null;loadFiles();save();});$('folders').append(up);}
  $('files').replaceChildren();if(!data.entries.length)empty($('files'),'이 안전 범위에 표시할 파일이 없습니다. 숨김 경로는 제외하며, 자료와 학습에서 허용 문서를 검색할 수 있습니다.');
  for(const f of data.entries)$('files').append(row((f.kind==='folder'?'▸ ':'')+f.name,f.kind==='folder'?'폴더 열기':`${f.evidence_state}${f.git_changed?' · Git 변경 근거 있음(주체 미상)':''} · ${f.bytes} bytes`,()=>{if(f.kind==='folder'){folder=f.path;fileVersion=null;loadFiles();save();}else if(f.indexed)openSource(f.path);else evidence('파일 목록 메타데이터만 확인',f);}));
 }catch(e){fileVersion=null;empty($('files'),e.message);}
}
async function openSource(path){try{const r=await api('/api/source?project='+encodeURIComponent(project)+'&path='+encodeURIComponent(path));evidence('원문 SHA 확인 · HTTP 읽기 (앱 도구 영수증 아님)',r);}catch(e){evidence('원문 확인 실패',e.message);}}
async function loadRelations(){
 const revision=state.activity.graph_revision,key=project+revision;if(detailVersion===key)return;detailVersion=key;
 try{const data=await api('/api/project?project='+encodeURIComponent(project));if(project+state.activity.graph_revision!==key)return;
 $('relations').replaceChildren();if(!data.relations.length)empty($('relations'),'근거가 있는 지식 관계가 없습니다.');
 for(const e of data.relations)$('relations').append(row(`${e.source_label} → ${e.target_label}`,`지식 구조 · ${e.relation||'연결'} · 실행 경로 아님`,()=>evidence('지식 관계의 이유와 출처',e)));
 }catch(e){detailVersion=null;empty($('relations'),e.message);}
}
async function search(e){e.preventDefault();const p=project,q=$('knowledge-query').value.trim();if(!q)return;
 try{const data=await api('/api/search?project='+encodeURIComponent(p)+'&q='+encodeURIComponent(q)+'&candidates='+$('candidates').checked);if(p!==project)return;
 $('search-results').replaceChildren();if(!data.results.length)empty($('search-results'),'이 색인 범위에 결과가 없습니다. 전체 파일 내용 검색이 아닙니다.');
 for(const r of data.results){const b=row(r.title,`${r.kind==='lesson'?'학습 · '+r.status:'내부 문서'} · 검색에서 발견 · 열람/재사용과 구분`,async()=>{if(r.kind==='document')openSource(r.relative_path);else try{evidence('학습 원문·적용/제외 조건 · 조회는 재사용이 아님',await api('/api/lesson?id='+encodeURIComponent(r.lesson_id)+'&sha='+encodeURIComponent(r.sha256)));}catch(e){evidence('학습 원문 확인 실패',e.message);}});$('search-results').append(b);}
 }catch(e){empty($('search-results'),e.message);}
}
async function poll(){if(polling)return;polling=true;try{
 state=await api('/api/workspace');const update=buffer.ingest(state.activity);
 $('connection').textContent=`서버 연결 정상 · MCP 프로세스 ${state.activity.producers.length}개 (에이전트 수 아님)`;
 const last=state.activity.events.filter(e=>e.channel==='mcp').map(e=>e.at).sort().pop();
 $('data-times').textContent=`서버 수신 ${when(state.served_at)} / 앱 도구 확인 ${when(state.snapshot.observed_at)} / 최근 MCP 활동 ${when(last)}`;
 $('scope').textContent=state.scope;
 $('collection-status').replaceChildren(...(state.collection||[]).map(c=>make('p',`${c.name}: ${c.mode} · ${c.reason}`)));
 if(update.reset){queue.clear();selectedEvent=null;detailVersion=null;}
 queue.add(update.fresh.filter(e=>!project||e.project_id===project));if(!effect)drain();
 renderProjects();renderAppSync();renderSelection();save();
 }catch(e){$('connection').textContent='데이터 연결 실패 · 현재 상태 확인 불가 · 이전 기록만 표시';$('project-status').textContent='확인 불가 · 마지막 성공 시점의 저장된 기록';for(const b of document.querySelectorAll('.badge[data-status="running"]')){b.dataset.status='unknown';b.textContent=statuses.unknown;}}
 finally{polling=false;clearTimeout(timer);timer=setTimeout(poll,1500);}}
$('back').addEventListener('click',()=>{project=null;renderSelection();$('project-query').focus();save();});$('refresh').addEventListener('click',()=>{fileVersion=null;detailVersion=null;poll();});$('project-query').addEventListener('input',()=>{if(state)renderProjects();});
document.querySelectorAll('[data-tab]').forEach(b=>b.addEventListener('click',()=>{tab=b.dataset.tab;renderSelection();save();}));
$('channel').addEventListener('change',()=>{queue.clear();renderWork();save();});$('follow').addEventListener('change',save);$('search-form').addEventListener('submit',search);
$('close-evidence').addEventListener('click',closeEvidence);
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!$('evidence').hidden){e.preventDefault();closeEvidence();}});
$('pause').addEventListener('click',()=>{paused=!paused;document.body.classList.toggle('motion-paused',paused);$('pause').setAttribute('aria-pressed',String(paused));$('pause').textContent=paused?'효과 재개':'효과 정지';if(!paused)drain();});
try{const old=JSON.parse(sessionStorage.getItem('xgraphify-workspace')||'null');if(old){project=old.project;tab=['work','files','knowledge','relations'].includes(old.tab)?old.tab:'work';folder=old.folder||'';selectedEvent=old.selectedEvent;$('channel').value=old.channel||'';$('follow').checked=Boolean(old.follow);$('motion').checked=old.motion??media.matches;motion();}}catch{}
poll();})();
