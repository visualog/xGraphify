"""Bounded source, state, and migration contract tests; no Graphify import."""
import ast
import importlib.util
import json
from pathlib import Path
import sys
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "integration"))
import native_builder as builder
import backend
import mcp_server


class Contracts(unittest.TestCase):
    def test_seven_tool_contracts_are_bounded(self):
        self.assertEqual([t["name"] for t in mcp_server.TOOLS[:7]], ["search_documents", "open_source",
            "hub_status", "record_learning", "lesson_schema", "correct_learning", "graph_neighborhood"])
        self.assertEqual([t['name'] for t in mcp_server.TOOLS[7:]], ['review_learning','acknowledge_reuse'])
        for tool in mcp_server.TOOLS:
            self.assertFalse(tool["inputSchema"]["additionalProperties"])
        self.assertFalse(next(t for t in mcp_server.TOOLS if t["name"] == "record_learning")["annotations"]["readOnlyHint"])

    def test_write_requires_explicit_project_authorization(self):
        self.assertFalse(backend.readonly_learning_policy({"project_id": "p"})["standing_authorization_applies"])
        with self.assertRaisesRegex(ValueError, "explicit project authorization"):
            backend._validate_lesson(ROOT, {}, {"project_id": "p"})
        with self.assertRaisesRegex(ValueError, "bound context"):
            backend._validate_lesson(ROOT, {}, None)
        self.assertTrue(backend.readonly_learning_policy({"project_id": "p", "central_learning_authorized": True})["standing_authorization_applies"])

    def test_denied_record_and_correction_create_no_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            for context in (None, {"project_id": "p"}, {"project_id": "p", "central_learning_authorized": False}):
                with self.assertRaisesRegex(ValueError, "explicit project authorization"):
                    backend.record_learning(root, {}, context)
                with self.assertRaisesRegex(ValueError, "explicit project authorization"):
                    backend.correct_learning(root, "old-id", {}, "counterexample", context)
                self.assertEqual(list(root.iterdir()), [])

    def test_candidate_and_other_project_boundaries(self):
        own = {"kind": "lesson", "status": "candidate", "source_projects": ["one"]}
        other = {**own, "source_projects": ["two"]}
        self.assertFalse(backend._eligible(own, "one", False, False, False))
        self.assertTrue(backend._eligible(own, "one", True, False, False))
        self.assertFalse(backend._eligible(other, "one", True, False, False))
        self.assertTrue(backend._eligible(other, "one", True, False, True))
        self.assertFalse(backend._eligible({**own, "status": "needs-review"}, "one", True, False, True))
        self.assertTrue(backend._eligible({**other, "status": "shared"}, "one", False, False, False))

    def test_regular_source_rejects_symlink(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            (root / "original").write_text("evidence")
            (root / "link").symlink_to(root / "original")
            with self.assertRaisesRegex(ValueError, "regular"):
                builder.regular(root / "link")

    def test_readback_does_not_open_changed_original(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            source = root / "project"
            source.mkdir()
            document = source / "README.md"
            document.write_text("# original\n")
            digest = builder.sha(document.read_bytes())
            builder.write_json(root / "input/projects.json", {"projects": [{"project_id": "p", "label": "P",
                "enabled": True, "canonical_root": str(source), "include_document_paths": ["README.md"]}]})
            builder.write_json(root / "input/source-registry.json", {"documents": [{"project_id": "p", "relative_path": "README.md", "sha256": digest}]})
            self.assertEqual(backend.open_source(root, "p", "README.md")["sha256"], digest)
            document.write_text("# changed\n")
            with self.assertRaisesRegex(ValueError, "changed"):
                backend.open_source(root, "p", "README.md")
            with self.assertRaisesRegex(ValueError, "allowlist"):
                backend.open_source(root, "p", "../README.md")

    def test_native_memory_is_authoritative_and_uuid_stable(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            lesson = {"lesson_id": "stable-id", "title": "Observation", "status": "candidate", "source_projects": ["p"]}
            source = root / "graphify-out/memory/query_saved.md"
            raw = ("---\ntype: learning_candidate\n---\n\n```json\n" + json.dumps(lesson) + "\n```\n").encode()
            builder.atomic_bytes(source, raw)
            builder.write_json(root / "input/source-registry.json", {"lessons": []})
            builder.write_json(root / "runtime/learning-registry.json", {"records": {"stable-id": {
                "native_memory_path": str(source), "sha256": builder.sha(raw)}}, "invalidations": {}})
            self.assertEqual(backend.all_lessons(root)["stable-id"]["lesson"], lesson)
            source.write_text("changed")
            with self.assertRaisesRegex(ValueError, "native memory SHA"):
                backend.all_lessons(root)

    def test_no_graphify_imported_in_contract_checks(self):
        code = ("import sys;sys.path.insert(0," + repr(str(ROOT / "integration")) +
                ");import native_builder,backend,mcp_server;assert not any(n == 'graphify' or n.startswith('graphify.') for n in sys.modules)")
        done = subprocess.run([sys.executable, "-I", "-B", "-c", code], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)


if __name__ == "__main__":
    unittest.main()
