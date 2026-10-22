"""Finite receipt animation, hidden nodes, replay labels and motion controls."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]

class ActivityUI(unittest.TestCase):
    def test_real_edge_only_finite_motion_filtering_pause_and_reduced_motion(self):
        node=shutil.which('node')
        if not node:self.skipTest('Node unavailable')
        setup=r'''
const assert=require('node:assert/strict'),elements=new Map();
class Element {
 constructor(){this.children=[];this.listeners={};this.dataset={};this.value='';this.checked=false;this.hidden=false;this._text='';}
 set id(v){this._id=v;elements.set(v,this)} get id(){return this._id}
 set textContent(v){this._text=String(v);this.children=[]} get textContent(){return this._text+this.children.map(n=>n.textContent).join('')}
 append(...n){this.children.push(...n)} replaceChildren(...n){this.children=[];this._text='';this.append(...n)}
 setAttribute(k,v){this[k]=v} addEventListener(k,f){this.listeners[k]=f}
}
const document={head:new Element(),body:new Element(),createElement:()=>new Element(),getElementById:id=>elements.get(id),listeners:{},addEventListener(k,f){this.listeners[k]=f}};
const filter=new Element();filter.id='project-filter';
const RAW_EDGES=[{from:'a',to:'b'}],data=new Map([['a',{id:'a'}],['b',{id:'b'}]]);
const nodesDS={get:id=>data.get(id)},edgesDS={get:()=>({hidden:false})};
let callbacks={},redraws=0,frames=0,cancels=0,now=0;
const network={on:(k,f)=>callbacks[k]=f,redraw:()=>redraws++,getPositions:ids=>Object.fromEntries(ids.map(id=>[id,id==='a'?{x:0,y:0}:{x:100,y:0}])),getScale:()=>1,selectNodes:ids=>{network.selected=ids},fit:()=>{}};
function showInfo(){} const performance={now:()=>now};let frame;
const requestAnimationFrame=f=>{frames++;frame=f;return frames},cancelAnimationFrame=()=>cancels++;
const matchMedia=()=>({matches:false,addEventListener:()=>{}}),location={reload:()=>{throw Error('unexpected reload')}};
let producers=[],fetchFails=false;let nextPoll;const setTimeout=f=>{nextPoll=f};
const receipt={event_id:'e1',seq:1,at:'2026-10-22T00:00:00Z',channel:'mcp',stage:'source',result:'success',call_id:'call1',refs:[{project_id:'p',relative_path:'README.md',sha256:'a'.repeat(64),line_start:1,line_end:3}],node_ids:['a'],mapped:true,sha_checked:true};
const fetch=async()=>{if(fetchFails)throw Error('offline');return {ok:true,json:async()=>({stream_id:'s1',graph_revision:'fixture',config:{dataset:'synthetic'},events:[receipt],producers,served_at:'2026-10-22T00:00:00Z'})}};
'''
        verify=r'''
setImmediate(async()=>{
 const firstRow=elements.get('activity-list').children[0];await nextPoll();
 assert.equal(elements.get('activity-list').children[0],firstRow,'unchanged polling preserves interactive rows');
 assert.match(elements.get('activity-status').textContent,/저장된 영수증 재생/);
 assert.match(elements.get('activity-live').textContent,/계측 MCP 연결 없음/);
 producers=[{project_id:'p',state:'running',tool:'open_source'}];await nextPoll();
 assert.match(elements.get('activity-live').textContent,/원문 SHA 확인 실행 중/);
 producers[0].state='idle';await nextPoll();assert.match(elements.get('activity-live').textContent,/요청 대기/);
 receipt.seq=2;receipt.event_id='e2';receipt.elapsed_ms=17;await nextPoll();
 assert.match(elements.get('activity-status').textContent,/새 도구 결과 수신/);
 assert.doesNotMatch(elements.get('activity-detail').textContent,/실제 처리 시간: 17 ms/,'incoming events preserve user selection when follow is off');
 assert.match(elements.get('activity-flow').textContent,/원문 SHA 확인 2/);

 assert.match(elements.get('activity-detail').textContent,/의미 검토\/채택을 자동 추정하지 않음/);
 const replay=elements.get('activity-replay'),pause=elements.get('activity-pause'),motion=elements.get('activity-reduced');
 replay.listeners.click(); const before=frames;assert.ok(before>0);
 let arcs=[];const ctx={save(){},restore(){},beginPath(){},stroke(){},fill(){},arc(...a){arcs.push(a)}};
 now=700;callbacks.afterDrawing(ctx);
 assert.ok(arcs.some(a=>a[0]===0&&a[1]===0),'only returned evidence node is emphasized');
 assert.ok(!arcs.some(a=>a[0]===50&&a[1]===0),'adjacent knowledge edge is not an execution path');
 RAW_EDGES[0]={from:'b',to:'a'};replay.listeners.click();now=1400;arcs=[];callbacks.afterDrawing(ctx);
 assert.ok(!arcs.some(a=>a[0]===50&&a[1]===0),'incoming edge also must not be fabricated as a trace');
 now=2200;frame();arcs=[];callbacks.afterDrawing(ctx);assert.equal(arcs.length,0,'animation ends');const afterIncoming=frames;
 pause.listeners.click();replay.listeners.click();assert.equal(frames,afterIncoming);assert.match(elements.get('activity-status').textContent,/재생/);
 pause.listeners.click();motion.checked=true;motion.listeners.change();replay.listeners.click();assert.equal(frames,afterIncoming,'reduced motion has no animation frames');
 motion.checked=false;data.get('a').hidden=true;const previous=network.selected;
 replay.listeners.click();assert.equal(frames,afterIncoming,'hidden node is never animated');assert.equal(network.selected,previous);
 filter.value='other';document.listeners['graphify-view-changed']();
 assert.match(elements.get('activity-list').textContent,/범위의 활동이 없습니다/);
 assert.doesNotMatch(elements.get('activity-detail').textContent,/SHA256/);
 fetchFails=true;await nextPoll();assert.match(elements.get('activity-live').textContent,/실시간 연결 상태를 확인할 수 없음/);
 console.log('finite real-edge motion, replay label, pause, reduced motion, filter passed');
});
'''
        code=setup+(ROOT/'integration/activity_ui.js').read_text().replace('__ACTIVITY_GRAPH__','{"revision":"fixture"}')+verify
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'ui.cjs';path.write_text(code)
            result=subprocess.run([node,str(path)],capture_output=True,text=True,timeout=10)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertIn('filter passed',result.stdout)

if __name__=='__main__':unittest.main()
