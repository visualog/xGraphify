/* Display-only project state. Knowledge facts and identity colors stay intact. */
(function(){'use strict';
const G=GraphifyGraph,PA=GraphifyProjectActivity,S=GraphifySupervision,make=(tag,text)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;return n;};
const panel=make('section');panel.id='project-activity-panel';panel.setAttribute('aria-label','활동 중인 프로젝트');
const head=make('div');head.className='graph-activity-head';head.append(make('h2','지식 그래프'));
const home=make('a','프로젝트 상황판 ↗');home.href='/';head.append(home);panel.append(head);
const version=make('p');version.id='graph-ui-version';panel.append(version);
const notice=make('p');notice.id='graph-update-notice';notice.hidden=true;panel.append(notice);
const tools=make('div');tools.className='activity-controls';
const activeLabel=make('label'),only=make('input');only.type='checkbox';only.id='graph-active-only';activeLabel.append(only,make('span',' 활동 중만 보기'));
const replyLabel=make('label'),reply=make('input');reply.type='checkbox';reply.id='graph-reply-only';replyLabel.append(reply,make('span',' 답변 필요'));
const pause=make('button','효과 정지');pause.type='button';pause.id='project-motion-pause';pause.setAttribute('aria-pressed','false');
const reduceLabel=make('label'),reduce=make('input');reduce.type='checkbox';reduce.id='project-reduce-motion';const media=matchMedia('(prefers-reduced-motion: reduce)');reduce.checked=media.matches;reduceLabel.append(reduce,make('span',' 모션 줄이기'));
tools.append(activeLabel,replyLabel,pause,reduceLabel);panel.append(tools);
const cards=make('div');cards.id='graph-active-projects';const note=make('p');note.id='graph-observation-note';panel.append(note);document.body.append(panel);
const sheet=make('style');sheet.textContent=`
#project-activity-panel{position:fixed;z-index:5;top:12px;left:12px;width:calc(100vw - 400px);max-height:34vh;overflow:auto;padding:14px;box-sizing:border-box;background:var(--panel);color:var(--text);border:1px solid var(--border);border-radius:9px;font-size:12px;box-shadow:0 4px 20px #0002}#project-activity-panel h2{font-size:16px;margin:0}.graph-activity-head{display:flex;align-items:center;justify-content:space-between;gap:12px}.graph-activity-head a,#project-activity-panel a{color:#5da7e3}#project-activity-panel p{font-size:11px;color:var(--text-2);margin:7px 0}#graph-active-projects{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,260px),1fr));gap:8px}.graph-project-card{border:1px solid #397bb5;border-left:4px solid #397bb5;border-radius:6px;padding:10px;background:var(--bg);color:var(--text);text-align:left;font:inherit;cursor:pointer;overflow-wrap:anywhere}.graph-project-card strong{display:block;font-size:15px}.graph-project-card span{display:block;line-height:1.7;font-size:11px}.graph-project-card[data-status=waiting]{border-color:#cf8d32}.graph-project-card[aria-pressed=true]{outline:2px solid #6ca9dc;outline-offset:2px}button:focus-visible,a:focus-visible,input:focus-visible,select:focus-visible{outline:3px solid #77bbec;outline-offset:3px}#project-state-detail{margin-top:10px;padding-top:8px;border-top:1px solid var(--border);line-height:1.7}#project-state-detail a{color:#6aaee5}.project-legend-item small{margin-left:auto;color:var(--text-2);font-size:10px}#graph-update-notice{border:1px solid #c28e43;padding:9px}#graph canvas{outline-offset:-3px}
@media(max-width:760px){#project-activity-panel{position:static;width:auto;max-height:380px;margin:8px;order:0}body #graph{order:1;height:48vh;min-height:330px}#activity-panel{order:2}body #sidebar{order:3;max-width:100%;width:100%;height:auto}.graph-activity-head{align-items:flex-start;flex-wrap:wrap}#project-activity-panel .activity-controls{gap:12px}#project-legend-wrap{max-height:260px}#graph-active-projects{grid-template-columns:1fr}}
`;document.head.append(sheet);
const buttons=new Map(),prior=new Map(),doneUntil=new Map(),anchors=new Map();let payload=null,paused=false,raf=0,effect=null,selected=null,timer=0,polling=false,graphChanged=false,baseNodes=new Map(),baseEdges=new Map(),relationRows=[],relationButtons=new Map(),selectedRelation=null;
const color=s=>({running:'#4b9ad7',waiting:'#e3a33d',completed:'#69bda2',idle:'#8b9da8',not_loaded:'#8b9da8',stopped:'#8b9da8',unknown:'#9ba2ab'}[s]||'#9ba2ab');
function projectNodes(pid){return [...G.nodeMeta.values()].filter(n=>n.kind==='project'&&G.projectsFor(n).includes(pid));}
function ensureAnchors(){for(const p of payload.projects){if(projectNodes(p.project_id).length)continue;const members=[...G.nodeMeta.values()].filter(n=>G.projectsFor(n).includes(p.project_id)),pos=network.getPositions(members.map(n=>n.id)),points=Object.values(pos);const id='display-project:'+p.project_id,index=payload.projects.indexOf(p);const node={id,label:p.label,kind:'project',project_id:p.project_id,display_only:true};
 G.nodeMeta.set(id,node);const raw={id,label:p.label,shape:'box',physics:false,x:points.length?points.reduce((v,p)=>v+p.x,0)/points.length:120*(index%6),y:points.length?points.reduce((v,p)=>v+p.y,0)/points.length:100*Math.floor(index/6)};RAW_NODES.push(raw);nodesDS.add(raw);anchors.set(p.project_id,id);
}}
const graphHost=document.getElementById('graph'),supervisionChips=new Map();
if(getComputedStyle(graphHost).position==='static')graphHost.style.position='relative';
function placeSupervisionChips(){
 const visible=new Set();
 for(const p of payload?.projects||[]){
  if(!p.supervision)continue;
  const node=projectNodes(p.project_id).find(n=>!nodesDS.get(n.id)?.hidden);
  if(!node)continue;
  const b=network.getBoundingBox(node.id),point=network.canvasToDOM({x:(b.left+b.right)/2,y:b.bottom});
  if(point.x<30||point.x>graphHost.clientWidth-30||point.y<0||point.y>graphHost.clientHeight-28)continue;
  visible.add(p.project_id);
  let chip=supervisionChips.get(p.project_id);
  if(!chip){
   chip=make('button');chip.type='button';chip.className='supervision-chip graph-supervision-chip';
   chip.addEventListener('click',()=>{openProject(p.project_id);document.querySelector('#graph-supervision h3')?.focus();});
   supervisionChips.set(p.project_id,chip);graphHost.append(chip);
  }
  const label=S.caption(p.supervision);
  if(chip.textContent!==label){chip.textContent=label;chip.setAttribute('aria-label',p.label+' · '+label+' 상세 보기');}
  chip.style.left=point.x+'px';chip.style.top=(point.y+6)+'px';chip.hidden=false;
 }
 for(const [id,chip] of supervisionChips)if(!visible.has(id))chip.hidden=true;
}
function scopeProjects(){return payload?.projects.filter(p=>!G.projectFilter.value||p.project_id===G.projectFilter.value)||[];}
function allowedByActivity(p){const a=PA.view(p);return (!only.checked||['running','waiting'].includes(a.status))&&(!reply.checked||a.waiting_chats>0);}
function maskActivity(refreshBase=false){if(!payload)return;if(refreshBase||!baseNodes.size){baseNodes=new Map(nodesDS.get().map(n=>[n.id,Boolean(n.hidden)]));baseEdges=new Map(edgesDS.get().map(e=>[e.id,Boolean(e.hidden)]));}
 const filter=only.checked||reply.checked,pids=new Set(payload.projects.filter(allowedByActivity).map(p=>p.project_id));
 nodesDS.update(nodesDS.get().map(n=>({id:n.id,hidden:baseNodes.get(n.id)||(filter&&!G.projectsFor(G.nodeMeta.get(String(n.id))).some(p=>pids.has(p)))})));
 edgesDS.update(edgesDS.get().map(e=>({id:e.id,hidden:baseEdges.get(e.id)||nodesDS.get(e.from)?.hidden||nodesDS.get(e.to)?.hidden})));
 if(selected&&!projectNodes(selected).some(n=>!nodesDS.get(n.id)?.hidden)){selected=null;network.unselectAll();document.getElementById('info-content').replaceChildren(make('p','현재 활동 필터에서 프로젝트를 선택하세요.'));}
 effect=null;updateMotion();network.redraw();}
function applyActivityFilter(){G.applyView(false);maskActivity(true);}
function openProject(pid){selected=pid;G.showProject(pid);renderDetail();renderCards();}
function renderDetail(){if(!payload||!selected)return;const p=payload.projects.find(p=>p.project_id===selected);if(!p)return;let d=document.getElementById('project-state-detail');if(!d){d=make('section');d.id='project-state-detail';document.getElementById('info-content').prepend(d);}const a=PA.view(p),parts=[PA.status(a),PA.current(a),PA.relative(a.app_observed_at||a.observed_at)];const sig=JSON.stringify([parts,a.agent_ids,a.running_chats,a.waiting_chats,a.running_calls]);if(d.dataset.signature===sig){const supervisor=d.querySelector('#graph-supervision');if(supervisor)S.render(supervisor,p.supervision);return;}d.dataset.signature=sig;d.replaceChildren(make('strong',parts[0]),make('p',parts[1]),make('p','앱 확인 '+parts[2]));
 const details=make('details');details.append(make('summary','상태와 수집 정보'),make('p',PA.counts(a)),make('p',PA.time(a)),make('p',a.agent_note),make('p',a.attribution_note));if(a.agent_ids.length)details.append(make('p','현재 채팅의 에이전트: '+a.agent_ids.join(' · ')));d.append(details);const supervisor=make('section');supervisor.id='graph-supervision';S.render(supervisor,p.supervision);d.append(supervisor);const link=make('a','작업·자료·학습 보기 →');link.href='/?project='+encodeURIComponent(p.project_id);d.append(link);}
function renderCards(){if(!payload)return;for(const p of payload.projects){const a=PA.view(p);const b=document.querySelector(`.project-legend-item[data-project-id="${p.project_id}"]`);if(b){b.dataset.status=a.status;b.hidden=!allowedByActivity(p);b.setAttribute('aria-pressed',String(G.projectFilter.value===p.project_id));const small=b.querySelector('small');if(small)small.textContent=PA.status(a)+(p.supervision?' · '+S.caption(p.supervision):'');b.title=p.label+' · '+PA.status(a)+' · '+PA.current(a);}}
 renderRelationships();
 note.textContent=!payload.snapshot?.connected?'앱 상태 미연결':!payload.snapshot.fresh?'앱 확인 만료 · 상태 미확인':'연결됨 · 앱 확인 '+PA.relative(payload.snapshot.observed_at);
}
function renderRelationships(){
 const host=document.getElementById('graph-relationships');if(!host||!payload)return;
 relationRows=PA.relationships(payload.activity.events,payload.projects);
 const pid=G.projectFilter.value,groups=new Set(),visible=relationRows.filter(r=>!pid||r.source===pid||r.target===pid).filter(r=>{const key=r.source+':'+r.target+':'+r.stage;if(groups.has(key))return false;groups.add(key);return true;}).slice(0,20),ids=new Set(visible.map(r=>r.id));
 let list=document.getElementById('graph-relationship-list');if(!list){list=make('div');list.id='graph-relationship-list';host.append(list);}
 for(const [id,b]of relationButtons)b.hidden=!ids.has(id);
 let empty=document.getElementById('graph-relationships-empty');if(!empty){empty=make('p');empty.id='graph-relationships-empty';host.append(empty);}empty.hidden=visible.length>0;empty.textContent='이 범위에서 확인된 프로젝트 간 참고·검토 기록이 없습니다.';
 const name=id=>payload.projects.find(p=>p.project_id===id)?.label||id;
 for(const r of [...visible].reverse()){let b=relationButtons.get(r.id);if(!b){b=make('button');b.type='button';b.className='relationship-row';b.dataset.receiptId=r.event_id;
 b.addEventListener('click',()=>{selectedRelation=r.id;selected=null;only.checked=false;reply.checked=false;G.projectFilter.value='';G.applyView(false);const ends=[projectNodes(r.source)[0],projectNodes(r.target)[0]].filter(Boolean).map(n=>n.id);if(ends.length===2){network.selectNodes(ends);network.fit({nodes:ends,animation:!paused&&!reduce.checked});}const panel=document.getElementById('info-content');panel.replaceChildren(make('h2',name(r.source)+' → '+name(r.target)),make('strong',r.label),make('p',PA.when(r.at)),make('p',r.stage==='search'?'검색 결과에 포함된 출처입니다. 실제 열람·채택 여부는 확인되지 않았습니다.':r.stage==='reuse'?'작업자의 명시 확인과 근거 SHA가 기록되었습니다. 의미 정확성을 독립 검증한 것은 아닙니다.':'도구 결과로 확인된 기록입니다. 현재 에이전트가 계속 읽는지는 확인되지 않았습니다.'));
 for(const ref of r.refs){panel.append(make('p',ref.relative_path||ref.lesson_id||name(ref.project_id)));const d=make('details');d.append(make('summary','출처와 검증 정보'),make('p','SHA256 '+(ref.sha256||'미확인')),make('p','줄 '+(ref.line_start||'—')+'–'+(ref.line_end||'—')),make('p','영수증 '+r.event_id));panel.append(d);}
 network.redraw();document.dispatchEvent(new CustomEvent('graphify-relation-selected'));for(const [id,row]of relationButtons)row.setAttribute('aria-pressed',String(id===r.id));});
 b.append(make('strong',name(r.source)+' → '+name(r.target)),make('span',r.label),make('small'));relationButtons.set(r.id,b);list.prepend(b);}
 b.hidden=false;b.children[2].textContent=PA.relative(r.at)+' · 확인된 기록';b.title=PA.when(r.at);}
}
function clearRelationSelection(){selectedRelation=null;for(const row of relationButtons.values())row.setAttribute('aria-pressed','false');}
function motionAllowed(){return !paused&&!reduce.checked&&!document.hidden;}
function animatedNodes(){return (payload?.projects||[]).filter(p=>PA.view(p).status==='running'&&projectNodes(p.project_id).some(n=>!nodesDS.get(n.id)?.hidden));}
function updateMotion(){cancelAnimationFrame(raf);raf=0;if(motionAllowed()&&effect){const tick=()=>{raf=0;if(!motionAllowed())return;if(effect&&performance.now()>effect.until)effect=null;network.redraw();if(effect)raf=requestAnimationFrame(tick);};raf=requestAnimationFrame(tick);}else network.redraw();}
function receiptEdges(pairs){return edgesDS.get().flatMap(edge=>{const pair=pairs.find(([from,to])=>(edge.from===from&&edge.to===to)||(edge.from===to&&edge.to===from));return pair?[{id:edge.id,reverse:edge.from!==pair[0]}]:[];});}
function drawReceiptParticles(ctx,scale){
 const renderer=network.renderer;
 if((renderer?.dragging&&renderer.options?.hideEdgesOnDrag)||(renderer?.zooming&&renderer.options?.hideEdgesOnZoom))return;
 const t=Math.max(0,Math.min(1,1-(effect.until-performance.now())/1400));
 ctx.fillStyle=effect.replay?'#c2a6e6':'#7ecab6';
 for(const path of effect.edges){
  const row=edgesDS.get(path.id),edge=network.body?.edges?.[path.id],curve=edge?.edgeType;
  if(!row||row.hidden||row.from===row.to||nodesDS.get(row.from)?.hidden||nodesDS.get(row.to)?.hidden||!edge?.connected||edge.options?.hidden||typeof curve?.getPoint!=='function'||typeof curve?.getViaNode!=='function')continue;
  // Pinned vis-network 9.1.6: sample the same geometry immediately before it
  // strokes this frame, in the same canvas transform (including zoom/pan/DPR).
  // Never substitute a centre-to-centre chord when a native path is absent.
  const point=curve.getPoint(path.reverse?1-t:t,curve.getViaNode());
  if(!point||!Number.isFinite(point.x)||!Number.isFinite(point.y))continue;
  ctx.beginPath();ctx.arc(point.x,point.y,4/scale,0,Math.PI*2);ctx.fill();
 }
}
network.on('beforeDrawing',ctx=>{if(!payload)return;const scale=network.getScale();ctx.save(); if(effect&&motionAllowed()){const points=network.getPositions(effect.ids);ctx.strokeStyle=effect.replay?'#c2a6e6':'#7ecab6';ctx.setLineDash([6/scale,5/scale]);for(const id of effect.ids){if(nodesDS.get(id)?.hidden||!points[id])continue;ctx.beginPath();ctx.arc(points[id].x,points[id].y,25/scale,0,Math.PI*2);ctx.stroke();}drawReceiptParticles(ctx,scale);} // A visible recent trace is tied to its original receipt timestamp. Polling cannot extend it.
 for(const r of relationRows){const age=Date.now()-Date.parse(r.at);if(r.stage==='search'||age<0||(age>60000&&selectedRelation!==r.id))continue;const a=projectNodes(r.source).find(n=>!nodesDS.get(n.id)?.hidden),b=projectNodes(r.target).find(n=>!nodesDS.get(n.id)?.hidden);if(!a||!b)continue;const pos=network.getPositions([a.id,b.id]);if(!pos[a.id]||!pos[b.id])continue;ctx.save();ctx.strokeStyle='#62a995';ctx.lineWidth=2/scale;ctx.setLineDash([7/scale,5/scale]);ctx.beginPath();ctx.moveTo(pos[a.id].x,pos[a.id].y);ctx.lineTo(pos[b.id].x,pos[b.id].y);ctx.stroke();const angle=Math.atan2(pos[b.id].y-pos[a.id].y,pos[b.id].x-pos[a.id].x),box=network.getBoundingBox(b.id),gap=Math.max(box.right-box.left,box.bottom-box.top)/2+12/scale,tip={x:pos[b.id].x-Math.cos(angle)*gap,y:pos[b.id].y-Math.sin(angle)*gap},head=10/scale;ctx.setLineDash([]);ctx.beginPath();ctx.moveTo(tip.x,tip.y);ctx.lineTo(tip.x-head*Math.cos(angle-.45),tip.y-head*Math.sin(angle-.45));ctx.lineTo(tip.x-head*Math.cos(angle+.45),tip.y-head*Math.sin(angle+.45));ctx.closePath();ctx.fillStyle='#62a995';ctx.fill();ctx.restore();}
ctx.restore();});
network.on('afterDrawing',ctx=>{
 placeSupervisionChips();
 if(!payload)return;const scale=network.getScale();ctx.save();ctx.lineWidth=2.5/scale;ctx.font=`${11/scale}px sans-serif`;ctx.textAlign='center';
 for(const p of payload.projects){const a=PA.view(p);if(scale<.8)continue;if(!['running','waiting'].includes(a.status)&&selected!==p.project_id)continue;
 for(const n of projectNodes(p.project_id)){if(nodesDS.get(n.id)?.hidden)continue;const box=network.getBoundingBox(n.id);if(!box)continue;
 const pad=5/scale;ctx.strokeStyle=color(a.status);ctx.lineWidth=(selected===p.project_id?2.5:1.5)/scale;ctx.setLineDash([]);ctx.strokeRect(box.left-pad,box.top-pad,box.right-box.left+2*pad,box.bottom-box.top+2*pad);
 if(['running','waiting'].includes(a.status)){const text=PA.status(a),width=(ctx.measureText?ctx.measureText(text).width:50/scale)+16/scale,x=(box.left+box.right-width)/2,y=box.top-pad-23/scale;ctx.fillStyle=a.status==='running'?'#dbeee5':'#f4e4c4';if(ctx.fillRect)ctx.fillRect(x,y,width,19/scale);ctx.fillStyle='#193229';ctx.fillText(text,x+width/2,y+13/scale);}
 }}


 ctx.restore();
});
document.addEventListener('graphify-evidence-effect',event=>{const {receipt:e,replay}=event.detail;const ids=(e.node_ids||[]).filter(id=>nodesDS.get(id)&&!nodesDS.get(id).hidden),a=projectNodes(e.project_id).find(n=>!nodesDS.get(n.id)?.hidden);const explicit=e.channel==='mcp'&&e.phase!=='start'&&((e.stage==='source'&&e.sha_checked&&e.result==='success')||(e.stage==='record'&&!e.duplicate&&['success','pending-index'].includes(e.result))||(e.stage==='reuse'&&e.result==='attested'&&e.semantic_adoption));const edges=explicit&&a?ids.filter(id=>id!==a.id).map(id=>e.stage==='reuse'?[id,a.id]:[a.id,id]):[];
 effect=motionAllowed()?{ids,edges:receiptEdges(edges),until:performance.now()+1400,replay}:null;updateMotion();
});
document.addEventListener('graphify-evidence-clear',()=>{effect=null;updateMotion();});
function setPause(value){paused=value;effect=null;pause.textContent=paused?'효과 재개':'효과 정지';pause.setAttribute('aria-pressed',String(paused));document.dispatchEvent(new CustomEvent('graphify-motion-change',{detail:{paused,reduced:reduce.checked}}));updateMotion();}
pause.addEventListener('click',()=>setPause(!paused));reduce.addEventListener('change',()=>setPause(paused));media.addEventListener('change',e=>{reduce.checked=e.matches;setPause(paused);});document.addEventListener('visibilitychange',()=>{effect=null;document.dispatchEvent(new CustomEvent('graphify-motion-change',{detail:{paused:paused||document.hidden,reduced:reduce.checked}}));updateMotion();});
only.addEventListener('change',()=>{renderCards();applyActivityFilter();});reply.addEventListener('change',()=>{renderCards();applyActivityFilter();});
document.addEventListener('graphify-view-changed',()=>{renderCards();maskActivity(true);});
document.addEventListener('graphify-node-selected',e=>{clearRelationSelection();selected=e.detail.project_id;renderDetail();renderCards();});
network.on('click',p=>{clearRelationSelection();const n=G.nodeMeta.get(String(p.nodes[0]));selected=n?.kind==='project'?n.project_id:null;renderDetail();});
document.addEventListener('graphify-project-selected',e=>{clearRelationSelection();selected=e.detail;renderDetail();});
async function poll(){if(polling)return;polling=true;try{const r=await fetch('/api/workspace',{cache:'no-store'});if(!r.ok)throw Error();payload=await r.json();ensureAnchors();version.textContent='화면 '+PA.VERSION+' · 서버 '+(payload.ui_version||'이전 버전');graphChanged=payload.activity.graph_revision!==G.revision;notice.hidden=payload.ui_version===PA.VERSION&&!graphChanged;notice.replaceChildren();if(!notice.hidden){notice.append(make('span','새 화면 또는 지식 구조가 있습니다. 현재 선택·카메라는 유지됩니다. '));const reload=make('a','최신 그래프 새로 열기');reload.href=location.pathname+location.search;reload.target='_blank';reload.rel='noopener';notice.append(reload);}
 const updates=[];for(const p of payload.projects){const a=PA.view(p),before=prior.get(p.project_id);if(before==='running'&&a.status!=='running'&&a.recent_completion)doneUntil.set(p.project_id,Date.now()+3000);prior.set(p.project_id,a.status);for(const n of projectNodes(p.project_id)){const raw=RAW_NODES.find(r=>r.id===n.id);const title=make('div',`${p.label} · 사각형 / 프로젝트\n${a.label}\n${PA.counts(a)}\n${PA.time(a)}\n${a.agent_note}`);updates.push({id:n.id,title,physics:false});}const legend=document.querySelector(`.project-legend-item[data-project-id="${p.project_id}"] small`);if(legend)legend.textContent=PA.status(a);}
 nodesDS.update(updates);renderCards();renderDetail();if(only.checked||reply.checked)maskActivity();updateMotion();document.dispatchEvent(new CustomEvent('graphify-workspace',{detail:payload}));
 }catch{note.textContent='데이터 연결 실패 · 이전 관찰만 보관 · 현재 상태 확인 불가';if(payload){payload={...payload,snapshot:{...payload.snapshot,fresh:false},projects:payload.projects.map(p=>({...p,supervision:S.stale(p.supervision),activity:{...PA.view(p),status:'unknown',label:'현재 상태 확인 불가',running_chats:null,waiting_chats:null,running_calls:0,tasks:[]}}))};renderCards();renderDetail();}note.textContent='데이터 연결 실패 · 이전 관찰만 보관 · 현재 상태 확인 불가';effect=null;updateMotion();}finally{polling=false;clearTimeout(timer);timer=setTimeout(poll,1500);}}
poll();
})();
