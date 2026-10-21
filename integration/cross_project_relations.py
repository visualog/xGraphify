"""Reviewed, revision-pinned relations on top of the native merged graph.

This module does not extract, rank, promote lessons, or modify source files.
Invalid evidence is omitted and reported, never repaired or silently refreshed.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re


def read_regular(path):
    path = Path(path)
    if path.is_symlink() or any(p.is_symlink() for p in path.parents) or not path.is_file():
        raise ValueError("Evidence must be a regular non-symlink file")
    return path.read_bytes()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def evidence_for(root, node, reference, sources, live):
    if node.get("kind") == "lesson":
        lid = node["lesson_id"]
        if lid in live.get("invalidations", {}):
            raise ValueError("Invalidated lesson is not eligible for a relation")
        row = live.get("records", {}).get(lid)
        if row:
            path, expected = row["native_memory_path"], row["sha256"]
        else:
            row = next(x for x in sources["lessons"] if x["lesson_id"] == lid)
            path, expected = row["original_path"], row["sha256"]
        relative = "lesson:" + lid
    elif node.get("kind") == "document":
        row = next(x for x in sources["documents"] if x["project_id"] == node["project_id"]
                   and x["relative_path"] == node["original_relative_path"])
        path, expected, relative = row["absolute_path"], row["sha256"], row["relative_path"]
    else:
        raise ValueError("Relation endpoint must be a registered document or lesson")
    raw = read_regular(path)
    if digest(raw) != expected or reference["sha256"] != expected or node["source_sha256"] != expected:
        raise ValueError("Evidence SHA differs from the reviewed source revision")
    lines = raw.decode("utf-8").splitlines()
    start, end = reference["line_start"], reference["line_end"]
    if type(start) is not int or type(end) is not int or not (1 <= start <= end <= len(lines)):
        raise ValueError("Evidence line range is invalid")
    excerpt = reference["excerpt"]
    if not isinstance(excerpt, str) or not excerpt.strip() or excerpt not in "\n".join(lines[start - 1:end]):
        raise ValueError("Reviewed excerpt is absent from the specified lines")
    if node.get("status") in {"needs-review", "rejected", "superseded"}:
        raise ValueError("Unresolved or rejected source state is excluded")
    return {"project_id": node["project_id"], "relative_path": relative, "absolute_path": str(path),
            "sha256": expected, "line_start": start, "line_end": end, "excerpt": excerpt,
            "source_status": node.get("status"), "kind": node["kind"]}


def select_node(G, selector):
    found = []
    for nid, node in G.nodes(data=True):
        if node.get("project_id") != selector["project_id"]:
            continue
        if selector.get("lesson_id"):
            match = node.get("lesson_id") == selector["lesson_id"]
        else:
            match = node.get("original_relative_path") == selector["relative_path"] and node.get("file_type") == "document"
        if match and not node.get("_hub_overlay"):
            found.append(nid)
    if len(found) != 1:
        raise ValueError("Relation selector must resolve to exactly one existing node")
    return found[0]


def validate_item(item):
    """A bad curated entry is excluded without interrupting other entries."""
    if not isinstance(item, dict):
        raise ValueError("Relation item must be an object")
    for key in ("id", "relation", "topic_id", "topic_label", "reason"):
        if not isinstance(item.get(key), str) or not item[key].strip():
            raise ValueError("Relation field must be a nonempty string: " + key)
    if not isinstance(item.get("limitations"), list) or not item["limitations"] or any(
            not isinstance(x, str) or not x.strip() for x in item["limitations"]):
        raise ValueError("Relation limitations must be nonempty text entries")
    for key in ("source", "target"):
        selector = item.get(key)
        if not isinstance(selector, dict) or not isinstance(selector.get("project_id"), str):
            raise ValueError("Relation selector must identify a project")
        paths = [k for k in ("lesson_id", "relative_path") if k in selector]
        if len(paths) != 1 or not isinstance(selector[paths[0]], str) or not selector[paths[0]].strip():
            raise ValueError("Relation selector must identify exactly one document or lesson")
    refs = item.get("evidence")
    if not isinstance(refs, list) or len(refs) != 2 or any(not isinstance(x, dict) for x in refs):
        raise ValueError("Both source evidence objects are required")
    for ref in refs:
        if not isinstance(ref.get("sha256"), str) or not re.fullmatch(r"[a-f0-9]{64}", ref["sha256"]):
            raise ValueError("Evidence must pin a SHA256 revision")


def apply_relations(G, root, projects):
    root = Path(root)
    manifest_path = root / "input/cross-project-relations.json"
    # Rebuilds are idempotent; remove only our explicitly tagged derived layer.
    G.remove_nodes_from([n for n, d in G.nodes(data=True) if d.get("_hub_overlay")])
    G.remove_edges_from([(u, v) for u, v, d in G.edges(data=True) if d.get("_hub_overlay")])
    labels = {p["project_id"]: p["label"] for p in projects if p.get("enabled")}
    sources = json.loads(read_regular(root / "input/source-registry.json"))
    live = json.loads(read_regular(root / "runtime/learning-registry.json"))
    manifest = json.loads(read_regular(manifest_path)) if manifest_path.exists() else {"relations": []}
    if manifest.get("schema_version", 1) != 1:
        raise ValueError("Unknown reviewed relation manifest schema")
    manifest_sha = digest(read_regular(manifest_path)) if manifest_path.exists() else None
    accepted, excluded = [], []
    seen = set()
    for item in manifest["relations"]:
        try:
            validate_item(item)
            if not item["id"] or item["id"] in seen or item["relation"] not in {"shares_topic_with", "lesson_reuse_candidate"}:
                raise ValueError("Duplicate identity or unsupported relationship type")
            seen.add(item["id"])
            a, b = select_node(G, item["source"]), select_node(G, item["target"])
            if G.nodes[a]["project_id"] == G.nodes[b]["project_id"] or G.has_edge(a, b):
                raise ValueError("Cross-project relation must not replace an existing edge")
            if len(item["evidence"]) != 2 or not item["reason"].strip() or not item["limitations"]:
                raise ValueError("Both source excerpts, a reason and limitations are required")
            evidence = [evidence_for(root, G.nodes[n], ref, sources, live) for n, ref in zip((a, b), item["evidence"])]
            attrs = {"relation": item["relation"], "relation_id": item["id"], "reason": item["reason"],
                     "topic_id": item["topic_id"], "topic_label": item["topic_label"],
                     "review_status": "source-reviewed-association", "evidence": evidence,
                     "limitations": item["limitations"], "confidence": "INFERRED", "confidence_score": 0.75,
                     "weight": 0.7, "_origin": "semantic", "_hub_overlay": True,
                     "source_file": str(manifest_path), "manifest_sha256": manifest_sha,
                     "source_projects": [G.nodes[a]["project_id"], G.nodes[b]["project_id"]]}
            G.add_edge(a, b, **attrs)
            accepted.append({"source": a, "target": b, **attrs})
        except (ValueError, KeyError, StopIteration, OSError, UnicodeError) as exc:
            excluded.append({"relation_id": item.get("id") if isinstance(item, dict) and isinstance(item.get("id"), str) else None,
                             "reason": str(exc)})
    for pid, label in labels.items():
        members = [(n, dict(d)) for n, d in G.nodes(data=True) if d.get("project_id") == pid and
                   (d.get("file_type") == "document" or d.get("kind") == "lesson") and not d.get("_hub_overlay")]
        if not members:
            continue
        anchor = "hub::project::" + pid
        G.add_node(anchor, label=label, kind="project", file_type="project", project_id=pid,
                   source_projects=[pid], status="registry-membership", _hub_overlay=True,
                   source_file=str(root / "input/projects.json"), rationale="등록된 프로젝트 소속을 보여주는 구조 노드")
        for nid, node in members:
            G.add_edge(anchor, nid, relation="has_source", reason="색인에 등록된 프로젝트 소속이며 주제 유사성이나 학습 검증을 뜻하지 않습니다.",
                       review_status="structural-membership", confidence="EXTRACTED", weight=0.15,
                       _hub_overlay=True, evidence=[], source_projects=[pid])
    topics = {}
    for item in accepted:
        topics.setdefault(item["topic_id"], {"label": item["topic_label"], "members": set(), "projects": set()})
        topics[item["topic_id"]]["members"].update([item["source"], item["target"]])
        topics[item["topic_id"]]["projects"].update(item["source_projects"])
    for tid, topic in topics.items():
        nid = "hub::topic::" + tid
        G.add_node(nid, label=topic["label"], kind="topic", file_type="concept", project_id="common-topics",
                   source_projects=sorted(topic["projects"]), status="source-reviewed-association", _hub_overlay=True,
                   source_file=str(manifest_path), source_sha256=manifest_sha,
                   rationale="원문 근거로 검토한 공통 주제. 후보의 검증·공유 상태를 승격하지 않습니다.")
        for member in sorted(topic["members"]):
            reasons = [i for i in accepted if i["topic_id"] == tid and member in (i["source"], i["target"])]
            G.add_edge(member, nid, relation="discusses_topic", reason=reasons[0]["reason"],
                       review_status="source-reviewed-association", evidence=reasons[0]["evidence"],
                       limitations=reasons[0]["limitations"], confidence="INFERRED", weight=0.45,
                       _hub_overlay=True, source_projects=sorted(topic["projects"]))
    return {"manifest_sha256": manifest_sha, "accepted": accepted, "excluded": excluded,
            "cross_project_relations": len(accepted), "common_topics": len(topics),
            "project_anchors": sum(d.get("kind") == "project" for _, d in G.nodes(data=True)),
            "policy": "Reviewed association only; original source and lesson status are unchanged. Stale or invalid evidence is excluded."}
