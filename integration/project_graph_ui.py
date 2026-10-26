"""Project and evidence controls layered onto the native Graphify HTML export.

No graph facts are inferred here. The caller supplies the graph used by the
native exporter; custom provenance fields are restored only for display.
"""
from __future__ import annotations

import json
import re
import hashlib
from pathlib import Path


MARKER = "graphify-project-evidence-ui-v1"
NODE_FIELDS = (
    "id", "label", "kind", "project_id", "source_projects", "status",
    "source_sha256", "source_location", "source_file", "original_source_file",
    "original_relative_path", "lesson_id", "review_status", "description", "rationale",
)
EDGE_FIELDS = (
    "source", "target", "relation", "relation_id", "reason", "review_status",
    "evidence", "limitations", "source_file", "source_location", "source_sha256", "confidence",
)


def _script_json(value: object) -> str:
    # A JSON script body still has an HTML parser: prevent a supplied </script>.
    return (json.dumps(value, ensure_ascii=True, separators=(",", ":"))
            .replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026"))


def enhance_html(raw: bytes, graph: dict, project_labels: dict[str, str]) -> bytes:
    """Return native HTML plus safe project/provenance controls, or fail closed."""
    text = raw.decode("utf-8")
    if MARKER in text:
        raise ValueError("Project evidence UI is already present")
    required = ("const RAW_NODES =", "const RAW_EDGES =", "const nodesDS =",
                "const edgesDS =", "const network =", "function showInfo(",
                'id="sidebar"', 'id="info-content"', 'id="search"', "</body>")
    if any(contract not in text for contract in required):
        raise ValueError("Native Graphify HTML contract changed")
    matches = [re.search(r"const " + name + r" = (\[.*?\]);\s*\n", text)
               for name in ("RAW_NODES", "RAW_EDGES")]
    if not all(matches):
        raise ValueError("Native graph datasets could not be verified")
    native_nodes, native_edges = [json.loads(match.group(1)) for match in matches]
    node_ids = {str(node["id"]) for node in native_nodes}
    supplied_nodes = {str(node["id"]): node for node in graph.get("nodes", [])}
    if not node_ids <= supplied_nodes.keys():
        raise ValueError("HTML and provenance graph node identities differ")
    supplied_edges = {(str(e["source"]), str(e["target"])): e
                      for e in graph.get("links", graph.get("edges", []))}
    edges = []
    for index, edge in enumerate(native_edges):
        key = (str(edge["from"]), str(edge["to"]))
        if key not in supplied_edges:
            raise ValueError("HTML and provenance graph edge identities differ")
        source = supplied_edges[key]
        row = {key: source[key] for key in EDGE_FIELDS if key in source}
        row["native_id"] = index
        edges.append(row)
    payload = {
        "projects": {str(k): str(v) for k, v in project_labels.items()},
        "nodes": [{key: supplied_nodes[nid][key] for key in NODE_FIELDS
                   if key in supplied_nodes[nid]} for nid in sorted(node_ids)],
        "edges": edges,
    }
    payload['revision'] = hashlib.sha256(json.dumps(graph, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    graph_activity_js = Path(__file__).with_name('graph_activity.js').read_text()
    activity_js = Path(__file__).with_name('activity_ui.js').read_text()
    activity_payload = {'revision':hashlib.sha256(json.dumps(graph, sort_keys=True, separators=(',', ':')).encode()).hexdigest()}
    injection = _STYLE + '\n<script src="/project_activity.js"></script><script src="/ui_context.js"></script>\n<script id="' + MARKER + '">\n' + _JAVASCRIPT.replace(
        "__PROJECT_EVIDENCE_DATA__", _script_json(payload)) + '\n' + activity_js.replace('__ACTIVITY_GRAPH__', _script_json(activity_payload)) + '\n' + graph_activity_js + '\n' + Path(__file__).with_name('graph_layout.js').read_text() + "\n</script>\n"
    return text.replace("</body>", injection + "</body>", 1).encode("utf-8")


_STYLE = """<style id="graphify-project-evidence-style">
#sidebar { width: 360px; max-width: 46vw; flex-shrink: 0; }
#cross-controls { padding: 12px; border-bottom: 1px solid var(--border); font-size: 12px; }
#cross-controls h2 { font-size: 14px; margin-bottom: 8px; }
.cross-row { display: flex; gap: 7px; align-items: center; margin-top: 7px; }
.cross-row > label { min-width: 48px; color: var(--text-2); }
.cross-select, .cross-button { color: var(--text); background: var(--bg); border: 1px solid var(--input-border); border-radius: 5px; padding: 6px; font: inherit; min-width: 0; }
.cross-select { width: 100%; } .cross-button { cursor: pointer; }
.cross-button:hover, .cross-button:focus-visible { border-color: #70b7ed; }
.cross-hint { color: var(--text-2); font-size: 11px; line-height: 1.5; margin-top: 7px; }
#info-panel { min-height: 105px; max-height: 43vh; overflow: auto; flex-shrink: 1; }
#project-legend-wrap { flex: 1; min-height: 50px; overflow: auto; padding: 10px 12px; }
#project-legend-wrap h3 { font-size: 12px; color: var(--text-2); margin-bottom: 6px; }
.project-legend-item { display: flex; width: 100%; gap: 7px; align-items: center; padding: 5px 2px; border: 0; text-align: left; background: transparent; color: var(--text); cursor: pointer; font-size: 12px; }
.project-dot { width: 10px; height: 10px; display: inline-block; border-radius: 50%; flex-shrink: 0; }
.cross-meta { border-top: 1px solid var(--border); padding-top: 8px; margin-top: 8px; overflow-wrap: anywhere; }
.cross-field { margin: 5px 0; overflow-wrap: anywhere; }
.cross-key { color: var(--text-2); font-size: 11px; }
.cross-value { white-space: pre-wrap; }
.cross-evidence { border-left: 2px solid #f2ad56; margin-top: 9px; padding-left: 8px; }
.cross-evidence code { font-size: 10px; overflow-wrap: anywhere; }
.cross-evidence blockquote { white-space: pre-wrap; margin: 5px 0; color: var(--text-3); }
.cross-link-button { display: block; width: 100%; text-align: left; margin-top: 5px; padding: 6px; line-height: 1.45; }
@media (max-width: 620px) { #sidebar { width: 290px; max-width: 65vw; } }
</style>"""


_JAVASCRIPT = r"""(function () {
'use strict';
const meta = __PROJECT_EVIDENCE_DATA__;
const UI=GraphifyUI,camera=UI.camera(network,document,matchMedia('(prefers-reduced-motion: reduce)'));
const nodeMeta = new Map(meta.nodes.map(n => [String(n.id), n]));
const edgeMeta = new Map(meta.edges.map(e => [e.native_id, e]));
const nativeColors = new Map(RAW_NODES.map(n => [String(n.id), n.color]));
const projectIds = Object.keys(meta.projects).sort((a,b) => meta.projects[a].localeCompare(meta.projects[b]));
const projectColors = new Map(projectIds.map((p,i) => [p, `hsl(${(i * 137.508) % 360},58%,62%)`]));
const colorFor = p => projectColors.get(p) || '#b5bac4';
const projectsFor = n => [...new Set([n && n.project_id, ...((n && n.source_projects) || [])].filter(Boolean))];
const projectName = p => meta.projects[p] || p;
const nodeName = id => { const n = nodeMeta.get(String(id)); return n ? n.label : String(id); };
const relationName = e => ({shares_topic:'공통 주제', shares_topic_with:'공통 주제', related_learning:'학습 관련', lesson_reuse_candidate:'학습 재사용 후보', discusses_topic:'공통 주제', supports_topic:'주제 근거', addresses_topic:'주제 근거', applies_to:'적용 조건', reused_in:'재사용 확인', belongs_to:'프로젝트 소속', project_contains:'프로젝트 소속', has_source:'프로젝트 소속'}[e.relation] || e.relation || '관계');
const isReasoned = e => Boolean(e.relation_id && e.reason && Array.isArray(e.evidence) && e.evidence.length) && !['belongs_to','project_contains','contains_in_project','project_member','has_source'].includes(e.relation);
const reasoned = meta.edges.filter(isReasoned);
const statusName = s => ({candidate:'candidate · 미검증 학습 후보', 'verified-project':'verified-project · 프로젝트 검토 상태', shared:'shared · 공유 검토 상태', 'needs-review':'needs-review · 재검토 필요', 'evidence-reviewed':'근거 검토 완료 · 재사용 검증과 구분', 'source-reviewed':'원문 근거 검토 완료', 'source-reviewed-association':'원문 검토한 관련성 · 재사용 검증과 구분', 'registry-membership':'등록 소속', 'reviewed-source-relationship':'원문 관계 검토 완료', 'source-document':'원문 문서'}[s] || s || '미지정');
function el(tag, text, className) { const n = document.createElement(tag); if (text !== undefined) n.textContent = String(text); if (className) n.className = className; return n; }
function field(parent, key, value) { if (value === undefined || value === null || value === '') return; const row = el('div', undefined, 'cross-field'); row.append(el('div', key, 'cross-key'), el('div', Array.isArray(value) ? value.join(' · ') : value, 'cross-value')); parent.append(row); }
function option(select, value, label) { const n = el('option', label); n.value = value; select.append(n); }
function labeledSelect(parent, id, label) { const row = el('div', undefined, 'cross-row'); const lab = el('label', label); lab.htmlFor = id; const select = el('select', undefined, 'cross-select'); select.id = id; select.setAttribute('aria-label', label); row.append(lab, select); parent.append(row); return select; }

const controls = el('section'); controls.id = 'cross-controls'; controls.setAttribute('aria-label','프로젝트와 연결 근거');
controls.append(el('h2','그래프 설정'));
const projectFilter = labeledSelect(controls,'project-filter','프로젝트');
option(projectFilter,'','전체 프로젝트'); projectIds.forEach(p => option(projectFilter,p,projectName(p)));
const mode = labeledSelect(controls,'color-mode','색상 기준'); option(mode,'project','프로젝트'); option(mode,'community','커뮤니티');
const relatedRow = el('label', undefined, 'cross-row'); const related = el('input'); related.type='checkbox'; related.id='include-related'; related.checked=true;
relatedRow.append(related,el('span','연결된 다른 프로젝트 포함')); controls.append(relatedRow);
const picker = labeledSelect(controls,'relation-picker','연결 근거'); option(picker,'','근거 관계 선택');
reasoned.forEach(e => option(picker,String(e.native_id),`${relationName(e)} · ${nodeName(e.source)} ↔ ${nodeName(e.target)}`));
const actionRow = el('div',undefined,'cross-row'); const view = el('button','연결 근거 보기','cross-button'); view.type='button'; view.id='show-relationship';
const fit = el('button','전체 보기','cross-button'); fit.type='button'; fit.id='fit-project-graph'; actionRow.append(view,fit); controls.append(actionRow);
const summary = el('div',undefined,'cross-hint'); summary.id='project-view-summary'; summary.setAttribute('role','status'); controls.append(summary);
controls.append(el('div','사각형=프로젝트 · 다이아몬드=공통 주제 · 원형=지식. 프로젝트의 상태는 라벨에 표시합니다. 실선은 저장된 관계, 주황 점선은 연결 근거, 녹색 점선은 확인된 참고 기록입니다. 지난 기록은 선택했을 때 연결을 보여주며 현재 진행 중이라는 뜻은 아닙니다.','cross-hint'));
const sidebar = document.getElementById('sidebar'); sidebar.insertBefore(controls,document.getElementById('search-wrap'));
const projectLegend = el('div'); projectLegend.id='project-legend-wrap'; projectLegend.append(el('h3','프로젝트'));
const nativeLegend = document.getElementById('legend-wrap'); sidebar.insertBefore(projectLegend,nativeLegend);
projectIds.forEach(pid => { const count = meta.nodes.filter(n => projectsFor(n).includes(pid)).length; const row=el('button',undefined,'project-legend-item'); row.type='button'; row.dataset.projectId=pid; const dot=el('span',undefined,'project-dot'); dot.style.background=colorFor(pid); row.append(dot,el('span',projectName(pid),'project-nav-name'),el('small','상태 미확인'));row.setAttribute('aria-pressed','false'); row.addEventListener('click',()=>{projectFilter.value=pid;applyView(true);showProject(pid);}); projectLegend.append(row); });

function allowedNodes() {
  const pid=projectFilter.value; if (!pid) return new Set(RAW_NODES.map(n=>String(n.id)));
  const allowed=new Set(meta.nodes.filter(n=>projectsFor(n).includes(pid)).map(n=>String(n.id)));
  const passes=related.checked ? 2 : 1;
  for(let i=0;i<passes;i++) for(const edge of reasoned) {
    const a=String(edge.source), b=String(edge.target), na=nodeMeta.get(a), nb=nodeMeta.get(b);
    if(allowed.has(a) && (related.checked || (nb && nb.kind==='topic'))) allowed.add(b);
    if(allowed.has(b) && (related.checked || (na && na.kind==='topic'))) allowed.add(a);
  }
  return allowed;
}
let allowed=allowedNodes();
let displayedSelection=null,restoringRoute=false,evidenceOpener=null;
function saveView(){if(restoringRoute)return;UI.saveView(sessionStorage,UI.href(location.pathname,UI.route(location.search)),{position:network.getViewPosition?.(),scale:network.getScale?.(),scroll:document.getElementById('sidebar').scrollTop});}
for(const name of ['dragEnd','zoom','animationFinished'])network.on(name,saveView);document.addEventListener('pointerdown',saveView,true);document.addEventListener('keydown',saveView,true);window.addEventListener('pagehide',saveView);
function currentRoute(){return {project:projectFilter.value,node:displayedSelection?.kind==='node'?displayedSelection.id:null,relation:displayedSelection?.kind==='edge'?(edgeMeta.get(displayedSelection.id)?.relation_id||String(displayedSelection.id)):displayedSelection?.kind==='receipt'?displayedSelection.id:null,view:mode.value};}
function workspaceHref(){const picked=displayedSelection,owner=picked?.kind==='node'?projectsFor(nodeMeta.get(picked.id))[0]:picked?.kind==='edge'?projectsFor(nodeMeta.get(String(edgeMeta.get(picked.id)?.source)))[0]:picked?.project;return UI.href('/',{...currentRoute(),project:projectFilter.value||owner||'',view:'work'});}
function rememberRoute(){if(restoringRoute)return;const url=UI.href('/graph.html',currentRoute());if(location.pathname+location.search!==url)history.pushState(null,'',url);const home=document.querySelector('.graph-activity-head a');if(home)home.href=workspaceHref();}
function openEvidence(){const host=document.getElementById('info-panel');if(!restoringRoute)evidenceOpener=document.activeElement;host.hidden=false;}
function closeEvidence(){document.getElementById('info-panel').hidden=true;displayedSelection=null;network.unselectAll();rememberRoute();(evidenceOpener?.isConnected?evidenceOpener:searchInput).focus({preventScroll:true});}
function restoreRoute(){const r=UI.route(location.search);restoringRoute=true;projectFilter.value=projectIds.includes(r.project)?r.project:'';if(['project','community'].includes(r.view))mode.value=r.view;displayedSelection=null;applyView(false);
 if(r.node&&nodeMeta.has(r.node)){const n=nodeMeta.get(r.node);if(!nodesDS.get(n.id)?.hidden){network.selectNodes([n.id]);showInfo(n.id);}}
 else if(r.relation){const e=[...edgeMeta.values()].find(e=>e.relation_id===r.relation||String(e.native_id)===r.relation);if(e&&!nodesDS.get(e.source)?.hidden&&!nodesDS.get(e.target)?.hidden){network.selectEdges([e.native_id]);showEdge(e.native_id,false);}}
 else if(projectFilter.value)showProject(projectFilter.value);
 if(!displayedSelection){document.getElementById('info-content').replaceChildren(el('p',r.node||r.relation?'현재 구조에서 이 선택을 확인할 수 없습니다.':'프로젝트나 지식을 선택하세요.'));}
 const saved=UI.readView(sessionStorage,UI.href(location.pathname,UI.route(location.search)));if(saved?.position&&saved.scale)network.moveTo({position:saved.position,scale:saved.scale,animation:false});if(saved)document.getElementById('sidebar').scrollTop=saved.scroll||0;restoringRoute=false;
}
const close=el('button','닫기','cross-button');close.type='button';close.id='close-graph-evidence';close.addEventListener('click',closeEvidence);document.getElementById('info-panel').prepend(close);
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&displayedSelection){e.preventDefault();closeEvidence();}});
window.addEventListener('popstate',restoreRoute);
function applyView(doFit) {
  allowed=allowedNodes(); const communityMode=mode.value==='community';
  const updates=RAW_NODES.map(n=>{
    const m=nodeMeta.get(String(n.id)) || {}, pid=projectsFor(m)[0];
    const hidden=!allowed.has(String(n.id)) || (communityMode && typeof hiddenCommunities!=='undefined' && hiddenCommunities.has(n.community));
    const update={id:n.id,hidden,color:communityMode ? nativeColors.get(String(n.id)) : {background:colorFor(pid),border:colorFor(pid),highlight:{background:colorFor(pid),border:colorFor(pid)},hover:{background:colorFor(pid),border:colorFor(pid)}}};
    const tooltip=el('div',`${m.label||n.label} · 실제 유형: ${m.kind||'미지정'} · ${m.kind==='project'?'사각형=프로젝트':m.kind==='topic'?'다이아몬드=공통 주제':'원형=그 외 지식'}`);update.title=tooltip;
    if(m.kind==='project') Object.assign(update,{shape:'box',size:24,margin:10,borderWidth:2,borderWidthSelected:3,chosen:false,color:{background:'#f4f1e7',border:colorFor(pid),highlight:{background:'#e1eee8',border:colorFor(pid)},hover:{background:'#fcf8ed',border:colorFor(pid)}},font:Object.assign({},n.font,{size:16,color:'#182b28',strokeWidth:0})});
    if(m.kind==='topic') Object.assign(update,{shape:'diamond',size:22,color:{background:'#f3cf75',border:'#f6df9f',highlight:{background:'#fff4d3',border:'#e7ae42'}},chosen:false,font:Object.assign({},n.font,{size:13,color:'#302714',strokeWidth:0})});
    return update;
  }); nodesDS.update(updates);
  edgesDS.update(meta.edges.map(e=>({id:e.native_id,hidden:!allowed.has(String(e.source)) || !allowed.has(String(e.target)),...(isReasoned(e)?{color:{color:'#e5a84d',highlight:'#ffe5ac',opacity:0.9},width:2.5,dashes:true}: {})})));
  nativeLegend.style.display=communityMode?'':'none'; projectLegend.style.display='';
  for(const row of [...projectLegend.children].filter(row=>row.dataset.projectId))row.setAttribute('aria-pressed',String(row.dataset.projectId===projectFilter.value));
  const visible=nodesDS.get().filter(n=>!n.hidden); const visibleIds=new Set(visible.map(n=>String(n.id)));
  // Filtering must not leave details or search picks for a hidden item.
  searchResults.replaceChildren(); searchResults.style.display='none';
  let selectionHidden=false;
  if(displayedSelection && displayedSelection.kind==='node') selectionHidden=!visibleIds.has(String(displayedSelection.id));
  if(displayedSelection && displayedSelection.kind==='edge') {
    const selectedEdge=edgeMeta.get(displayedSelection.id);
    selectionHidden=!selectedEdge || !visibleIds.has(String(selectedEdge.source)) || !visibleIds.has(String(selectedEdge.target));
  }
  if(selectionHidden) {
    displayedSelection=null; network.unselectAll();
    document.querySelector('#info-panel h3').textContent='선택한 항목';
    const message=el('span','현재 필터에서 노드나 연결 근거를 선택하세요.','empty');
    document.getElementById('info-content').replaceChildren(message);
  }
  const visibleRelations=reasoned.filter(e=>visibleIds.has(String(e.source)) && visibleIds.has(String(e.target)));
  const count=visibleRelations.length, priorRelation=picker.value;
  picker.replaceChildren(); option(picker,'','근거 관계 선택');
  visibleRelations.forEach(e=>option(picker,String(e.native_id),`${relationName(e)} · ${nodeName(e.source)} ↔ ${nodeName(e.target)}`));
  if(visibleRelations.some(e=>String(e.native_id)===priorRelation)) picker.value=priorRelation;
  summary.textContent=`표시 ${visible.length}개 노드 · 근거 관계 ${count}개 · ${communityMode?'커뮤니티 색상':'프로젝트 색상'}`;
  if(document.dispatchEvent && typeof Event !== 'undefined') document.dispatchEvent(new Event('graphify-view-changed'));
  if(doFit && visible.length) network.fit({nodes:visible.map(n=>n.id),animation:true});
}
function evidenceDetails(parent, evidence) {
  (Array.isArray(evidence)?evidence:[]).forEach((ev,i)=>{
    const box=el('section',undefined,'cross-evidence'); box.append(el('b',`근거 ${i+1} · ${projectName(ev.project_id || '')}`));
    field(box,'원문',ev.relative_path || ev.absolute_path || ev.path);
    if(ev.absolute_path && ev.relative_path) field(box,'현재 파일 경로',ev.absolute_path);
    const start=ev.line_start ?? ev.start, end=ev.line_end ?? ev.end;
    field(box,'줄',start===undefined ? ev.source_location : `${start}–${end ?? start}`);
    if(ev.sha256 || ev.source_sha256) { const row=el('div',undefined,'cross-field'); row.append(el('div','SHA256','cross-key'),el('code',ev.sha256 || ev.source_sha256)); box.append(row); }
    if(ev.excerpt || ev.quote) box.append(el('blockquote',ev.excerpt || ev.quote));
    field(box,'출처 상태',statusName(ev.source_status || ev.status || ev.result)); parent.append(box);
  });
}
function showEdge(nativeId, doFocus) {
  const e=edgeMeta.get(Number(nativeId)); if(!e) return;
  openEvidence();displayedSelection={kind:'edge',id:e.native_id};
  document.querySelector('#info-panel h3').textContent='연결 근거';
  const panel=document.getElementById('info-content'); panel.replaceChildren(); panel.append(el('b',`${nodeName(e.source)} ↔ ${nodeName(e.target)}`));
  field(panel,'관계',relationName(e)); field(panel,'연결 이유',e.reason || `원문에서 추출한 ${e.relation || '관계'}`);
  field(panel,'관계 검토 상태',statusName(e.review_status || e.confidence));
  const endpoints=[nodeMeta.get(String(e.source)),nodeMeta.get(String(e.target))];
  field(panel,'프로젝트',[...new Set(endpoints.flatMap(projectsFor))].map(projectName));
  field(panel,'양 끝 노드 상태',endpoints.map(n=>`${n ? n.label : '?'}: ${statusName(n && n.status)}`));
  field(panel,'한계',e.limitations); field(panel,'관계 ID',e.relation_id);
  evidenceDetails(panel,e.evidence);
  if(!Array.isArray(e.evidence) || !e.evidence.length) {field(panel,'추출 출처',e.source_file);field(panel,'출처 줄',e.source_location);field(panel,'출처 SHA256',e.source_sha256);}
  const raw=el('details');raw.append(el('summary','원시 관계 메타데이터'),el('pre',JSON.stringify(e,null,2)));panel.append(raw);
  rememberRoute();const listLink=el('a','목록에서 선택 보기 ↗');listLink.href=workspaceHref();panel.append(listLink);if(typeof CustomEvent!=='undefined')document.dispatchEvent(new CustomEvent('graphify-relation-selected'));
  if(doFocus) {network.selectEdges([e.native_id]);network.fit({nodes:[e.source,e.target],animation:true});}
}

showInfo=function(nodeId) {
  const n=nodeMeta.get(String(nodeId)); if(!n) return;
  openEvidence();displayedSelection={kind:'node',id:String(nodeId)};
  document.querySelector('#info-panel h3').textContent='선택한 항목';
  const panel=document.getElementById('info-content');panel.replaceChildren(el('h2',n.label));
  const details=el('section',undefined,'cross-meta');
  field(details,'프로젝트',projectsFor(n).map(projectName));
  if(n.kind!=='project')field(details,'유형',({topic:'공통 주제',lesson:'학습',document:'지식'}[n.kind]||'지식'));
  if(n.status && n.kind!=='project')field(details,'검토 상태',statusName(n.status || n.review_status));
  if(n.kind!=='project')field(details,'설명',n.description || n.rationale);
  const provenance=el('details',undefined,'source-details');provenance.append(el('summary','출처와 검증 정보'));
  field(provenance,'원문',n.original_relative_path || n.original_source_file || n.source_file);
  field(provenance,'원문 줄',n.source_location);field(provenance,'SHA256',n.source_sha256);field(provenance,'학습 UUID',n.lesson_id);
  if(n.display_only)field(provenance,'구분','표시용 프로젝트 위치 · 저장된 지식 노드 아님');
  details.append(provenance);
  const links=reasoned.filter(e=>String(e.source)===String(nodeId) || String(e.target)===String(nodeId));
  if(links.length) {field(details,'연결 이유',`${links.length}개`);links.slice(0,16).forEach(e=>{const b=el('button',`${relationName(e)} · ${nodeName(String(e.source)===String(nodeId)?e.target:e.source)}`,'cross-button cross-link-button');b.type='button';b.addEventListener('click',()=>showEdge(e.native_id,true));details.append(b);});}
  const raw=el('details');raw.append(el('summary','원시 지식 메타데이터'),el('pre',JSON.stringify(n,null,2)));details.append(raw);panel.append(details);rememberRoute();if(n.kind!=='project'){const listLink=el('a','목록에서 선택 보기 ↗');listLink.href=workspaceHref();panel.append(listLink);}
  if(typeof CustomEvent!=='undefined') document.dispatchEvent(new CustomEvent('graphify-node-selected',{detail:{project_id:n.kind==='project'?n.project_id:null}}));
};
network.on('click',p=>{if(!p.nodes.length && p.edges.length) showEdge(p.edges[0],false);else if(!p.nodes.length && !p.edges.length){displayedSelection=null;rememberRoute();}});
view.addEventListener('click',()=>{if(picker.value!=='') showEdge(Number(picker.value),true);});
picker.addEventListener('change',()=>{if(picker.value!=='') showEdge(Number(picker.value),true);});
projectFilter.addEventListener('change',()=>{applyView(true);rememberRoute();}); mode.addEventListener('change',()=>{applyView(false);rememberRoute();}); related.addEventListener('change',()=>applyView(true));
fit.addEventListener('click',()=>applyView(true));
document.addEventListener('change',e=>{if(e.target.closest && e.target.closest('#legend-wrap')) applyView(false);});

// Retain the native search UI, with results restricted to the visible view.
searchInput.addEventListener('input',event=>{
  event.stopImmediatePropagation(); const q=searchInput.value.toLowerCase().trim(); searchResults.replaceChildren();
  if(!q) {searchResults.style.display='none';return;}
  const matches=RAW_NODES.filter(n=>!nodesDS.get(n.id).hidden && (n.label.toLowerCase().includes(q) || projectsFor(nodeMeta.get(String(n.id))).some(p=>projectName(p).toLowerCase().includes(q)))).slice(0,20);
  searchResults.style.display=matches.length?'block':'none';
  matches.forEach(n=>{const item=el('button',n.label,'search-item');item.type='button';item.style.borderLeft=`3px solid ${colorFor(projectsFor(nodeMeta.get(String(n.id)))[0])}`;item.addEventListener('click',event=>{focusNode(n.id);evidenceOpener=searchInput;searchResults.style.display='none';searchInput.value='';if(event?.detail===0){const heading=document.querySelector('#info-content h2');heading?.setAttribute('tabindex','-1');heading?.focus({preventScroll:true});}});searchResults.append(item);});
},true);
searchInput.addEventListener('keydown',event=>{if(['ArrowDown','ArrowUp'].includes(event.key)&&searchResults.children.length){event.preventDefault();searchResults.children[event.key==='ArrowDown'?0:searchResults.children.length-1].focus();}if(event.key==='Enter'&&searchResults.firstElementChild){event.preventDefault();searchResults.firstElementChild.click();}});
searchResults.addEventListener('keydown',event=>{const rows=[...searchResults.children],index=rows.indexOf(document.activeElement);if(['ArrowDown','ArrowUp'].includes(event.key)){event.preventDefault();rows[(index+(event.key==='ArrowDown'?1:rows.length-1))%rows.length]?.focus();}if(event.key==='Escape'){searchResults.style.display='none';searchInput.focus({preventScroll:true});}});
try { const requested=new URLSearchParams(location.search).get('project'); if(projectIds.includes(requested))projectFilter.value=requested; } catch {}
function showProject(pid){const n=[...nodeMeta.values()].find(n=>n.kind==='project'&&projectsFor(n).includes(pid));if(n){network.selectNodes([n.id]);showInfo(n.id);document.dispatchEvent(new CustomEvent('graphify-project-selected',{detail:pid}));}}
window.GraphifyGraph={nodeMeta,edgeMeta,projectFilter,projectsFor,colorFor,applyView,showProject,restoreRoute,workspaceHref,rememberRoute,camera,selection:()=>displayedSelection,setReceiptRoute(id,project,restore=false){const prior=restoringRoute;restoringRoute=restore;displayedSelection={kind:'receipt',id,project};rememberRoute();restoringRoute=prior;},revision:meta.revision};
const canvas=document.querySelector('#graph canvas');if(canvas){canvas.setAttribute('aria-label','지식 그래프 · 키보드로 프로젝트 목록에서 선택할 수 있습니다');canvas.setAttribute('role','img');}
restoreRoute();
})();"""
