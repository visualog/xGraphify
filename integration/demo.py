#!/usr/bin/env python3
"""Create and verify a synthetic hub without reading any real project data.

Only this checkout's examples are inputs. All generated state stays under the
explicit root. Existing hub input is refused; a second init is never a migration.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
import native_builder as builder
import backend

LESSON_ID = "00000000-0000-4000-8000-000000000001"


def initialize(root):
    root = Path(root).absolute()
    if (root / "input").exists():
        raise ValueError("Refuse to overwrite existing input; use a new empty hub root")
    # Reject symlink parents before creating or copying any runtime data.
    if root.is_symlink() or any(p.is_symlink() for p in root.parents):
        raise ValueError("Expected a regular root without symlink parents")
    root = root.resolve()
    projects, docs = [], []
    extraction = {"nodes": [], "edges": [], "hyperedges": [], "input_tokens": 0,
                  "output_tokens": 0, "provenance": {"method": "synthetic-host-reviewed-input",
                    "external_provider": False, "token_measurement": "unmeasured schema placeholders"}}
    for name in ("alpha", "beta"):
        pid = "synthetic-" + name
        source = REPO / "examples" / name / "README.md"
        raw = builder.regular(source)
        project = {"project_id": pid, "label": "Synthetic " + name.title(), "enabled": True,
                   "canonical_root": str(source.parent), "include_document_paths": ["README.md"],
                   "central_learning_authorized": True}
        projects.append(project)
        row = {"project_id": pid, "project_label": project["label"], "relative_path": "README.md",
               "absolute_path": str(source), "sha256": builder.sha(raw), "status": "source-document",
               "corpus_relative_path": "projects/" + pid + "/README.md",
               "extraction_provenance": "synthetic fixture reviewed in repository"}
        builder.copy_once(root / "input/corpus" / row["corpus_relative_path"], raw)
        fragment = builder.document_fragment(row, {"summary": "Synthetic revision_guard example.",
            "concepts": [{"id": "revision_guard", "label": "revision_guard source SHA check",
                          "line_start": 3, "line_end": 3}], "relations": []}, root / "input/corpus")
        for key in ("nodes", "edges", "hyperedges"):
            extraction[key].extend(fragment[key])
        docs.append(row)
    builder.write_json(root / "input/projects.json", {"schema_version": 1, "projects": projects})
    builder.write_json(root / "input/source-registry.json", {"schema_version": 1, "documents": docs, "lessons": []})
    builder.write_json(root / "input/extraction.json", extraction)
    builder.copy_once(root / "input/lesson.schema.json", builder.regular(REPO / "examples/lesson.schema.json"))
    builder.write_json(root / "runtime/learning-registry.json", {"schema_version": 1, "records": {}, "invalidations": {}})
    builder.write_json(root / "input/cross-project-relations.json", {"schema_version": 1, "relations": [{
        "id": "synthetic-sha-association", "topic_id": "revision_guard", "topic_label": "Source revision checks",
        "source": {"project_id": "synthetic-alpha", "relative_path": "README.md"},
        "target": {"project_id": "synthetic-beta", "relative_path": "README.md"},
        "relation": "shares_topic_with", "reason": "Both synthetic sources explicitly check source SHA before reuse.",
        "limitations": ["Synthetic association only; no real product behavior or implementation equivalence is claimed."],
        "evidence": [{"sha256": row["sha256"], "line_start": 3, "line_end": 3,
                      "excerpt": builder.regular(row["absolute_path"]).decode().splitlines()[2]} for row in docs]}]})
    asset = REPO / "vendor/vis-network/vis-network.min.js"
    if asset.is_file():
        builder.copy_once(root / "runtime/assets/vis-network.min.js", builder.regular(asset))
    result = builder.build(root)
    return {"synthetic": True, "documents": len(docs), "projects": len(projects), "build": result["central"],
            "cross_project_relations": result["cross_project_layer"]["cross_project_relations"]}


def verify(root):
    root = Path(root).resolve()
    context = backend.resolve_context(root, "synthetic-alpha")
    results = backend.search(root, "revision_guard", project="synthetic-alpha")
    assert any(x["kind"] == "document" for x in results["results"]), results
    source = backend.open_source(root, "synthetic-alpha", "README.md", 1, 4)
    assert source["sha256"] == builder.sha(builder.regular(REPO / "examples/alpha/README.md"))
    lesson = {"lesson_id": LESSON_ID, "title": "revision_guard rejects stale source snapshots",
              "status": "candidate", "scope": "project", "source_projects": ["synthetic-alpha"],
              "source_task": "synthetic-demo-revision-guard-v1", "created_at": "2000-01-01",
              "tags": ["revision_guard"], "applies_to": {"technologies": ["Synthetic example"],
                "versions": ["v1"], "conditions": ["Use only for this synthetic source SHA check example."]},
              "does_not_apply_to": ["No claim about actual project behavior."],
              "source_revisions": [{"project_id": "synthetic-alpha", "relative_path": "README.md", "sha256": source["sha256"]}],
              "evidence": [{"project_id": "synthetic-alpha", "relative_path": "README.md", "section": "3",
                "kind": "manual-review", "checked_at": "2000-01-01", "result": "reviewed"}],
              "verification": {"result": "partial", "limitations": ["Synthetic source read and central native lifecycle only."]},
              "body": {"symptom": "An old snapshot may be reused after a source changes.",
                "cause": "A snapshot alone does not establish current source identity.",
                "resolution": "Compare the current SHA against the reviewed source revision before reuse."}}
    saved = backend.record_learning(root, lesson, context)
    assert saved["indexed"], saved
    canonical = builder.regular(saved["path"])
    assert builder.sha(canonical) == saved["sha256"] and builder.parse_lesson(canonical.decode())["lesson_id"] == LESSON_ID
    reused = backend.search(root, LESSON_ID, project="synthetic-alpha", include_candidates=True, lessons_only=True)
    assert any(x.get("lesson_id") == LESSON_ID for x in reused["results"]), reused
    # Idempotent same-UUID retry rebuilds without creating a second memory file.
    before = set((root / "graphify-out/memory").glob("*.md"))
    repeated = backend.record_learning(root, lesson, context)
    assert repeated["duplicate"] and repeated["indexed"]
    assert set((root / "graphify-out/memory").glob("*.md")) == before
    assert builder.sha(builder.regular(saved["path"])) == saved["sha256"]
    requests = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "search_documents",
                    "arguments": {"query": LESSON_ID, "include_candidates": True, "lessons_only": True}}}]
    process = subprocess.run([sys.executable, "-I", "-B", str(HERE / "mcp_server.py"), "--root", str(root),
                "--project", "synthetic-alpha"], input="\n".join(map(json.dumps, requests)) + "\n", text=True,
                capture_output=True, timeout=30, env=backend.clean_env(root), check=True)
    responses = [json.loads(line) for line in process.stdout.splitlines()]
    assert len(responses) == 2 and not responses[1]["result"]["isError"], process.stdout
    payload = json.loads(responses[1]["result"]["content"][0]["text"])
    assert any(x.get("lesson_id") == LESSON_ID for x in payload["results"])
    return {"synthetic": True, "search": True, "source_sha": True, "native_save_result": True,
            "native_rebuild": True, "native_reflect": True, "canonical_readback": True,
            "candidate_reuse": True, "duplicate_suppression": True, "stdio_mcp_search": True,
            "lesson_id": LESSON_ID, "limitations": ["Synthetic fixtures only; no real Codex desktop chat was created."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["init", "verify"])
    parser.add_argument("--root", type=Path, default=REPO)
    args = parser.parse_args()
    result = initialize(args.root) if args.action == "init" else verify(args.root)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
