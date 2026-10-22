/* Pure bounded event/cursor model. No DOM, no implied agent identities. */
(function(root){
'use strict';
class EventBuffer{
 constructor(limit=500){this.limit=limit;this.stream=null;this.last=0;this.rows=new Map();this.gaps=0;this.reset=false;}
 ingest(payload){
  this.reset=Boolean(this.stream&&this.stream!==payload.stream_id);
  if(this.reset){this.rows.clear();this.last=0;this.gaps++;}
  const first=this.stream===null||this.reset;this.stream=payload.stream_id;
  if(this.last&&payload.truncated_before>this.last+1)this.gaps++;
  const fresh=[];
  for(const e of [...payload.events].sort((a,b)=>a.seq-b.seq)){
   if(this.rows.has(e.event_id))continue;
   this.rows.set(e.event_id,e);if(!first&&e.seq>this.last)fresh.push(e);
  }
  this.last=Math.max(this.last,Number(payload.last_seq)||0,...[...this.rows.values()].map(e=>e.seq));
  const ordered=[...this.rows.values()].sort((a,b)=>a.seq-b.seq);
  this.rows=new Map(ordered.slice(-this.limit).map(e=>[e.event_id,e]));
  return {fresh,history:first,gaps:this.gaps,reset:this.reset};
 }
 timeline(project,channel){return [...this.rows.values()].filter(e=>(!project||e.project_id===project)&&(!channel||e.channel===channel)).sort((a,b)=>b.seq-a.seq);}
}
class EffectQueue{
 constructor(limit=20){this.limit=limit;this.items=[];this.aggregated=0;}
 add(events){for(const e of events){if(this.items.length<this.limit)this.items.push(e);else this.aggregated++;}}
 next(){return this.items.shift();}
 clear(){this.items=[];}
}
const api={EventBuffer,EffectQueue};if(typeof module!=='undefined'&&module.exports)module.exports=api;else root.GraphifyWorkspace=api;
})(typeof globalThis!=='undefined'?globalThis:this);
