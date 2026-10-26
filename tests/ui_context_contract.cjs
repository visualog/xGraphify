/* Source-bound contracts; browser checks are recorded separately. */
const assert=require('node:assert/strict'),UI=require(process.argv[2]);
const now=Date.parse('2026-10-26T07:00:00Z'),s={connected:true,fresh:true,observed_at:new Date(now).toISOString(),ttl_seconds:420,collection_mode:'app-heartbeat'};
assert.equal(UI.observation(s,now+420000).kind,'fresh');assert.equal(UI.observation(s,now+420001).kind,'expired');
assert.equal(UI.observation({...s,served_at:new Date(now+999999).toISOString()},now+420001).kind,'expired');
assert.equal(UI.observation({...s,fetch_error:true},now).at,s.observed_at);assert.equal(UI.observation({...s,fetch_error:true},now).kind,'failed');
assert.equal(UI.observation({},now).kind,'missing');assert.match(UI.observation(s,now).text,/부분 조회/);
const e=(id,seq,phase,at,more={})=>({event_id:id,seq,phase,at,call_id:'same',instance_id:'i',channel:'mcp',stage:'source',project_id:'p',result:phase==='start'?'running':'success',...more});
const a=e('a',2,'start','2026-10-26T07:00:00Z'),b=e('b',1,'complete','2026-10-26T07:00:02Z');
let calls=UI.calls([b,a,b],'s');assert.equal(calls.length,1);assert.equal(calls[0].receipts.length,2);assert.equal(calls[0].event.event_id,'b');assert.equal(calls[0].duration,2000);assert.equal(calls[0].partial,false);
assert.equal(UI.calls([b],'s')[0].duration,null);assert.equal(UI.calls([a],'s')[0].partial,true);
assert.equal(UI.calls([a,{...b,at:'2026-10-26T06:59:00Z'}],'s')[0].duration,null);
assert.equal(UI.calls([a,{...b,instance_id:'other'}],'s').length,2);assert.equal(UI.calls([a,{...b,channel:'replay'}],'s').length,2);assert.equal(UI.calls([a,{...b,project_id:'q'}],'s').length,2);
assert.notEqual(UI.calls([a],'old')[0].key,UI.calls([a],'new')[0].key);
assert.deepEqual(UI.route('?project=p&node=n&relation=r&view=files&q=private&token=secret'),{project:'p',node:'n',relation:'r',view:'files'});assert.equal(UI.href('/graph.html',{project:'p',node:'n',q:'secret'}),'/graph.html?project=p&node=n');
const stamp={dataset:{}};UI.paintObservation(stamp,s);UI.paintObservation(stamp,s);assert.equal(stamp.dataset.newObservation,undefined,'identical observation does not pulse');UI.paintObservation(stamp,{...s,observed_at:new Date(now+1000).toISOString()});assert.equal(stamp.dataset.newObservation,'true');
const quiet={dataset:{observedAt:s.observed_at}};UI.paintObservation(quiet,{...s,observed_at:new Date(now+1000).toISOString()},false);assert.equal(quiet.dataset.newObservation,undefined,'pause suppresses fresh stamp feedback');
let stored='{}';const storage={getItem:()=>stored,setItem:(k,v)=>{stored=v}};for(let i=0;i<25;i++)UI.saveView(storage,'route'+i,{scroll:i});assert.equal(Object.keys(JSON.parse(stored)).length,20);assert.equal(UI.readView(storage,'route0'),null);assert.deepEqual(UI.readView(storage,'route24'),{scroll:24});
const listeners={},doc={hidden:false,addEventListener(k,f){(listeners[k]||=[]).push(f)}},emit=(k,e={})=>(listeners[k]||[]).forEach(f=>f(e)),moves=[];
const network={fit:o=>moves.push(['fit',o]),focus:(id,o)=>moves.push(['focus',o]),moveTo:o=>moves.push(['moveTo',o]),getViewPosition:()=>({x:1,y:2}),getScale:()=>.5};
const camera=UI.camera(network,doc,{matches:false,addEventListener(){}});
for(const key of ['fit','focus','moveTo']){key==='focus'?network[key]('n',{animation:true}):network[key]({animation:true});assert.equal(moves.at(-1)[1].animation.duration,260);}
emit('keydown');network.fit({animation:true});assert.equal(moves.at(-1)[1].animation,false);
emit('pointerdown');network.fit({animation:true});assert.equal(moves.at(-1)[1].animation.duration,260);
for(const state of [{paused:true,reduced:false},{paused:false,reduced:true}]){emit('graphify-motion-change',{detail:state});network.focus('n',{animation:true});assert.equal(moves.at(-1)[1].animation,false);}
emit('graphify-motion-change',{detail:{paused:false,reduced:false}});doc.hidden=true;emit('visibilitychange');network.moveTo({animation:true});assert.equal(moves.at(-1)[1].animation,false);assert.equal(camera.allowed(),false);
console.log('observation TTL, failed clocks, collision-safe partial call grouping, safe routes, all camera paths passed');
