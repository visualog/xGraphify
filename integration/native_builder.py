#!/usr/bin/env python3
"""Stage the bounded corpus and orchestrate Graphify's own build APIs.

Importing this module uses only the standard library. Graphify is imported only
by build()/export_html(), after the separately audited runtime is installed. The host
agent extraction input is explicit JSON; no provider, hook, install or auto
refresh is invoked.  Original project files are read-only inputs.
"""
from __future__ import annotations

import argparse
import base64
from collections import Counter
from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime, timezone
import fcntl
import hashlib
import importlib.metadata
import importlib.util
import json
import os
from pathlib import Path
import re
import tempfile
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
# The checkout is an explicit trusted code boundary, independent of cwd and
# PYTHONPATH. Third-party dependencies still come from the selected interpreter.
sys.path.insert(0, str(ROOT / "src"))


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def regular(path):
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise ValueError("Expected a regular file: " + str(path))
    if any(p.is_symlink() for p in path.parents):
        raise ValueError("Symlinked source parent: " + str(path))
    return path.read_bytes()


def atomic_bytes(path, raw):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink() or any(p.is_symlink() for p in path.parents):
        raise ValueError("Refuse symlink write: " + str(path))
    descriptor, temporary = tempfile.mkstemp(prefix=".official-", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def write_json(path, data):
    atomic_bytes(path, (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode())


def copy_once(path, raw):
    path = Path(path)
    if path.exists():
        if regular(path) != raw:
            raise ValueError("Existing staged input differs: " + str(path))
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(raw)


def identifier(value):
    value = re.sub(r"[^a-z0-9]+", "_", str(value).lower()).strip("_")
    return value or "concept"


def stem_for(relative):
    return identifier(str(Path(relative).with_suffix("")))


def parse_lesson(text):
    matches = re.findall(r"```json\s*\n(.*?)\n```", text, re.S)
    for body in matches:
        try:
            value = json.loads(body)
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict) and "lesson_id" in value:
            return value
    raise ValueError("No structured lesson JSON in the canonical source")


def lesson_fragment(lesson, source, *, original_sha=None, origin="current-host-structured-lesson"):
    """Extract an explicit candidate record without upgrading its truth status."""
    source = Path(source).resolve()
    node_id = stem_for(source.name) + "_lesson_" + identifier(lesson["lesson_id"])
    body = lesson.get("body", {})
    rationale = "\n".join(str(body.get(k, "")) for k in ("symptom", "cause", "resolution"))
    rationale += "\nApplicable: " + json.dumps(lesson.get("applies_to", {}), ensure_ascii=False)
    rationale += "\nExcluded: " + json.dumps(lesson.get("does_not_apply_to", []), ensure_ascii=False)
    rationale += "\nVerification: " + json.dumps(lesson.get("verification", {}), ensure_ascii=False)
    raw = regular(source)
    node = {
        "id": node_id, "label": lesson["title"], "file_type": "rationale",
        "source_file": str(source), "source_location": "L1-L" + str(len(raw.decode().splitlines())),
        "_origin": "semantic", "rationale": rationale,
        "kind": "lesson", "lesson_id": lesson["lesson_id"],
        "status": lesson["status"], "source_projects": lesson["source_projects"],
        "project_id": lesson["source_projects"][0], "source_sha256": sha(raw),
        "original_sha256": original_sha or sha(raw), "extraction_provenance": origin,
        "attributes": {"lesson_id": lesson["lesson_id"], "tags": lesson.get("tags", []),
                       "status": lesson["status"], "scope": lesson["scope"],
                       "source_task": lesson["source_task"]},
    }
    return {"nodes": [node], "edges": [], "hyperedges": []}




def document_fragment(row, annotation, corpus):
    source = corpus / row["corpus_relative_path"]
    text = regular(source).decode("utf-8")
    doc_id = stem_for(row["corpus_relative_path"]) + "_document"
    title = next((line.lstrip("# ") for line in text.splitlines() if line.startswith("# ")), row["relative_path"])
    common = {"source_file": str(source), "_origin": "semantic", "kind": "document",
              "project_id": row["project_id"], "source_projects": [row["project_id"]],
              "source_sha256": row["sha256"], "original_source_file": row["absolute_path"],
              "original_relative_path": row["relative_path"], "status": row["status"],
              "extraction_provenance": row["extraction_provenance"]}
    nodes = [{**common, "id": doc_id, "label": title, "file_type": "document", "source_location": "L1",
              "rationale": annotation.get("summary", ""), "attributes": {"project_label": row["project_label"], "path": row["relative_path"]}}]
    edges, lookup = [], {}
    for concept in annotation.get("concepts", []):
        short = concept["id"].split("::")[-1]
        nid = stem_for(row["corpus_relative_path"]) + "_" + identifier(short)
        if nid in {n["id"] for n in nodes}:
            raise ValueError("Duplicate deterministic semantic node: " + nid)
        lookup[concept["id"]] = nid
        start, end = concept.get("line_start", 1), concept.get("line_end", 1)
        nodes.append({**common, "id": nid, "label": concept["label"], "file_type": "concept",
                      "source_location": f"L{start}-L{end}",
                      "rationale": "\n".join(text.splitlines()[start - 1:end]),
                      "attributes": {"aliases": concept.get("aliases", [])}})
        edges.append({"source": doc_id, "target": nid, "relation": "contains", "confidence": "EXTRACTED",
                      "confidence_score": 1.0, "source_file": str(source), "source_location": f"L{start}-L{end}",
                      "weight": 1.0, "_origin": "semantic"})
    for rel in annotation.get("relations", []):
        if rel["source"] not in lookup or rel["target"] not in lookup:
            raise ValueError("Semantic relation endpoint outside document")
        edges.append({"source": lookup[rel["source"]], "target": lookup[rel["target"]], "relation": rel["relation"],
                      "confidence": "EXTRACTED", "confidence_score": 1.0,
                      "source_file": str(source), "source_location": "L" + str(rel.get("evidence_line", 1)),
                      "weight": 1.0, "_origin": "semantic", "extraction_provenance": row["extraction_provenance"]})
    return {"nodes": nodes, "edges": edges, "hyperedges": []}




@contextmanager
def isolated_native_global(root):
    """Bind the native module's documented globals; never override HOME."""
    import graphify.global_graph as module
    saved = (module._GLOBAL_DIR, module._GLOBAL_GRAPH, module._GLOBAL_MANIFEST)
    module._GLOBAL_DIR = Path(root) / "global"
    module._GLOBAL_GRAPH = module._GLOBAL_DIR / "global-graph.json"
    module._GLOBAL_MANIFEST = module._GLOBAL_DIR / "global-manifest.json"
    try:
        yield module
    finally:
        module._GLOBAL_DIR, module._GLOBAL_GRAPH, module._GLOBAL_MANIFEST = saved


def effective_extraction(root):
    root = Path(root)
    extraction = read_json(root / "input/extraction.json")
    registry_path = root / "runtime/learning-registry.json"
    live = read_json(registry_path) if registry_path.exists() else {"records": {}, "invalidations": {}}
    for node in extraction["nodes"]:
        if node.get("lesson_id") in live.get("invalidations", {}):
            node["status"] = "needs-review"
            node["attributes"]["status"] = "needs-review"
    for item in live.get("records", {}).values():
        source = Path(item["native_memory_path"])
        raw = regular(source)
        if sha(raw) != item["sha256"]:
            raise ValueError("Native authoritative memory changed: " + str(source))
        lesson = parse_lesson(raw.decode("utf-8"))
        if lesson["lesson_id"] in live.get("invalidations", {}):
            lesson["status"] = "needs-review"
        fragment = lesson_fragment(lesson, source, origin="native-save-result-authoritative-host-structured-input")
        extraction["nodes"].extend(fragment["nodes"])
    extraction["provenance"]["new_authoritative_native_memory_records"] = len(live.get("records", {}))
    return extraction


def scoped_detection(detection, nodes):
    """Scope native detection metadata to files represented in this output."""
    source_files = sorted({n["source_file"] for n in nodes if n.get("source_file")})
    value = deepcopy(detection)
    value["files"] = {kind: [path for path in paths if path in source_files]
                      for kind, paths in detection["files"].items()}
    classified = {path for paths in value["files"].values() for path in paths}
    # Native save-result files live outside the copied corpus. They are explicit
    # structured document inputs, and their addition must be visible in reports.
    extra = [path for path in source_files if path not in classified]
    value["files"].setdefault("document", []).extend(extra)
    value["supplemental_native_memory_files"] = extra
    value["total_files"] = len(source_files)
    value["total_words"] = sum(len(regular(path).decode("utf-8").split()) for path in source_files)
    value.pop("warning", None)  # the full-corpus warning has a different scope
    return value


def integration_module(name):
    """Load a named local integration from its fixed file, never cwd/PATH."""
    if name not in {"cross_project_relations", "project_graph_ui"}:
        raise ValueError("Unknown integration module")
    path = HERE / (name + ".py")
    regular(path)
    spec = importlib.util.spec_from_file_location("graphify_local_" + name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def postprocess_html(html_path, root, graph=None):
    """Record official bytes, then apply audited local preview additions."""
    html_path = Path(html_path)
    native_html = regular(html_path)
    old_rule = b"#graph { flex: 1; }"
    new_rule = b"#graph { flex: 1; min-width: 0; }"
    if native_html.count(old_rule) != 1:
        raise ValueError("Unexpected native HTML graph layout contract")
    served = native_html.replace(old_rule, new_rule)
    html_export = {"native_sha256": sha(native_html), "vendored": False,
                   "layout_fix": {"before": old_rule.decode(), "after": new_rule.decode(),
                                  "reason": "Let the flex canvas shrink so the sidebar stays visible"}}
    asset = Path(root) / "runtime/assets/vis-network.min.js"
    # Keep the native script bytes/SRI and UI logic. Only its URL changes after
    # the independently downloaded local asset matches the pinned SRI.
    if asset.is_file():
        expected_sri = "sha384-Ux6phic9PEHJ38YtrijhkzyJ8yQlH8i/+buBR8s3mAZOJrP1gwyvAcIYl3GWtpX1"
        asset_raw = regular(asset)
        observed_sri = "sha384-" + base64.b64encode(hashlib.sha384(asset_raw).digest()).decode()
        if observed_sri != expected_sri:
            raise ValueError("Local vis-network asset does not match native export SRI")
        upstream = b"https://unpkg.com/vis-network@9.1.6/standalone/umd/vis-network.min.js"
        if served.count(upstream) != 1:
            raise ValueError("Unexpected native HTML script contract")
        served = served.replace(upstream, b"/assets/vis-network.min.js")
        html_export.update(vendored=True, asset_sha256=sha(asset_raw), sri=observed_sri,
                           upstream_url=upstream.decode(), served_url="/assets/vis-network.min.js")
    if graph is not None:
        labels = {p["project_id"]: p["label"] for p in read_json(Path(root) / "input/projects.json")["projects"] if p.get("enabled")}
        served = integration_module("project_graph_ui").enhance_html(served, graph, labels)
        html_export["project_relation_ui"] = {"revision": "project-evidence-v1",
                "module_sha256": sha(regular(HERE / "project_graph_ui.py")),
                "scope": "Local presentation of project identity and reviewed relationship evidence; native graph/search/export retained"}
    atomic_bytes(html_path, served)
    html_export["served_sha256"] = sha(served)
    return html_export


def export_html(root=ROOT):
    """Re-export only central HTML from the existing graph and saved partition."""
    root = Path(root).resolve()
    lock = root / "runtime/writer.lock"
    if lock.is_symlink():
        raise ValueError("Refuse symlink lock")
    with lock.open("a+") as stream:
        fcntl.flock(stream.fileno(), fcntl.LOCK_EX)
        try:
            return _export_html_locked(root)
        finally:
            fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


def _export_html_locked(root):
    root = Path(root).resolve()
    os.environ.update(GRAPHIFY_NO_AUTO_REFRESH="1", GRAPHIFY_QUERY_LOG_DISABLE="1",
                      GRAPHIFY_BACKEND="none", GRAPHIFY_OUT=str(root / "graphify-out"))
    from graphify.paths import load_node_link_graph
    from graphify.export import to_html
    from graphify.reflect import load_learning_overlay
    output = root / "graphify-out"
    graph_path = output / "graph.json"
    inputs = [graph_path, output / ".graphify_analysis.json", output / ".graphify_labels.json"]
    overlay_path = output / ".graphify_learning.json"
    tracked = inputs + [overlay_path]
    before = {str(path): sha(regular(path)) if path.exists() else None for path in tracked}
    G = load_node_link_graph(graph_path)
    analysis = read_json(inputs[1])
    communities = {int(cid): members for cid, members in analysis["communities"].items()}
    labels = {int(cid): label for cid, label in read_json(inputs[2]).items()}
    learning_overlay = load_learning_overlay(output / "graph.html")
    previous_html_sha = sha(regular(output / "graph.html"))
    # The official exporter writes to an isolated temporary output. Publish the
    # postprocessed result atomically, leaving graph/analysis/report untouched.
    with tempfile.TemporaryDirectory(prefix="html-export-", dir=root / "runtime") as directory:
        temporary = Path(directory) / "graphify-out/graph.html"
        temporary.parent.mkdir()
        if not to_html(G, communities, str(temporary), community_labels=labels, node_limit=5000,
                       learning_overlay=learning_overlay):
            raise ValueError("Native HTML generator did not produce graph.html")
        html_export = postprocess_html(temporary, root, graph=read_json(graph_path))
        after = {str(path): sha(regular(path)) if path.exists() else None for path in tracked}
        if after != before:
            raise ValueError("Graph inputs changed during HTML-only export")
        atomic_bytes(output / "graph.html", regular(temporary))
    result = {"exported_at": datetime.now(timezone.utc).isoformat(), "api": "export.to_html",
              "mode": "central-html-only", "html": str(output / "graph.html"),
              "previous_served_sha256": previous_html_sha, "html_export": html_export,
              "graph_inputs_sha256": before, "nodes": G.number_of_nodes(), "edges": G.number_of_edges(),
              "communities": len(communities), "graph_data_changed": False}
    write_json(root / "runtime/html-export-evidence.json", result)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    write_json(root / "runtime/html-exports" / (stamp + ".json"), result)
    return result


def native_outputs(G, output, corpus, detection, provenance):
    from graphify.cluster import cluster, score_all
    from graphify.analyze import god_nodes, surprising_connections, suggest_questions
    from graphify.report import generate
    from graphify.export import to_json, to_html
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    if G.number_of_nodes() == 0:
        raise ValueError("Native graph is empty; preserve existing outputs")
    communities = cluster(G)
    cohesion = score_all(G, communities)
    labels = {}
    for cid, members in communities.items():
        # Names are deterministic summaries of the host's already-reviewed labels.
        names = list(dict.fromkeys(str(G.nodes[n].get("label", n)) for n in members))
        labels[cid] = " / ".join(names[:2])[:100]
    gods = god_nodes(G)
    surprises = surprising_connections(G, communities)
    questions = suggest_questions(G, communities, labels)
    if not to_json(G, communities, str(output / "graph.json"), community_labels=labels):
        raise ValueError("Native shrink guard refused graph.json")
    report = generate(G, communities, cohesion, labels, gods, surprises, detection,
                      {"input": 0, "output": 0}, str(corpus), suggested_questions=questions)
    report += "\n\n## Extraction provenance\n\n" + provenance + "\n"
    atomic_bytes(output / "GRAPH_REPORT.md", report.encode())
    write_json(output / ".graphify_analysis.json", {"communities": communities, "cohesion": cohesion,
                                                   "gods": gods, "surprises": surprises, "questions": questions})
    write_json(output / ".graphify_labels.json", labels)
    atomic_bytes(output / ".graphify_root", str(corpus).encode())
    if not to_html(G, communities, str(output / "graph.html"), community_labels=labels, node_limit=5000):
        raise ValueError("Native HTML generator did not produce graph.html")
    html_export = postprocess_html(output / "graph.html", Path(corpus).parent.parent,
                                   graph=read_json(output / "graph.json"))
    return {"nodes": G.number_of_nodes(), "edges": G.number_of_edges(), "communities": len(communities),
            "graph": str(output / "graph.json"), "html": str(output / "graph.html"), "report": str(output / "GRAPH_REPORT.md"),
            "html_export": html_export}


def build(root=ROOT):
    """Run only reviewed official APIs, with all outputs under the new root."""
    root = Path(root).resolve()
    # Set before importing any Graphify module, including paths' import-time
    # output constant. This API-only build never selects a provider.
    os.environ.update(GRAPHIFY_NO_AUTO_REFRESH="1", GRAPHIFY_QUERY_LOG_DISABLE="1",
                      GRAPHIFY_BACKEND="none", GRAPHIFY_OUT=str(root / "graphify-out"))
    from graphify.build import build_from_json
    from graphify.detect import detect
    from graphify.diagnostics import diagnose_extraction
    from graphify.paths import load_node_link_graph
    corpus = root / "input/corpus"
    manifest = read_json(root / "input/source-registry.json")
    extraction = effective_extraction(root)
    detection = scoped_detection(detect(corpus, cache_root=root / "runtime/detect-cache"), extraction["nodes"])
    write_json(root / "graphify-out/.graphify_detect.json", detection)
    write_json(root / "graphify-out/.graphify_extract.json", extraction)
    diagnostic = diagnose_extraction(deepcopy(extraction), directed=True, root=str(corpus))
    provenance = ("Official Graphify APIs built this graph from host-agent semantic JSON. Document annotations are explicit reviewed inputs pinned to current source SHA. Original lesson states remain unchanged. New records, when present, are explicit structured inputs read from authoritative native save-result memory files. No external LLM provider was called. Token counts are unavailable; native schema zeros are placeholders, not a measured zero cost.")
    expansion = extraction.get("provenance", {}).get("desktop_expansion")
    if expansion:
        provenance += (" Desktop expansion adds " + str(expansion["existing_documents"]) +
                       " bounded existing documents with host-reviewed extractive headings and " +
                       str(expansion["new_connection_guides"]) +
                       " explicitly generated connection guides. Guides describe integration, not product findings. "
                       "No cross-project semantic relationships were inferred for these inputs.")
    project_results = {}
    projects = read_json(root / "input/projects.json")["projects"]
    with isolated_native_global(root) as native_global:
        if not native_global._GLOBAL_GRAPH.exists():
            # Native global_add otherwise starts an undirected nx.Graph. Seed
            # its isolated store with an empty native directed graph so direction
            # is retained without replacing the native global merge algorithm.
            native_global._save_global_graph(build_from_json({"nodes": [], "edges": []}, directed=True))
        global_results = []
        for project in projects:
            if not project.get("enabled"):
                continue
            pid = project["project_id"]
            nodes = [n for n in extraction["nodes"] if n.get("project_id") == pid]
            ids = {n["id"] for n in nodes}
            fragment = {"nodes": deepcopy(nodes), "edges": deepcopy([e for e in extraction["edges"] if e["source"] in ids and e["target"] in ids]),
                        "hyperedges": deepcopy([h for h in extraction.get("hyperedges", []) if set(h["nodes"]) <= ids])}
            G = build_from_json(fragment, root=str(corpus), directed=True, dedup=False)
            project_results[pid] = native_outputs(G, root / "projects" / pid / "graphify-out", corpus,
                                                  scoped_detection(detection, nodes), provenance)
            global_results.append(native_global.global_add(Path(project_results[pid]["graph"]), pid))
        G = load_node_link_graph(native_global.global_path())
        relations = integration_module("cross_project_relations").apply_relations(G, root, projects)
        G.graph["hub_relations_summary"] = {k: relations[k] for k in
            ("manifest_sha256", "cross_project_relations", "common_topics", "project_anchors", "excluded", "policy")}
        native_global._save_global_graph(G)
        write_json(root / "runtime/relation-validation.json", relations)
    provenance += (" Reviewed cross-project associations and registry membership are a local, revision-pinned layer. "
                   "Every semantic association requires current source SHA, exact excerpts and explicit limitations; "
                   "it does not promote lesson status or prove successful reuse. Invalid/stale evidence is excluded.")
    central = native_outputs(G, root / "graphify-out", corpus, detection, provenance)
    expected = Counter(e["relation"] for e in extraction["edges"])
    observed = Counter(d.get("relation") for _, _, d in G.edges(data=True))
    missing = expected - observed
    result = {"built_at": datetime.now(timezone.utc).isoformat(), "engine": "official-graphify",
              "runtime_version": importlib.metadata.version("graphifyy"),
              "apis": ["build_from_json", "cluster", "score_all", "god_nodes", "surprising_connections", "suggest_questions", "report.generate", "export.to_json", "export.to_html", "global_graph.global_add"],
              "extraction": extraction["provenance"], "documents": len(manifest["documents"]),
              "copied_lessons": len(manifest["lessons"]), "projects": project_results, "global_add": global_results,
              "central": central, "directed": G.is_directed(), "diagnostic": diagnostic,
              "cross_project_layer": {k: v for k, v in relations.items() if k != "accepted"},
              "relation_counts_expected": dict(expected), "relation_counts_native_global": dict(observed),
              "missing_relations": dict(missing), "home_storage_written": False}
    write_json(root / "runtime/build-evidence.json", result)
    if missing:
        result["warnings"] = ["Official native DiGraph merged parallel relationships; source extraction remains preserved. See missing_relations for the observed count differences."]
        write_json(root / "runtime/build-evidence.json", result)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    write_json(root / "runtime/builds" / (stamp + ".json"), result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("action", choices=["build", "export-html"])
    args = parser.parse_args()
    result = export_html(args.root) if args.action == "export-html" else build(args.root)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
