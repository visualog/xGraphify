/* DOM-contract harness only; this does not prove browser layout or rendering. */
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),path=require('node:path');
const elements=new Map();let document;
class Element{
 constructor(tag='div'){this.tag=tag;this.children=[];this.listeners={};this.dataset={};this.hidden=false;this.value='';this.checked=false;this.scrollTop=0;this.attrs={};this._text='';this.classList={toggle(){}};}
 set id(id){this._id=id;elements.set(id,this);}get id(){return this._id;}
 set textContent(v){this._text=String(v);this.children=[];}get textContent(){return this._text+this.children.map(x=>x.textContent||'').join('');}
 append(...items){this.children.push(...items);}prepend(...items){this.children.unshift(...items);}replaceChildren(...items){this.children=items;this._text='';}
 get firstChild(){return this.children[0];}setAttribute(k,v){this.attrs[k]=v;}addEventListener(k,f){this.listeners[k]=f;}focus(){document.activeElement=this;}
}
const html=fs.readFileSync(path.join(__dirname,'../integration/workspace.html'),'utf8');for(const [,id]of html.matchAll(/id="([^"]+)"/g)){const e=new Element();e.id=id;}
const tabs=['work','files','knowledge','relations'].map(tab=>{const e=new Element('button');e.dataset.tab=tab;return e;});
function walk(e){return[e,...e.children.filter(x=>x instanceof Element).flatMap(walk)];}
document={body:new Element('body'),addEventListener(){},getElementById:id=>elements.get(id),createElement:tag=>new Element(tag),activeElement:null,querySelectorAll:q=>q==='[data-tab]'?tabs:[...elements.values()].flatMap(walk).filter(e=>e.dataset.status==='running')};
const now='2026-10-22T00:00:00Z',event=n=>({event_id:'e'+n,call_id:'c'+n,seq:n,at:now,channel:'mcp',stage:'source',phase:'complete',result:'success',project_id:'p',refs:[],node_ids:['n'],semantic_adoption:false});
const state={served_at:now,scope:'bounded scope',projects:[{project_id:'p',label:'Project <img onerror=alert(1)>',status:'running',last_status_check:now,running_sessions:1,waiting_sessions:1,running_mcp_calls:0,mcp_processes:1,documents:2,lessons:1},{project_id:'q',label:'Other',status:'unknown',running_sessions:0,waiting_sessions:0,running_mcp_calls:0,mcp_processes:0,documents:0,lessons:0}],sessions:[{thread_id:'t',project_id:'p',title:'Actual title',status:'running',observed_at:now}],snapshot:{connected:true,fresh:true,observed_at:now},calls:[{call_id:'c1',project_id:'p',title:'Source call',status:'completed',source_channel:'mcp',event:event(1)}],activity:{stream_id:'s',last_seq:1,events:[event(1)],producers:[],graph_revision:'g'}};
const location={pathname:'/',search:''},history={pushState(_a,_b,url){const u=new URL(url,'http://localhost');location.pathname=u.pathname;location.search=u.search;}};const windowListeners={},window={addEventListener(k,f){windowListeners[k]=f;}};
let poll,fail=false,requests=[];const context={window,location,history,URLSearchParams,GraphifyUI:require('../integration/ui_context.js'),document,console,GraphifyWorkspace:require('../integration/workspace_state.js'),GraphifyProjectActivity:require('../integration/project_activity.js'),matchMedia:()=>({matches:false,addEventListener(){}}),sessionStorage:{getItem(){return null;},setItem(){}},Date,JSON,Map,Set,encodeURIComponent,clearTimeout(){},setTimeout(f,ms){if(ms===1500)poll=f;return 1;},fetch:async url=>{requests.push(url);if(fail)throw Error('offline');let data=state;
if(url.startsWith('/api/files'))data={entries:[{name:'README.md',path:'README.md',kind:'file',indexed:true,bytes:20,evidence_state:'검색 색인됨'}],observed_at:now,git_metadata_available:true};
if(url.startsWith('/api/source'))data={text:'<script>inert</script>',sha256:'a'.repeat(64)};
if(url.startsWith('/api/project'))data={relations:[{source_label:'A',target_label:'B',relation:'contains',reason:'source evidence'}]};
return{ok:true,json:async()=>structuredClone(data)};}};
vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../integration/workspace_ui.js'),'utf8'),context);
const tick=()=>new Promise(resolve=>setImmediate(resolve));
(async()=>{
await tick();assert.equal(elements.get('projects').children.length,2);assert.match(elements.get('projects').textContent,/Project <img/);assert.doesNotMatch(elements.get('projects').textContent,/에이전트 수/);
elements.get('projects').children[0].listeners.click();assert.equal(elements.get('overview').hidden,true);assert.doesNotMatch(elements.get('sessions').textContent,/역할 미지정/);assert.equal(elements.get('snapshot-note').textContent,'');
tabs[1].listeners.click();await tick();assert.match(elements.get('files').textContent,/README.md/);const file=elements.get('files').children[0];file.focus();file.listeners.click();await tick();assert.equal(document.activeElement,file,'opening evidence must retain input focus');assert.equal(elements.get('evidence-raw').open,false);assert.match(elements.get('evidence-body').textContent,/<script>inert/);
tabs[3].listeners.click();await tick();elements.get('relations').children[0].listeners.click();assert.match(elements.get('evidence-body').textContent,/source evidence/);
tabs[0].listeners.click();elements.get('pause').listeners.click();state.activity.events=Array.from({length:61},(_,i)=>event(i+1));state.activity.last_seq=61;await poll();assert.match(elements.get('timeline').textContent,/원문 SHA/);assert.match(elements.get('retention').textContent,/집계 40건/);assert.equal(elements.get('timeline').children.length,61);assert.equal(elements.get('detail-title').textContent,state.projects[0].label,'poll never changes selected project');
state.snapshot.fresh=false;state.sessions[0].status='unknown';state.projects[0].status='unknown';await poll();assert.match(elements.get('snapshot-note').textContent,/기한 만료/);assert.match(elements.get('sessions').textContent,/상태 미확인/);
state.snapshot={connected:true,fresh:true,observed_at:now,collection_mode:'app-heartbeat',ttl_seconds:420,changes:[{kind:'chat',identity:'t',from:'running',to:'idle',previous_observed_at:now,observed_at:now}]};state.agents=[{agent_id:'/root',status:'running',observed_at:now}];state.sessions[0].status='idle';await poll();assert.match(elements.get('app-sync-note').textContent,/5分|5분/);assert.match(elements.get('app-agents').textContent,/\/root/);assert.match(elements.get('app-changes').textContent,/유휴/);assert.equal(elements.get('detail-title').textContent,state.projects[0].label);
assert.match(location.search,/view=work/);location.search='?project=q&view=knowledge';await windowListeners.popstate();assert.equal(elements.get('detail-title').textContent,'Other');assert.equal(elements.get('knowledge-view').hidden,false);assert.match(elements.get('native-graph').href,/project=q/);
fail=true;await poll();assert.match(elements.get('connection').textContent,/현재 상태 확인 불가/);assert.ok(requests.some(x=>x.startsWith('/api/source')));
console.log('DOM contracts: project selection, evidence, file source, relation reason, burst timeline, paused updates, expiry, failure passed; NOT browser rendering.');
})().catch(e=>{console.error(e);process.exitCode=1;});
