/* Project-first read-only workspace. textContent only; no conversation import. */
(function(){'use strict';
const $=id=>document.getElementById(id), make=(tag,text)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;return n;};
const {EventBuffer,EffectQueue}=GraphifyWorkspace,buffer=new EventBuffer(500),queue=new EffectQueue(20);
const UI=GraphifyUI;
const PA=GraphifyProjectActivity,activityCards=new Map(),activityPrior=new Map();
const statuses={running:'작업 중',waiting:'답변 필요',blocked:'차단됨',error:'오류',idle:'유휴',completed:'완료 보고',not_loaded:'앱에서 열리지 않음',stopped:'종료 보고',unknown:'상태 미확인'};
const stages={search:'자료 검색',source:'원문 SHA·줄 확인',record:'학습 후보 기록',canonical:'학습 조건·SHA 확인',reuse:'재사용 명시 확인'};
const channels={mcp:'자동 MCP 계측','observed-app':'작업자 관찰 전달',replay:'합성/재생 입력'};
const resultText={running:'실행 시작',success:'성공',empty:'결과 없음',rejected:'거부/오류',attested:'작업자 명시 확인','pending-index':'저장됨 · 색인 대기'};
const cards=new Map();let state=null,project=null,tab='work',folder='',selectedEvent=null,paused=false,media=matchMedia('(prefers-reduced-motion: reduce)'),effect=null,timer=null,polling=false,detailVersion=null,fileVersion=null;
let workSignature=null,timelineSignature=null,appSignature=null,evidenceOpener=null;
let selectedNode=null,selectedRelation=null,restoringRoute=false,routeSignature=null;
function currentRoute(){return {project,node:selectedNode,relation:selectedRelation,view:tab};}
function rememberRoute(){if(restoringRoute)return;const url=UI.href('/',currentRoute());if(location.pathname+location.search!==url)history.pushState(null,'',url);routeSignature=JSON.stringify(currentRoute());}
async function restoreRoute(){const r=UI.route(location.search);restoringRoute=true;project=r.project||null;tab=['work','files','knowledge','relations'].includes(r.view)?r.view:'work';selectedNode=r.node||null;selectedRelation=r.relation||null;detailVersion=null;fileVersion=null;workSignature=null;timelineSignature=null;$('evidence').hidden=true;renderSelection();restoringRoute=false;await restoreSelection();}
async function restoreSelection(){const r=currentRoute(),sig=JSON.stringify(r);if(!project||(!r.node&&!r.relation)||sig===routeSignature)return;routeSignature=sig;try{const data=await api('/api/project?project='+encodeURIComponent(project));if(JSON.stringify(currentRoute())!==sig)return;const item=r.node?data.nodes.find(n=>String(n.id)===r.node):data.relations.find(e=>String(e.relation_id)===r.relation)||PA.relationships(state.activity.events,state.projects).find(e=>e.id===r.relation);if(item)evidence(r.node?'선택한 지식':'지식 관계의 이유와 출처',item);else evidence('선택한 근거 확인 불가','현재 구조에서 이 식별자를 찾지 못했습니다. 다른 항목으로 대체하지 않습니다.');}catch(e){if(JSON.stringify(currentRoute())===sig)evidence('선택한 근거 확인 실패',e.message);}}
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
 const fields=[['무엇인가',data.title||data.label||data.meaning||data.relation||data.stage||data.agent_id||data.thread_id],['연결 이유',data.reason||data.relation_basis],['확인된 사실',data.verification||data.result||data.status||data.source_channel],['적용 조건',data.applies_to],['제외 조건',data.does_not_apply_to],['한계',data.limitations||'이 기록이 확인한 범위만 표시합니다. 검색·조회는 실제 채택이나 작업 완료를 뜻하지 않습니다.'],['원문',data.relative_path||data.original_relative_path||data.source_file],['SHA256',data.sha256||data.source_sha256],['줄',data.source_location],['원래 관찰 시각',data.observed_at||data.at]];
 const text=v=>typeof v==='string'?v:Array.isArray(v)?v.map(text).join(' · '):v&&typeof v==='object'?Object.entries(v).map(([k,x])=>k+': '+text(x)).join(' · '):String(v??'');
 let result=fields.filter(([,v])=>v!==undefined&&v!==null).map(([k,v])=>k+'\n'+text(v)).join('\n\n');
 if(Array.isArray(data.evidence||data.refs))result+='\n\n출처 근거\n'+(data.evidence||data.refs).map(r=>[r.project_id,r.relative_path||r.path,r.sha256||r.source_sha256,'줄 '+(r.line_start??'?')+'–'+(r.line_end??'?'),r.source_status].filter(Boolean).join(' · ')).join('\n');
 if(data.receipts)result+='\n\n호출 기록\n'+data.receipts.map(e=>`${e.phase} · ${e.at} · ${e.result} · ${e.event_id}`).join('\n');
 return result;
}
function evidence(title,data){evidenceOpener=document.activeElement;const scroll=$('evidence-body').scrollTop;$('evidence-title').textContent=title;$('evidence-body').textContent=readable(data);$('evidence-json').textContent=JSON.stringify(data,null,2);$('evidence-raw').open=false;$('evidence').hidden=false;$('evidence-body').scrollTop=scroll;}
function closeEvidence(){ $('evidence').hidden=true;selectedNode=null;selectedRelation=null;rememberRoute();const key=evidenceOpener?.dataset||{};const restored=[...$('sessions').children,...$('calls').children,...$('timeline').children].find(n=>(key.threadId&&n.dataset.threadId===key.threadId)||(key.callId&&n.dataset.callId===key.callId)||(key.eventId&&n.dataset.eventId===key.eventId));(restored||evidenceOpener)?.focus({preventScroll:true}); }
function row(title,subtitle,action){const b=make('button');b.type='button';b.className='row';b.append(make('strong',title),make('small',subtitle));b.addEventListener('click',action);return b;}
function save(){try{sessionStorage.setItem('xgraphify-workspace',JSON.stringify({project,tab,folder,selectedEvent,channel:$('channel').value,follow:$('follow').checked,motion:$('motion').checked}));}catch{}}
function renderProjects(){
 const query=$('project-query').value.toLocaleLowerCase();
 for(const p of state.projects){
  const a=PA.view(p);
  let b=cards.get(p.project_id);if(!b){b=make('button');b.type='button';b.className='project-row';for(let i=0;i<4;i++)b.append(make('span'));b.addEventListener('click',()=>selectProject(p.project_id));cards.set(p.project_id,b);$('projects').append(b);}
  b.hidden=!p.label.toLocaleLowerCase().includes(query)||($('active-only').checked&&!['running','waiting'].includes(a.status))||($('reply-only').checked&&!a.waiting_chats);b.dataset.projectId=p.project_id;b.dataset.status=a.status;const cells=b.children;
  cells[0].className='project-name';cells[0].textContent=p.label;
  cells[1].className='current-task';cells[1].textContent=PA.current(a);cells[1].title=PA.current(a);
  cells[2].replaceChildren(badge(a.status));
  if(a.scoped_issues)cells[2].append(make('small','개별 작업 확인 필요'));
  cells[3].className='recent';cells[3].textContent=PA.relative(p.last_activity);cells[3].title=p.last_activity?when(p.last_activity):'도구 활동 기록 없음';
 }
 renderActive();
 $('overview-note').textContent=`${state.projects.length}개 프로젝트`;
}
function renderActive(){
 let count=0;
 for(const p of state.projects){const a=PA.view(p),active=['running','waiting'].includes(a.status),signature=JSON.stringify([a.status,a.tasks,a.actions,a.scoped_issues]);
  let b=activityCards.get(p.project_id);if(!b){b=make('button');b.type='button';b.className='activity-project';b.dataset.projectId=p.project_id;b.addEventListener('click',()=>selectProject(p.project_id));activityCards.set(p.project_id,b);$('active-projects').append(b);}
  b.hidden=!active||($('reply-only').checked&&!a.waiting_chats);b.dataset.status=a.status;
  const text=[p.label,PA.status(a),PA.current(a)];
  if(b.dataset.content!==JSON.stringify(text)){b.dataset.content=JSON.stringify(text);const task=make('span',text[2]);task.className='task';b.replaceChildren(make('strong',text[0]),badge(a.status),task);}
  if(activityPrior.has(p.project_id)&&activityPrior.get(p.project_id)!==signature){b.dataset.new='true';setTimeout(()=>{b.dataset.new='false';},5000);}activityPrior.set(p.project_id,signature);
  if(!b.hidden)count++;
 }
 $('active-count').textContent=count+'개';
 $('active-title').hidden=count===0;
 $('active-empty').hidden=count>0;
 $('active-empty').textContent=!state.snapshot?.connected?'앱 상태 미연결 · 현재 작업 미확인':!state.snapshot.fresh?'앱 확인이 만료되었습니다 · 현재 작업 미확인':$('reply-only').checked?'확인된 답변 필요 작업이 없습니다.':'조회된 채팅에서 진행 중인 작업이 없습니다.';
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
function selectProject(id){project=id;selectedNode=null;selectedRelation=null;$('search-results').replaceChildren();folder='';detailVersion=null;fileVersion=null;selectedEvent=null;$('evidence').hidden=true;renderSelection();$('detail-title').focus({preventScroll:true});rememberRoute();save();}
function renderSelection(){
 $('header-graph').href=UI.href('/graph.html',{project,node:selectedNode,relation:selectedRelation,view:'project'});
 const p=state?.projects.find(p=>p.project_id===project);if(!p){project=null;$('overview').hidden=false;$('project-detail').hidden=true;return;}
 $('overview').hidden=true;$('project-detail').hidden=false;$('detail-title').textContent=p.label;
 const a=PA.view(p);$('project-status').textContent=`${PA.status(a)} · 앱 확인 ${PA.relative(a.app_observed_at||a.observed_at)}${a.counts_exact?'':' · 일부 상태 미확인'}`;
 $('project-status').title=PA.time(a)+' · '+PA.counts(a);
 $('search-scope').textContent=`${p.label} · 문서 ${p.documents}개 · 학습 ${p.lessons}개`;
 $('native-graph').href=UI.href('/graph.html',{project,node:selectedNode,relation:selectedRelation,view:'project'});
 document.querySelectorAll('[data-tab]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.tab===tab)));
 for(const name of ['work','files','knowledge','relations'])$(name+'-view').hidden=name!==tab;
 renderWork();renderRecentLessons();if(tab==='files'&&fileVersion!==project+folder)loadFiles();if(tab==='relations')loadRelations();
}
function renderWork(){
 if(!state||!project)return;
 const signature=JSON.stringify([project,$('channel').value,state.snapshot,state.sessions,buffer.stream,buffer.last]);
 if(signature===workSignature){renderTimeline();return;}workSignature=signature;
 const priorFocus=document.activeElement?.dataset||{},focusKey={threadId:priorFocus.threadId,callId:priorFocus.callId};
 const a=PA.view(state.projects.find(p=>p.project_id===project));
 $('project-agent-note').textContent=a.agent_ids.length?'참여 에이전트 · 현재 채팅 범위':'에이전트 정보 미연결';
 $('project-agents').replaceChildren();for(const agent of (state.agents||[]).filter(x=>a.agent_ids.includes(x.agent_id))){$('project-agents').append(row(agent.agent_id,statuses[agent.status]||statuses.unknown,()=>evidence('직접 관찰한 에이전트 · 현재 채팅 트리 범위',agent)));}
 $('snapshot-note').textContent=!state.snapshot.connected?'앱 상태 미연결':!state.snapshot.fresh?'기한 만료 · 현재 상태 미확인':'';
 const sessions=state.sessions.filter(s=>s.project_id===project);$('sessions').replaceChildren();
 if(!sessions.length)empty($('sessions'),'이 목록 범위에 확인된 채팅이 없습니다.');
 for(const s of sessions){const b=row(s.title,'',()=>evidence('앱이 보고한 채팅 상태',s));b.dataset.threadId=s.thread_id;b.prepend(badge(s.status));$('sessions').append(b);}
 const calls=UI.calls(buffer.timeline(project,$('channel').value),buffer.stream).slice(0,60);$('calls').replaceChildren();
 if(!calls.length)empty($('calls'),'관찰된 도구 호출이 없습니다.');
 for(const c of calls){const e=c.event,status=c.end?(e.result==='rejected'?'error':'completed'):'unknown';const b=row((stages[e.stage]||e.stage)+' · '+(resultText[e.result]||e.result),`${e.channel==='replay'?'재생 기록 · ':''}${PA.relative(e.at)}${c.partial?' · 부분 기록':''}`,()=>selectCall(c,true));b.dataset.callId=c.key;b.dataset.status=status;b.dataset.phase=e.phase;b.prepend(badge(status));$('calls').append(b);}
 for(const [key,id]of Object.entries(focusKey))if(id){const parent=key==='threadId'?$('sessions'):$('calls');for(const child of parent.children)if(child.dataset[key]===id)child.focus({preventScroll:true});}
 renderTimeline();
}
function renderTimeline(){
 const signature=JSON.stringify([project,$('channel').value,selectedEvent,buffer.stream,buffer.last,buffer.gaps,queue.aggregated]);if(signature===timelineSignature)return;timelineSignature=signature;
 const list=$('timeline'),scroll=list.scrollTop,focused=document.activeElement?.dataset?.eventId;list.replaceChildren();
 const calls=UI.calls(buffer.timeline(project,$('channel').value),buffer.stream).slice(0,120);
 if(!calls.length)empty(list,'아직 연결된 자료 활동이 없습니다.');
 for(const c of calls){const e=c.event,b=row(`${stages[e.stage]||e.stage} · ${resultText[e.result]||e.result}`,`${PA.relative(e.at)}${c.partial?' · 부분 기록':''}${c.duration===null?'':' · '+c.duration+'ms'}${e.channel==='replay'?' · 재생 기록':''}`,()=>selectCall(c,true));b.dataset.eventId=c.key;b.setAttribute('aria-pressed',String(c.receipts.some(e=>e.event_id===selectedEvent)));list.append(b);if(focused===c.key)b.focus({preventScroll:true});}
 list.scrollTop=scroll;$('retention').textContent=`최대 500 이벤트 보관 · 현재 화면 최근 120개 호출 · 누락/스트림 변경 ${buffer.gaps}회 · 효과 큐 집계 ${queue.aggregated}건. 기록은 남고 효과만 집계합니다.`;
}
function selectCall(c,replay){selectEvent(c.event,replay,c);}
function selectEvent(e,replay,call=UI.calls(buffer.timeline(null,''),buffer.stream).find(c=>c.receipts.some(r=>r.event_id===e.event_id))){
 selectedEvent=e.event_id;const meanings={search:'검색에서 발견 · 원문 열람/채택 아님',source:'허용 원문 확인 · SHA·줄 근거',record:e.duplicate?'기존 학습 후보 중복 방지':'학습 후보 기록 · 자동 검증/승격 아님',canonical:'canonical SHA·조건 조회 · 실제 채택 아님',reuse:'작업자 명시 채택 + 근거 SHA · 의미 효과 독립 검증 아님'};
 evidence((replay?'저장 기록 보기 · 원래 시각 유지':'새 도구 활동')+' / '+(stages[e.stage]||e.stage),{meaning:meanings[e.stage],source:channels[e.channel],observed_at:e.at,verification:e.stage==='reuse'?'actor-attestation-with-artifact-sha':'direct-mcp-metadata',...e,receipts:call?.receipts||[e],limitations:call?.partial?'시작 또는 결과가 없는 부분 기록입니다. 누락 시각·소요 시간을 추정하지 않습니다.':'보관 범위의 실제 시작·결과 시각만 연결합니다.',duration_ms:call?.duration??null});
 if($('follow').checked&&e.project_id&&e.project_id!==project){project=e.project_id;detailVersion=null;renderSelection();}
 renderTimeline();save();
}
function drain(){
 if(paused||document.hidden){queue.clear();return;}const e=queue.next();if(!e)return;
 effect=e;$('effects').textContent=`신규 관찰 · ${stages[e.stage]} · ${resultText[e.result]||e.result} · ${when(e.at)}`;
 if($('follow').checked)selectEvent(e,false);
 // No arbitrary graph edge or camera move. The timeline is the execution trace.
 setTimeout(()=>{effect=null;drain();},$('motion').checked?0:700);
}
function renderRecentLessons(){
 if(tab!=='knowledge')return;const events=buffer.timeline(project,'mcp').filter(e=>e.phase!=='start'&&['record','canonical','reuse'].includes(e.stage));
 const unique=new Map();for(const e of events)for(const r of e.refs||[])if(r.lesson_id&&!unique.has(r.lesson_id))unique.set(r.lesson_id,{e,r});
 const list=$('recent-lessons'),sig=JSON.stringify([...unique.keys()]);if(list.dataset.signature===sig)return;list.dataset.signature=sig;list.replaceChildren();
 if(!unique.size)empty(list,'이 수집 범위에서 학습 기록·조건 확인·명시 재사용 영수증이 없습니다.');
 for(const {e,r}of [...unique.values()].slice(0,12))list.append(row((e.duplicate?'기존 후보 중복 방지':stages[e.stage])+' · '+r.lesson_id,`${when(e.at)} · ${r.status||'상태 미확인'} · canonical 조회는 채택 아님`,async()=>{try{evidence('학습 원문·적용/제외 조건',await api('/api/lesson?id='+encodeURIComponent(r.lesson_id)+'&sha='+encodeURIComponent(r.sha256)));}catch(error){evidence('학습 원문 확인 실패',error.message);}}));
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
async function openSource(path){const owner=project;try{const r=await api('/api/source?project='+encodeURIComponent(owner)+'&path='+encodeURIComponent(path));if(project!==owner)return;evidence('원문 보기 · SHA와 줄',r);}catch(e){evidence('원문 확인 실패',e.message);}}
async function loadRelations(){
 const revision=state.activity.graph_revision,key=project+revision;if(detailVersion===key)return;detailVersion=key;
 try{const data=await api('/api/project?project='+encodeURIComponent(project));if(project+state.activity.graph_revision!==key)return;
 $('relations').replaceChildren();if(!data.relations.length)empty($('relations'),'근거가 있는 지식 관계가 없습니다.');
 for(const e of data.relations)$('relations').append(row(`${e.source_label} → ${e.target_label}`,`지식 구조 · ${e.relation||'연결'} · 실행 경로 아님`,()=>{selectedRelation=e.relation_id||null;selectedNode=null;rememberRoute();evidence('지식 관계의 이유와 출처',e);renderSelection();}));
 }catch(e){detailVersion=null;empty($('relations'),e.message);}
}
async function search(e){e.preventDefault();const p=project,q=$('knowledge-query').value.trim();if(!q)return;
 try{const data=await api('/api/search?project='+encodeURIComponent(p)+'&q='+encodeURIComponent(q)+'&candidates='+$('candidates').checked);if(p!==project)return;
 $('search-results').replaceChildren();if(!data.results.length)empty($('search-results'),'이 색인 범위에 결과가 없습니다. 전체 파일 내용 검색이 아닙니다.');
 for(const r of data.results){const b=row(r.title,`${r.kind==='lesson'?'학습 · '+r.status:'내부 문서'} · 검색에서 발견 · 열람/재사용과 구분`,async()=>{if(r.kind==='document')openSource(r.relative_path);else try{evidence('학습 보기 · 적용 조건',await api('/api/lesson?id='+encodeURIComponent(r.lesson_id)+'&sha='+encodeURIComponent(r.sha256)));}catch(e){evidence('학습 원문 확인 실패',e.message);}});$('search-results').append(b);}
 }catch(e){empty($('search-results'),e.message);}
}
async function poll(){if(polling)return;polling=true;try{
 state=await api('/api/workspace');$('ui-version').textContent='화면 '+PA.VERSION+' · 서버 '+(state.ui_version||'이전 버전');
 $('update-notice').hidden=!state.ui_version||state.ui_version===PA.VERSION;
 if(!$('update-notice').hidden){$('update-notice').replaceChildren(make('span','새 화면을 사용할 수 있습니다.'));const link=make('a','업데이트 열기');link.href=location.pathname+location.search;link.target='_blank';link.rel='noopener';$('update-notice').append(link);}
 const update=buffer.ingest(state.activity),snap=state.snapshot;
 UI.paintObservation($('connection'),snap,!paused&&!$('motion').checked&&!document.hidden);
 const last=state.activity.events.filter(e=>e.channel==='mcp').map(e=>e.at).sort().pop();
 $('data-times').textContent=`서버 수신 ${when(state.served_at)} / 앱 확인 ${when(snap.observed_at)} / 최근 도구 활동 ${when(last)} / MCP 연결 ${state.activity.producers.length}개 · 에이전트 인원 아님`;
 $('scope').textContent=state.scope;
 $('collection-status').replaceChildren(...(state.collection||[]).map(c=>make('p',`${c.name}: ${c.mode} · ${c.reason}`)));
 if(update.reset){queue.clear();detailVersion=null;}
 queue.add((document.hidden?[]:update.fresh).filter(e=>!project||e.project_id===project));if(!effect)drain();
 renderProjects();renderAppSync();renderSelection();restoreSelection();save();
 }catch(e){if(state){state={...state,snapshot:{...state.snapshot,fresh:false,fetch_error:true},projects:state.projects.map(p=>({...p,status:'unknown',activity:{...PA.view(p),status:'unknown',label:'현재 상태 확인 불가 · 서버 연결 실패',running_chats:null,waiting_chats:null,running_calls:0,tasks:[],actions:[]}})),calls:state.calls.map(c=>({...c,status:c.status==='running'?'unknown':c.status}))};renderProjects();renderSelection();renderAppSync();}if(state)UI.paintObservation($('connection'),state.snapshot,false);else $('connection').textContent='조회 실패 · 현재 상태 확인 불가';$('project-status').textContent='확인 불가 · 마지막 성공 시점의 저장된 기록';for(const b of document.querySelectorAll('.badge[data-status="running"]')){b.dataset.status='unknown';b.textContent=statuses.unknown;}}
 finally{polling=false;clearTimeout(timer);timer=setTimeout(poll,1500);}}
$('back').addEventListener('click',()=>{project=null;selectedNode=null;selectedRelation=null;renderSelection();$('project-query').focus();rememberRoute();save();});$('refresh').addEventListener('click',()=>{fileVersion=null;detailVersion=null;poll();});$('project-query').addEventListener('input',()=>{if(state)renderProjects();});['active-only','reply-only'].forEach(id=>$(id).addEventListener('change',()=>renderProjects()));
document.querySelectorAll('[data-tab]').forEach(b=>b.addEventListener('click',()=>{tab=b.dataset.tab;renderSelection();rememberRoute();save();}));
$('channel').addEventListener('change',()=>{queue.clear();renderWork();save();});$('follow').addEventListener('change',save);$('search-form').addEventListener('submit',search);
$('close-evidence').addEventListener('click',closeEvidence);
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!$('evidence').hidden){e.preventDefault();closeEvidence();}});
function togglePause(){paused=!paused;document.body.classList.toggle('motion-paused',paused);$('pause').setAttribute('aria-pressed',String(paused));$('pause').textContent=paused?'효과 재개':'효과 정지';$('overview-pause').setAttribute('aria-pressed',String(paused));$('overview-pause').textContent=paused?'효과 재개':'효과 정지';if(paused)queue.clear();if(!paused)drain();}
$('pause').addEventListener('click',togglePause);$('overview-pause').addEventListener('click',togglePause);
document.addEventListener('visibilitychange',()=>{queue.clear();});
try{const old=JSON.parse(sessionStorage.getItem('xgraphify-workspace')||'null');if(old){project=old.project;tab=['work','files','knowledge','relations'].includes(old.tab)?old.tab:'work';folder=old.folder||'';selectedEvent=old.selectedEvent;$('channel').value=old.channel||'';$('follow').checked=Boolean(old.follow);$('motion').checked=old.motion??media.matches;motion();}}catch{}
const initial=UI.route(location.search);if(location.search){project=initial.project||null;tab=['work','files','knowledge','relations'].includes(initial.view)?initial.view:'work';selectedNode=initial.node||null;selectedRelation=initial.relation||null;}
window.addEventListener('popstate',restoreRoute);window.addEventListener('pagehide',()=>UI.saveView(sessionStorage,UI.href(location.pathname,UI.route(location.search)),{scroll:window.scrollY}));
poll();})();
