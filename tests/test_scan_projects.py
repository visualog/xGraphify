"""Tests for xGraphify project scanner, low-power watcher & pending inbox."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

# Add tools to sys.path
TOOLS_DIR = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS_DIR))

import scan_projects


class TestScanProjects(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_is_project_root(self):
        empty = self.root / "empty"
        empty.mkdir()
        self.assertFalse(scan_projects.is_project_root(empty))

        proj = self.root / "node_proj"
        proj.mkdir()
        (proj / "package.json").write_text('{"name": "test"}')
        self.assertTrue(scan_projects.is_project_root(proj))

        agent_proj = self.root / "agent_proj"
        agent_proj.mkdir()
        (agent_proj / "AGENTS.md").write_text("# Instructions")
        self.assertTrue(scan_projects.is_project_root(agent_proj))

    def test_verify_project_maturity(self):
        # 1. Temporary folder name -> reject
        temp_proj = self.root / "test_temp_proj"
        temp_proj.mkdir()
        (temp_proj / "package.json").write_text('{}')
        (temp_proj / "README.md").write_text("# Test " * 50)
        ok, reason = scan_projects.verify_project_maturity(temp_proj)
        self.assertFalse(ok)
        self.assertIn("blacklist", reason)

        # 2. Too short doc -> reject
        short_proj = self.root / "short_proj"
        short_proj.mkdir()
        (short_proj / "package.json").write_text('{}')
        (short_proj / "README.md").write_text("# Short")  # < 100 chars
        ok, reason = scan_projects.verify_project_maturity(short_proj, min_doc_chars=50)
        self.assertFalse(ok)
        self.assertIn("too short", reason)

        # 3. Mature project -> accept
        mature_proj = self.root / "mature_service"
        mature_proj.mkdir()
        (mature_proj / "package.json").write_text('{}')
        (mature_proj / "README.md").write_text("# Mature Service\n\n" + "This is a detailed production service description. " * 5)
        ok, reason = scan_projects.verify_project_maturity(mature_proj, min_doc_chars=50)
        self.assertTrue(ok)

    def test_pending_inbox_lifecycle(self):
        hub_root = self.root / "hub"
        hub_root.mkdir()
        input_dir = hub_root / "input"
        input_dir.mkdir()

        # Existing project
        p_reg = input_dir / "projects.json"
        p_reg.write_text(json.dumps({
            "schema_version": 1,
            "projects": [{
                "project_id": "prj-existing",
                "label": "existing",
                "canonical_root": str((self.root / "existing").resolve())
            }]
        }))

        # Scanned projects (one existing, one new)
        scanned = [
            {
                "project_id": "prj-existing",
                "label": "existing",
                "canonical_root": str((self.root / "existing").resolve()),
                "include_document_paths": ["README.md"]
            },
            {
                "project_id": "prj-new1",
                "label": "new1",
                "canonical_root": str((self.root / "new1").resolve()),
                "include_document_paths": ["README.md"]
            }
        ]

        # 1. Add to pending inbox
        added, items = scan_projects.add_to_pending_inbox(hub_root, scanned)
        self.assertEqual(added, 1)
        self.assertEqual(items[0]["project_id"], "prj-new1")

        pending = scan_projects.load_pending_projects(hub_root)
        self.assertEqual(len(pending), 1)

        # 2. Approve pending project
        approved_cnt, msg = scan_projects.approve_pending_project(hub_root, "prj-new1")
        self.assertEqual(approved_cnt, 1)

        # Pending should now be empty
        self.assertEqual(len(scan_projects.load_pending_projects(hub_root)), 0)

        # projects.json should now have 2 projects
        updated_reg = json.loads(p_reg.read_text())
        self.assertEqual(len(updated_reg["projects"]), 2)
        pids = {p["project_id"] for p in updated_reg["projects"]}
        self.assertIn("prj-existing", pids)
        self.assertIn("prj-new1", pids)

    def test_discover_documents(self):
        proj = self.root / "doc_proj"
        proj.mkdir()
        (proj / "package.json").write_text('{}')
        (proj / "README.md").write_text("# Project Readme")
        (proj / "ARCHITECTURE.md").write_text("# Architecture")
        (proj / "empty.md").write_text("")

        docs_dir = proj / "docs"
        docs_dir.mkdir()
        (docs_dir / "guide.md").write_text("# Guide")

        discovered = scan_projects.discover_documents(proj, max_docs=10)
        self.assertIn("README.md", discovered)
        self.assertIn("ARCHITECTURE.md", discovered)
        self.assertIn("docs/guide.md", discovered)
        self.assertNotIn("empty.md", discovered)
        self.assertEqual(discovered[0], "README.md")

    def test_cli_execution(self):
        proj = self.root / "cli_test_proj"
        proj.mkdir()
        (proj / "package.json").write_text('{}')
        (proj / "README.md").write_text("# Hello CLI")

        out_file = self.root / "draft.json"
        cmd = [
            sys.executable,
            "-I", "-B",
            str(TOOLS_DIR / "scan_projects.py"),
            str(proj),
            "--single",
            "-o", str(out_file)
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        self.assertIn("Discovered 1 project", result.stdout)
        self.assertTrue(out_file.exists())


if __name__ == "__main__":
    unittest.main()
