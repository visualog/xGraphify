"""Fail-closed provenance tests, using disposable synthetic sources only."""
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from copy import deepcopy

import networkx as nx

spec = importlib.util.spec_from_file_location("relations", Path(__file__).resolve().parents[1] / "integration/cross_project_relations.py")
relations = importlib.util.module_from_spec(spec)
spec.loader.exec_module(relations)


class RelationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        for p in ("input", "runtime", "integration"):
            (self.root / p).mkdir()
        self.graph = nx.DiGraph()
        self.sources = {"documents": [], "lessons": []}
        self.projects = [{"project_id": p, "label": p, "enabled": True} for p in ("a", "b")]
        refs = []
        for pid in ("a", "b"):
            path = self.root / (pid + ".md")
            path.write_text("# Title\ntraceable evidence\n")
            sha = hashlib.sha256(path.read_bytes()).hexdigest()
            self.sources["documents"].append({"project_id": pid, "relative_path": "README.md", "absolute_path": str(path), "sha256": sha})
            self.graph.add_node(pid, project_id=pid, original_relative_path="README.md", source_sha256=sha,
                                kind="document", file_type="document", status="source-document")
            refs.append({"sha256": sha, "line_start": 2, "line_end": 2, "excerpt": "traceable evidence"})
        self.item = {"id": "review-1", "topic_id": "traceability", "topic_label": "출처 검증",
                     "source": {"project_id": "a", "relative_path": "README.md"},
                     "target": {"project_id": "b", "relative_path": "README.md"},
                     "relation": "shares_topic_with", "reason": "Both state source traceability.",
                     "limitations": ["No implementation equivalence is asserted."], "evidence": refs}
        self.live = {"records": {}, "invalidations": {}}

    def run_layer(self):
        (self.root / "input/source-registry.json").write_text(json.dumps(self.sources))
        (self.root / "runtime/learning-registry.json").write_text(json.dumps(self.live))
        (self.root / "input/cross-project-relations.json").write_text(json.dumps({"schema_version": 1, "relations": [self.item]}))
        return relations.apply_relations(self.graph, self.root, self.projects)

    def test_valid_layer_is_idempotent_and_does_not_rewrite_sources(self):
        before = dict(self.graph.nodes["a"])
        result = self.run_layer()
        self.assertEqual((result["cross_project_relations"], result["project_anchors"], result["common_topics"]), (1, 2, 1))
        self.assertEqual(self.graph.nodes["a"], before)
        self.assertEqual(self.graph.edges["a", "b"]["review_status"], "source-reviewed-association")
        counts = (len(self.graph), self.graph.number_of_edges())
        self.assertEqual(self.run_layer()["excluded"], [])
        self.assertEqual((len(self.graph), self.graph.number_of_edges()), counts)

    def test_stale_source_is_excluded_instead_of_refreshed(self):
        (self.root / "a.md").write_text("changed source")
        result = self.run_layer()
        self.assertEqual(result["cross_project_relations"], 0)
        self.assertIn("SHA", result["excluded"][0]["reason"])
        self.assertFalse(self.graph.has_edge("a", "b"))

    def test_wrong_line_excerpt_is_rejected(self):
        self.item["evidence"][0]["line_start"] = self.item["evidence"][0]["line_end"] = 1
        self.assertEqual(self.run_layer()["cross_project_relations"], 0)

    def test_symlinked_source_is_rejected(self):
        p = self.root / "a.md"
        p.rename(self.root / "actual.md")
        p.symlink_to(self.root / "actual.md")
        self.assertEqual(self.run_layer()["cross_project_relations"], 0)

    def test_duplicate_selector_and_existing_edge_are_not_overwritten(self):
        self.graph.add_edge("a", "b", relation="original")
        self.assertEqual(self.run_layer()["cross_project_relations"], 0)
        self.assertEqual(self.graph.edges["a", "b"]["relation"], "original")

    def test_unreviewed_lesson_state_is_not_promoted(self):
        self.graph.nodes["a"].update(kind="lesson", lesson_id="candidate-1", status="candidate")
        self.item["source"] = {"project_id": "a", "lesson_id": "candidate-1"}
        self.live["records"]["candidate-1"] = {"native_memory_path": str(self.root / "a.md"), "sha256": self.item["evidence"][0]["sha256"]}
        self.item["relation"] = "lesson_reuse_candidate"
        self.assertEqual(self.run_layer()["cross_project_relations"], 1)
        self.assertEqual(self.graph.nodes["a"]["status"], "candidate")
        self.live["invalidations"]["candidate-1"] = {"reason": "counterexample"}
        self.assertEqual(self.run_layer()["cross_project_relations"], 0)

    def test_malformed_entries_are_reported_and_valid_entries_still_build(self):
        original = deepcopy(self.item)
        for key, value in (("reason", None), ("id", []), ("source", None),
                           ("evidence", [None, None]), ("limitations", "not a list")):
            with self.subTest(key=key):
                self.item = {**deepcopy(original), key: value}
                result = self.run_layer()
                self.assertEqual(result["cross_project_relations"], 0)
                self.assertEqual(len(result["excluded"]), 1)
                self.assertEqual(result["project_anchors"], 2)
        self.item = None
        self.assertEqual(len(self.run_layer()["excluded"]), 1)
        self.item = original
        self.assertEqual(self.run_layer()["cross_project_relations"], 1)
        (self.root / "input/cross-project-relations.json").write_text(json.dumps({
            "schema_version": 1, "relations": [{**original, "id": "bad", "reason": None}, original]}))
        result = relations.apply_relations(self.graph, self.root, self.projects)
        self.assertEqual((result["cross_project_relations"], len(result["excluded"])), (1, 1))


if __name__ == "__main__":
    unittest.main()
