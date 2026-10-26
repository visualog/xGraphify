/* Shared display contracts. No new collection, clocks, or graph facts. */
(function(root){'use strict';
const keys=['project','node','relation','view'];
function route(search){const q=new URLSearchParams(search||''),r={};for(const k of keys){const v=q.get(k);if(v&&v.length<=512&&!/[\x00-\x1f]/.test(v))r[k]=v;}return r;}
function href(path,value){const q=new URLSearchParams();for(const k of keys)if(value[k])q.set(k,value[k]);return path+(q.size?'?'+q.toString():'');}
function observation(s={},now=Date.now()){
 const at=Date.parse(s.observed_at),age=Number.isFinite(at)?Math.max(0,now-at):null,ttl=Number(s.ttl_seconds)||420;
 const kind=s.fetch_error?'failed':!s.connected||age===null?'missing':!s.fresh||now-at>ttl*1000?'expired':'fresh';
 const clock=age===null?'확인 없음':new Date(at).toLocaleTimeString('ko-KR',{hour:'2-digit',minute:'2-digit',second:'2-digit',hour12:false});
 const relative=age===null?'':age<60000?Math.floor(age/1000)+'초 전':Math.floor(age/60000)+'분 전';
 const label={fresh:'유효 · 부분 조회',expired:'만료 · 현재 상태 미확인',missing:'미연결 · 현재 상태 미확인',failed:'조회 실패 · 현재 상태 확인 불가'}[kind];
 return {kind,at:s.observed_at||null,age,text:`앱 확인 ${clock}${relative?' · '+relative:''} · ${label}`,detail:`${s.observed_at||'관찰 시각 없음'} · ${s.collection_mode==='app-heartbeat'?'5분 주기 조회':'명시적 관찰'} · ${ttl}초 유효 · 고정 채팅 + 최근 최대 50개 / 에이전트는 현재 채팅 트리만. 서버 응답은 앱 관찰 시각을 연장하지 않습니다.`};
}
function paintObservation(el,s,allowed=true){const o=observation(s),old=el.dataset.observedAt;el.textContent=o.text;el.title=o.detail;el.dataset.freshness=o.kind;el.dataset.observedAt=o.at||'';if(old&&o.at&&old!==o.at&&allowed){el.dataset.newObservation='true';setTimeout(()=>{el.dataset.newObservation='false';},900);}return o;}
function calls(events,stream=''){
 const groups=new Map(),seen=new Set();
 for(const e of [...events].sort((a,b)=>(a.seq||0)-(b.seq||0))){if(seen.has(e.event_id))continue;seen.add(e.event_id);
  const key=JSON.stringify([stream,e.channel||'',e.instance_id||'',e.project_id||'',e.stage||'',e.call_id||e.event_id]);
  let c=groups.get(key);if(!c){c={key,receipts:[],start:null,end:null,event:e};groups.set(key,c);}c.receipts.push(e);
  if(e.phase==='start'){if(!c.start||Date.parse(e.at)<Date.parse(c.start.at))c.start=e;}
  else if(e.phase==='complete'){c.end=e;}c.event=c.end||c.start||e;
 }
 return [...groups.values()].map(c=>{const start=Date.parse(c.start?.at),end=Date.parse(c.end?.at);return {...c,partial:!c.start||!c.end,duration:c.start&&c.end&&Number.isFinite(start)&&Number.isFinite(end)&&end>=start?end-start:null,seq:Math.max(...c.receipts.map(e=>e.seq||0))};}).sort((a,b)=>b.seq-a.seq);
}
function readView(storage,key){try{return JSON.parse(storage.getItem('xgraphify-view-context')||'{}')[key]||null;}catch{return null;}}
function saveView(storage,key,value){try{const all=JSON.parse(storage.getItem('xgraphify-view-context')||'{}');delete all[key];all[key]=value;storage.setItem('xgraphify-view-context',JSON.stringify(Object.fromEntries(Object.entries(all).slice(-20))));}catch{}}
function camera(network,doc,media){
 const original={};for(const key of ['fit','focus','moveTo'])if(typeof network[key]==='function')original[key]=network[key].bind(network);
 let paused=false,reduced=Boolean(media?.matches),keyboard=false;
 const allowed=()=>!paused&&!reduced&&!doc.hidden&&!keyboard;
 function cancel(){if(original.moveTo&&typeof network.getViewPosition==='function'&&typeof network.getScale==='function')original.moveTo({position:network.getViewPosition(),scale:network.getScale(),animation:false});}
 for(const [key,fn]of Object.entries(original))network[key]=function(...args){const index=key==='focus'?1:0,opts={...(args[index]||{})};opts.animation=opts.animation===false||!allowed()?false:{duration:260,easingFunction:'easeOutCubic'};args[index]=opts;return fn(...args);};
 doc.addEventListener('keydown',()=>{keyboard=true;cancel();},true);doc.addEventListener('pointerdown',()=>{keyboard=false;cancel();},true);
 doc.addEventListener('visibilitychange',()=>{if(doc.hidden)cancel();});
 doc.addEventListener('graphify-motion-change',e=>{paused=Boolean(e.detail.paused);reduced=Boolean(e.detail.reduced);if(!allowed())cancel();});
 media?.addEventListener('change',e=>{reduced=e.matches;if(reduced)cancel();});
 return {allowed,cancel};
}
const api={route,href,observation,paintObservation,calls,camera,readView,saveView};if(typeof module!=='undefined'&&module.exports)module.exports=api;else root.GraphifyUI=api;
})(typeof globalThis!=='undefined'?globalThis:this);
