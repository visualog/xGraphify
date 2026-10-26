"""Receipt UI delegates bounded effects; replay keeps original time and selection."""
from pathlib import Path
import shutil,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parents[1]
class ActivityUI(unittest.TestCase):
 def test_receipt_selection_replay_pause_and_stable_rows(self):
  node=shutil.which('node')
  if not node:self.skipTest('Node unavailable')
  setup=r'''
const GraphifyUI=require(process.argv[2]);const assert=require('node:assert/strict'),elements=new Map(),listeners={};let effects=[],clears=0;
class Element{
 constructor(){this.children=[];this.dataset={};this.listeners={};this.attrs={};this._text='';this.value='';this.checked=false;this.hidden=false;this.scrollTop=0;}
 set id(v){this._id=v;elements.set(v,this)}get id(){return this._id}
 set textContent(v){this._text=String(v);this.children=[]}get textContent(){return this._text+this.children.map(n=>n.textContent).join('')}
 append(...n){this.children.push(...n);n.forEach(x=>x.parent=this)}prepend(...n){this.children.unshift(...n);n.forEach(x=>x.parent=this)}replaceChildren(...n){this.children=[];this._text='';this.append(...n)}remove(){if(this.parent)this.parent.children=this.parent.children.filter(x=>x!==this)}
 setAttribute(k,v){this.attrs[k]=v}getAttribute(k){return this.attrs[k]}addEventListener(k,f){this.listeners[k]=f}
}
const document={head:new Element(),body:new Element(),createElement:()=>new Element(),getElementById:id=>elements.get(id),addEventListener(k,f){(listeners[k]||=[]).push(f)},dispatchEvent(e){if(e.type==='graphify-evidence-effect')effects.push(e.detail);if(e.type==='graphify-evidence-clear')clears++;for(const f of listeners[e.type]||[])f(e)}};
const CustomEvent=class{constructor(type,opts){this.type=type;this.detail=opts?.detail}};
const filter=new Element();filter.id='project-filter';const data=new Map([['a',{id:'a'}]]);const nodesDS={get:id=>data.get(id)};
const network={selectNodes(ids){this.selected=ids},fit(){throw Error('follow is off')}};function showInfo(){}
const matchMedia=()=>({matches:false,addEventListener(){}}),fetch=()=>{throw Error('single workspace poll owns transport')},sessionStorage={getItem(){return null},removeItem(){}};
const setTimeout=()=>1,clearTimeout=()=>{};
const receipt={event_id:'e1',seq:1,at:'2026-10-22T00:00:00Z',channel:'mcp',project_id:'p',stage:'source',phase:'complete',result:'success',call_id:'c',refs:[{relative_path:'README.md',sha256:'a'.repeat(64)}],node_ids:['a'],sha_checked:true};
const receive=events=>document.dispatchEvent(new CustomEvent('graphify-workspace',{detail:{activity:{stream_id:'s',events,producers:[]}}}));
'''
  verify=r'''
receive([receipt]);const first=elements.get('activity-list').children[0];receive([receipt]);assert.equal(elements.get('activity-list').children[0],first);
first.listeners.click();assert.match(elements.get('activity-status').textContent,/과거 기록 재생/);assert.match(elements.get('activity-detail').textContent,/2026-10-22T00:00:00Z/);assert.match(elements.get('activity-detail').textContent,/채택을 자동 추정하지 않음/);assert.equal(effects.at(-1).replay,true);assert.deepEqual(network.selected,['a']);
const before=elements.get('activity-detail').textContent;receive([receipt,{...receipt,event_id:'e2',seq:2,elapsed_ms:17}]);assert.equal(elements.get('activity-detail').textContent,before,'incoming event never steals selected detail');
assert.equal(elements.get('activity-list').children.find(x=>x.dataset.eventId==='e1'),first,'new row does not replace focused old row');
assert.match(elements.get('activity-flow').textContent,/원문 SHA 확인 2/);receive([receipt,{...receipt,event_id:'demo',seq:3,channel:'replay'}]);assert.match(elements.get('activity-flow').textContent,/원문 SHA 확인 2/,'demo does not enter actual MCP totals');
filter.value='other';document.dispatchEvent(new CustomEvent('graphify-view-changed'));assert.match(elements.get('activity-list').textContent,/활동이 없습니다/);assert.doesNotMatch(elements.get('activity-detail').textContent,/SHA256/);assert.ok(clears>0);
console.log('stable receipts, original time, no camera move, replay separation and filter clear passed');
'''
  with tempfile.TemporaryDirectory() as folder:
   path=Path(folder)/'ui.cjs';path.write_text(setup+(ROOT/'integration/activity_ui.js').read_text().replace('__ACTIVITY_GRAPH__','{}')+verify)
   result=subprocess.run([node,str(path),str(ROOT/'integration/ui_context.js')],capture_output=True,text=True,timeout=10)
  self.assertEqual(result.returncode,0,result.stderr)
if __name__=='__main__':unittest.main()
