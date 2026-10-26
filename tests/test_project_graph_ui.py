"""Provenance preservation and untrusted-data boundary for the HTML overlay."""
from pathlib import Path
import importlib.util
import json
import re
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("project_graph_ui", ROOT / "integration/project_graph_ui.py")
ui = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ui)


def native_fixture():
    return b'''<!doctype html><body><div id="sidebar"></div><div id="info-content"></div><input id="search">
const RAW_NODES = [{"id":"a","label":"A"},{"id":"b","label":"B"}];
const RAW_EDGES = [{"from":"a","to":"b","label":"shares_topic"}];
const nodesDS = {}; const edgesDS = {}; const network = {};
function showInfo(id) {}
</body>'''


def payload(output):
    text = output.decode()
    data = re.search(r"const meta = (\{.*?\});\n", text).group(1)
    return json.loads(data), data


class ProjectEvidenceUI(unittest.TestCase):
    def setUp(self):
        self.graph = {
            "nodes": [{"id": "a", "label": "A", "project_id": "p1", "status": "candidate", "kind": "lesson"},
                      {"id": "b", "label": "B", "project_id": "p2", "kind": "topic"}],
            "links": [{"source": "a", "target": "b", "relation": "shares_topic", "relation_id": "rel-1",
                       "reason": "Both sources discuss the same boundary", "review_status": "evidence-reviewed",
                       "limitations": ["No runtime reuse claim"],
                       "evidence": [{"project_id": "p1", "relative_path": "README.md", "sha256": "a" * 64,
                                     "line_start": 2, "line_end": 4, "excerpt": "source passage", "source_status": "candidate"}]}],
        }

    def test_provenance_and_candidate_state_survive_native_export_loss(self):
        data, _ = payload(ui.enhance_html(native_fixture(), self.graph, {"p1": "One", "p2": "Two"}))
        self.assertEqual(data["nodes"][0]["status"], "candidate")
        self.assertEqual(data["edges"][0]["evidence"], self.graph["links"][0]["evidence"])
        self.assertEqual(data["edges"][0]["evidence"][0]["source_status"], "candidate")
        self.assertEqual(data["edges"][0]["limitations"], ["No runtime reuse claim"])
        self.assertEqual(data["edges"][0]["native_id"], 0)
        self.assertEqual(self.graph["nodes"][0]["status"], "candidate")

    def test_script_terminator_and_html_attributes_remain_inert_data(self):
        attack = '</script><img src=x onerror="alert(1)">\u2028&'
        self.graph["nodes"][0]["label"] = attack
        self.graph["links"][0]["reason"] = attack
        self.graph["links"][0]["evidence"][0]["excerpt"] = attack
        output = ui.enhance_html(native_fixture(), self.graph, {"p1": attack})
        data, serialized = payload(output)
        self.assertNotIn("<", serialized)
        self.assertNotIn("&", serialized)
        self.assertEqual(data["projects"]["p1"], attack)
        self.assertEqual(data["edges"][0]["evidence"][0]["excerpt"], attack)
        self.assertNotIn(b"<img", output)
        self.assertEqual(output.count(b"</script>"), 3)

    def test_different_graph_or_missing_native_contract_is_rejected(self):
        self.graph["links"][0]["target"] = "missing"
        with self.assertRaisesRegex(ValueError, "edge identities"):
            ui.enhance_html(native_fixture(), self.graph, {})
        with self.assertRaisesRegex(ValueError, "contract changed"):
            ui.enhance_html(b"<body>unrelated page</body>", self.graph, {})

    def test_double_injection_is_rejected_and_original_native_bytes_preserved(self):
        output = ui.enhance_html(native_fixture(), self.graph, {})
        original_prefix = native_fixture().split(b"</body>")[0]
        self.assertTrue(output.startswith(original_prefix))
        self.assertTrue(output.endswith(b"</body>"))
        with self.assertRaisesRegex(ValueError, "already present"):
            ui.enhance_html(output, self.graph, {})

    def test_current_native_export_and_injected_javascript_parse(self):
        import networkx as nx
        from graphify.export import to_html
        graph = self.graph
        native = nx.DiGraph()
        for row in graph["nodes"]:
            native.add_node(row["id"], **{k: v for k, v in row.items() if k != "id"})
        for row in graph["links"]:
            native.add_edge(row["source"], row["target"], **{k: v for k, v in row.items() if k not in {"source", "target"}})
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "graph.html"
            self.assertTrue(to_html(native, {0: ["a", "b"]}, str(path), node_limit=5000))
            output = ui.enhance_html(path.read_bytes(), graph, {})
            data, _ = payload(output)
            self.assertEqual(len(data["nodes"]), len(graph["nodes"]))
            self.assertEqual(len(data["edges"]), len(graph["links"]))
        node = shutil.which("node")
        if not node:
            self.skipTest("Node syntax checker unavailable")
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "overlay.js"
            path.write_text(ui._JAVASCRIPT.replace("__PROJECT_EVIDENCE_DATA__", "{}"))
            result = subprocess.run([node, "--check", str(path)], text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_filter_clears_hidden_relation_details_selection_and_stale_search_results(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("Node behavior runner unavailable")
        self.graph["nodes"][1]["kind"] = "document"
        self.graph["nodes"][0]["kind"] = "project"
        data, _ = payload(ui.enhance_html(native_fixture(), self.graph, {"p1": "One", "p2": "Two"}))
        setup = r'''
const assert=require('node:assert/strict');
const elements=new Map();
class Element {
  constructor(tag){this.tag=tag;this.children=[];this.style={};this.dataset={};this.listeners={};this.value='';this.checked=false;this._text='';}
  set id(v){this._id=v;elements.set(v,this);} get id(){return this._id;}
  set textContent(v){this._text=String(v);this.children=[];} get textContent(){return this._text+this.children.map(n=>n.textContent).join('');}
  prepend(...nodes){this.children.unshift(...nodes);}append(...nodes){this.children.push(...nodes);} replaceChildren(...nodes){this.children=[];this._text='';this.append(...nodes);}
  insertBefore(n){this.children.push(n);} setAttribute(){} addEventListener(type,fn){(this.listeners[type] ||= []).push(fn);}
  get firstElementChild(){return this.children[0];}
}
const GraphifyUI=require(process.argv[2]);const sessionStorage={getItem(){return null},setItem(){}};const location={pathname:'/graph.html',search:''},history={pushState(){}};function matchMedia(){return {matches:false,addEventListener(){}};}const window={addEventListener(){}};const document={createElement:t=>new Element(t),getElementById:id=>elements.get(id),querySelector:()=>header,addEventListener:()=>{},dispatchEvent:()=>{}};
for(const id of ['sidebar','search-wrap','legend-wrap','info-panel','info-content','search','search-results']){const e=new Element('div');e.id=id;}
const header=new Element('h3');
const RAW_NODES=[{id:'a',label:'A',color:{background:'#123'},font:{}},{id:'b',label:'B',color:{background:'#456'},font:{}}];
const RAW_EDGES=[{from:'a',to:'b'}];
const dataSet=rows=>{const m=new Map(rows.map(x=>[x.id,{...x}]));return{get:id=>id===undefined?[...m.values()]:m.get(id),update:rows=>rows.forEach(x=>m.set(x.id,{...(m.get(x.id)||{}),...x}))};};
const nodesDS=dataSet(RAW_NODES),edgesDS=dataSet([{id:0,from:'a',to:'b'}]);
const network={selectedEdges:[],unselected:0,on(){},fit(){},selectNodes(){},selectEdges(ids){this.selectedEdges=ids;},unselectAll(){this.selectedEdges=[];this.unselected++;}};
const searchInput=elements.get('search'),searchResults=elements.get('search-results'),hiddenCommunities=new Set();
function showInfo(){} function focusNode(){}
'''
        verify = r'''
assert.equal(nodesDS.get('a').font.color,'#182b28');assert.equal(nodesDS.get('a').chosen,false);assert.equal(nodesDS.get('a').color.hover.background,'#fcf8ed');assert.equal(nodesDS.get('a').color.highlight.background,'#e1eee8');
const picker=elements.get('relation-picker'); picker.value='0';picker.listeners.change[0]();
assert.match(elements.get('info-content').textContent,/Both sources/);
assert.deepEqual(network.selectedEdges,[0]);
searchResults.append(new Element('div'));searchResults.style.display='block';
elements.get('include-related').checked=false;
const filter=elements.get('project-filter');filter.value='p1';filter.listeners.change[0]();
assert.equal(nodesDS.get('b').hidden,true);
assert.deepEqual(network.selectedEdges,[]);assert.equal(network.unselected,1);
assert.match(elements.get('info-content').textContent,/현재 필터에서 노드나 연결 근거를 선택하세요/);
assert.doesNotMatch(elements.get('info-content').textContent,/Both sources/);
assert.equal(searchResults.children.length,0);assert.equal(searchResults.style.display,'none');
assert.equal(picker.children.length,1);
console.log('hidden relationship state cleared');
'''
        script = setup + ui._JAVASCRIPT.replace("__PROJECT_EVIDENCE_DATA__", ui._script_json(data)) + verify
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "filter-regression.js"
            path.write_text(script)
            result = subprocess.run([node, str(path), str(ROOT/'integration/ui_context.js')], text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("hidden relationship state cleared", result.stdout)


if __name__ == "__main__":
    unittest.main()
