/* Shared wording for the single server activity projection. No collection. */
(function(root){'use strict';
const VERSION='supervision-20261104-v1';
const labels={running:'작업 중 · 앱에서 확인',waiting:'답변 필요 · 앱에서 확인',idle:'유휴 · 앱에서 확인',completed:'완료 보고 · 앱에서 확인',stopped:'종료 보고',not_loaded:'로드되지 않음',unknown:'현재 상태 확인 불가'};
function view(p){return p.activity||{status:p.status||'unknown',label:labels[p.status]||labels.unknown,coverage:p.session_coverage,running_chats:p.running_sessions,waiting_chats:p.waiting_sessions,running_calls:p.running_mcp_calls||0,counts_exact:false,tasks:[],actions:[],agent_ids:[],agent_note:'세부 에이전트 정보 미연결',observed_at:p.last_status_check};}
function counts(a){return (a.running_chats==null?'진행·답변 필요 수 미확인':`확인된 채팅 ${a.running_chats} 진행 · ${a.waiting_chats??'미확인'} 답변 필요${a.counts_exact?'':' · 일부 상태 미확인'}`)+` / 도구 ${a.running_calls} 실행`+(a.scoped_issues?` · 개별 작업 오류/차단 ${a.scoped_issues}`:'');}
function task(a){return (a.tasks||[]).map(t=>(t.status==='waiting'?'답변 필요: ':'')+(t.title||t.thread_id)).join(' · ')||(a.actions||[]).join(' · ')||(a.recent_completion?'최근 도구 종료: '+a.recent_completion.title:'관찰된 작업 제목 없음');}
function when(t){return t?new Date(t).toLocaleString('ko-KR'):'확인 시각 없음';}
function time(a){return `앱 확인 ${when(a.app_observed_at||a.observed_at)} · 5분 조회 / ${a.ttl_seconds||420}초 유효`+(a.source==='mcp'?' · 도구 시작 '+when(a.observed_at):'');}
const shortLabels={running:'작업 중',waiting:'답변 필요',idle:'유휴',completed:'완료 보고',stopped:'종료 보고',not_loaded:'앱에서 열리지 않음',unknown:'상태 미확인'};
function status(a){return shortLabels[a.status]||shortLabels.unknown;}
function relative(t,now=Date.now()){if(!t)return '기록 없음';const n=Math.max(0,Math.floor((now-new Date(t).getTime())/1000));if(!Number.isFinite(n))return '시각 미확인';if(n<60)return '방금';if(n<3600)return Math.floor(n/60)+'분 전';if(n<86400)return Math.floor(n/3600)+'시간 전';return Math.floor(n/86400)+'일 전';}
function current(a){return (a.tasks||[]).map(t=>t.title||t.thread_id).join(' · ')||(a.actions||[]).join(' · ')||(a.status==='unknown'?'현재 작업 미확인':'—');}
// A result reference is evidence of retrieval, never proof of an agent's intent.
function relationships(events,projects){
 const known=new Set(projects.map(p=>p.project_id)),seen=new Set(),rows=[];
 for(const e of events||[]){
  if(e.channel!=='mcp'||e.phase==='start'||!known.has(e.project_id)||!Number.isFinite(Date.parse(e.at)))continue;
  let label='';
  if(e.stage==='search'&&e.result==='success')label='검색 결과';
  if(e.stage==='source'&&e.sha_checked&&e.result==='success')label='원문 참고';
  if(e.stage==='canonical'&&e.sha_checked&&e.result==='success')label='학습 검토';
  if(e.stage==='reuse'&&e.semantic_adoption&&e.result==='attested')label='재사용 확인';
  if(!label)continue;
  for(const target of new Set((e.refs||[]).map(r=>r.project_id).filter(p=>known.has(p)&&p!==e.project_id))){
   const id=e.event_id+':'+target;if(seen.has(id))continue;seen.add(id);
   rows.push({id,event_id:e.event_id,call_id:e.call_id,at:e.at,source:e.project_id,target,stage:e.stage,label,refs:(e.refs||[]).filter(r=>r.project_id===target),node_ids:e.node_ids||[],semantic_adoption:e.stage==='reuse'&&e.semantic_adoption===true});
  }
 }
 return rows.sort((a,b)=>Date.parse(b.at)-Date.parse(a.at));
}
const api={relationships,VERSION,labels,view,counts,task,when,time,status,relative,current};if(typeof module!=='undefined'&&module.exports)module.exports=api;else root.GraphifyProjectActivity=api;
})(typeof globalThis!=='undefined'?globalThis:this);
