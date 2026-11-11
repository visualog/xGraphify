#!/usr/bin/env python3
"""Automated Project and Document Scanner & Low-Power Watcher for xGraphify.

Discovers local repositories, identifies key architectural documentation,
computes cryptographic SHA256 hashes, verifies project maturity, and
manages a safe pending inbox or live watcher without touching project code.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import threading
import time
from typing import Any, Dict, List, Optional, Set, Tuple

# Standard directories and build artifacts to ignore during tree traversal
DEFAULT_SKIP_DIRS: Set[str] = {
    ".git", ".svn", ".hg", "node_modules", ".venv", "venv", "__pycache__",
    ".next", ".nuxt", ".turbo", "dist", "build", "dist-web", "react-dist",
    ".cache", ".local-data", "runtime-data", "tmp", ".tmp", "coverage",
    ".pytest_cache", "site-packages", ".idea", ".vscode", "DerivedData",
    "Pods", "Carthage", ".display-cache", "display-cache", "graphify-out"
}

# Project boundary markers
PROJECT_MARKERS: Set[str] = {
    "package.json", "pyproject.toml", "Cargo.toml", "Package.swift",
    "requirements.txt", "pom.xml", "build.gradle", "go.mod",
    "AGENTS.md", "README.md", ".git"
}

# High-priority documentation names
PRIORITY_DOCS: List[str] = [
    "README.md",
    "AGENTS.md",
    "AGENTS.override.md",
    "ARCHITECTURE.md",
    "DESIGN.md",
    "WORKSPACE.md",
    "VALIDATION.md",
    "SECURITY.md",
    "CONTRIBUTING.md"
]

# Patterns for temporary/disposable directories
TEMPORARY_PATTERNS = [
    re.compile(r"^temp.*", re.I),
    re.compile(r"^tmp.*", re.I),
    re.compile(r"^test[-_].*", re.I),
    re.compile(r"^untitled.*", re.I),
    re.compile(r"^backup.*", re.I),
    re.compile(r".*[-_]copy$", re.I),
    re.compile(r".*[-_]backup$", re.I),
]


def is_temporary_or_test_name(name: str) -> bool:
    """Check if directory name matches temporary/disposable naming conventions."""
    return any(p.match(name) for p in TEMPORARY_PATTERNS)


def compute_sha256(file_path: Path) -> str:
    """Compute hex SHA256 of file bytes safely."""
    hasher = hashlib.sha256()
    with file_path.open("rb") as f:
        while chunk := f.read(65536):
            hasher.update(chunk)
    return hasher.hexdigest()


def generate_project_id(canonical_root: Path) -> str:
    """Generate a stable project ID from its absolute canonical path."""
    digest = hashlib.sha256(str(canonical_root.resolve()).encode("utf-8")).hexdigest()
    return f"prj-{digest[:12]}"


def is_project_root(path: Path) -> bool:
    """Check if directory contains markers indicating a software project."""
    try:
        entries = {x.name for x in path.iterdir()}
        if entries & PROJECT_MARKERS:
            return True
        if any(name.endswith((".xcodeproj", ".xcworkspace", ".sln")) for name in entries):
            return True
    except (PermissionError, OSError):
        return False
    return False


def discover_documents(project_root: Path, max_docs: int = 15) -> List[str]:
    """Discover key markdown and text documentation relative to project root."""
    discovered: List[str] = []
    seen: Set[str] = set()

    # 1. Priority root documents
    for name in PRIORITY_DOCS:
        target = project_root / name
        if target.is_file() and not target.is_symlink() and target.stat().st_size > 0:
            discovered.append(name)
            seen.add(name)

    # 2. Key doc subdirectories: docs/, doc/, documentation/
    doc_dirs = ["docs", "doc", "documentation", "guide"]
    for d_name in doc_dirs:
        d_path = project_root / d_name
        if not d_path.is_dir() or d_path.is_symlink():
            continue
        try:
            for item in sorted(d_path.rglob("*.md")):
                if len(discovered) >= max_docs:
                    break
                if any(part in DEFAULT_SKIP_DIRS for part in item.parts):
                    continue
                if item.is_file() and not item.is_symlink() and item.stat().st_size > 0:
                    rel = str(item.relative_to(project_root))
                    if rel not in seen:
                        discovered.append(rel)
                        seen.add(rel)
        except (PermissionError, OSError):
            continue

    # 3. Any additional top-level markdown files
    if len(discovered) < max_docs:
        try:
            for item in sorted(project_root.glob("*.md")):
                if len(discovered) >= max_docs:
                    break
                if item.is_file() and not item.is_symlink() and item.stat().st_size > 0:
                    rel = str(item.relative_to(project_root))
                    if rel not in seen:
                        discovered.append(rel)
                        seen.add(rel)
        except (PermissionError, OSError):
            pass

    return discovered[:max_docs]


def verify_project_maturity(project_root: Path, min_doc_chars: int = 100) -> Tuple[bool, str]:
    """Verify that a directory is a mature project worthy of indexing, not noise."""
    if is_temporary_or_test_name(project_root.name):
        return False, f"Name matches temporary/test blacklist: {project_root.name}"

    if not is_project_root(project_root):
        return False, "No project marker files found"

    docs = discover_documents(project_root, max_docs=5)
    if not docs:
        return False, "No architecture or documentation files found"

    # Check minimum documentation content size
    primary_doc = project_root / docs[0]
    try:
        content = primary_doc.read_text(encoding="utf-8", errors="ignore").strip()
        if len(content) < min_doc_chars:
            return False, f"Primary document '{docs[0]}' is too short ({len(content)} chars < {min_doc_chars})"
    except Exception as e:
        return False, f"Cannot read primary document: {e}"

    return True, "Project maturity verified"


def scan_directory(
    target_path: Path,
    single_project: bool = False,
    max_depth: int = 3,
    max_docs: int = 15,
    enforce_maturity: bool = False,
    min_doc_chars: int = 100
) -> List[Dict[str, Any]]:
    """Scan a target path for projects and their key documentation."""
    target_path = target_path.resolve()
    if not target_path.exists() or not target_path.is_dir():
        raise ValueError(f"Target path does not exist or is not a directory: {target_path}")

    project_roots: List[Path] = []

    if single_project:
        project_roots.append(target_path)
    else:
        if is_project_root(target_path):
            project_roots.append(target_path)

        def _walk(curr: Path, depth: int):
            if depth > max_depth or curr.name in DEFAULT_SKIP_DIRS or curr.is_symlink():
                return
            try:
                for child in sorted(curr.iterdir(), key=lambda p: p.name):
                    if child.is_dir() and not child.is_symlink() and child.name not in DEFAULT_SKIP_DIRS:
                        if is_project_root(child):
                            if child not in project_roots:
                                project_roots.append(child)
                        else:
                            _walk(child, depth + 1)
            except (PermissionError, OSError):
                return

        _walk(target_path, 1)

    results: List[Dict[str, Any]] = []
    for root in project_roots:
        if enforce_maturity:
            ok, reason = verify_project_maturity(root, min_doc_chars=min_doc_chars)
            if not ok:
                continue

        docs = discover_documents(root, max_docs=max_docs)
        pid = generate_project_id(root)
        label = root.name

        context_files = []
        if "AGENTS.md" in docs:
            context_files.append("AGENTS.md")

        results.append({
            "project_id": pid,
            "label": label,
            "enabled": True,
            "canonical_root": str(root),
            "include_document_paths": docs,
            "context_files": context_files,
            "central_learning_authorized": True,
            "discovered_at": datetime.datetime.now(datetime.timezone.utc).isoformat()
        })

    return results


def merge_with_existing(
    existing_projects: List[Dict[str, Any]],
    scanned_projects: List[Dict[str, Any]]
) -> Tuple[List[Dict[str, Any]], int, int]:
    """Merge scanned projects with existing projects without overwriting custom edits."""
    by_root: Dict[str, Dict[str, Any]] = {
        str(Path(p.get("canonical_root", "")).resolve()): p for p in existing_projects if "canonical_root" in p
    }
    by_id: Dict[str, Dict[str, Any]] = {
        p["project_id"]: p for p in existing_projects if "project_id" in p
    }

    added_count = 0
    updated_count = 0
    merged: List[Dict[str, Any]] = list(existing_projects)

    for scanned in scanned_projects:
        c_root = str(Path(scanned["canonical_root"]).resolve())
        pid = scanned["project_id"]

        if c_root in by_root:
            existing = by_root[c_root]
            cur_docs = set(existing.get("include_document_paths", []))
            new_docs = [d for d in scanned["include_document_paths"] if d not in cur_docs]
            if new_docs:
                existing["include_document_paths"] = existing.get("include_document_paths", []) + new_docs
                updated_count += 1
        elif pid in by_id:
            existing = by_id[pid]
            cur_docs = set(existing.get("include_document_paths", []))
            new_docs = [d for d in scanned["include_document_paths"] if d not in cur_docs]
            if new_docs:
                existing["include_document_paths"] = existing.get("include_document_paths", []) + new_docs
                updated_count += 1
        else:
            merged.append(scanned)
            added_count += 1

    return merged, added_count, updated_count


# --- Pending Inbox Management ---

def get_pending_inbox_path(hub_root: Path) -> Path:
    """Return canonical path to input/pending-projects.json."""
    return hub_root / "input/pending-projects.json"


def load_pending_projects(hub_root: Path) -> List[Dict[str, Any]]:
    """Load current pending projects inbox."""
    p_path = get_pending_inbox_path(hub_root)
    if not p_path.exists():
        return []
    try:
        data = json.loads(p_path.read_text(encoding="utf-8"))
        return data.get("pending_projects", [])
    except Exception:
        return []


def save_pending_projects(hub_root: Path, pending: List[Dict[str, Any]]) -> None:
    """Save pending projects to input/pending-projects.json atomically."""
    p_path = get_pending_inbox_path(hub_root)
    p_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": 1,
        "updated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "pending_projects": pending
    }
    tmp_path = p_path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp_path.replace(p_path)


def add_to_pending_inbox(hub_root: Path, scanned: List[Dict[str, Any]]) -> Tuple[int, List[Dict[str, Any]]]:
    """Add new projects to pending inbox if not already in projects.json or pending inbox."""
    # Check existing registered projects
    registered_roots: Set[str] = set()
    p_reg = hub_root / "input/projects.json"
    if p_reg.exists():
        try:
            reg_data = json.loads(p_reg.read_text(encoding="utf-8"))
            registered_roots = {str(Path(p["canonical_root"]).resolve()) for p in reg_data.get("projects", []) if "canonical_root" in p}
        except Exception:
            pass

    current_pending = load_pending_projects(hub_root)
    pending_roots = {str(Path(p["canonical_root"]).resolve()) for p in current_pending if "canonical_root" in p}

    newly_added: List[Dict[str, Any]] = []
    for item in scanned:
        c_root = str(Path(item["canonical_root"]).resolve())
        if c_root not in registered_roots and c_root not in pending_roots:
            current_pending.append(item)
            newly_added.append(item)
            pending_roots.add(c_root)

    if newly_added:
        save_pending_projects(hub_root, current_pending)

    return len(newly_added), newly_added


def approve_pending_project(hub_root: Path, target_id: str) -> Tuple[int, str]:
    """Approve a pending project (or 'all') and promote it to input/projects.json."""
    pending = load_pending_projects(hub_root)
    if not pending:
        return 0, "Pending inbox is empty."

    p_reg = hub_root / "input/projects.json"
    existing_projects = []
    schema_version = 1
    if p_reg.exists():
        try:
            reg_data = json.loads(p_reg.read_text(encoding="utf-8"))
            existing_projects = reg_data.get("projects", [])
            schema_version = reg_data.get("schema_version", 1)
        except Exception as e:
            return 0, f"Error reading {p_reg}: {e}"

    to_approve: List[Dict[str, Any]] = []
    remaining: List[Dict[str, Any]] = []

    for item in pending:
        if target_id.lower() == "all" or item.get("project_id") == target_id or item.get("label") == target_id:
            to_approve.append(item)
        else:
            remaining.append(item)

    if not to_approve:
        return 0, f"Project '{target_id}' not found in pending inbox."

    merged, added, updated = merge_with_existing(existing_projects, to_approve)
    save_pending_projects(hub_root, remaining)

    final_payload = {
        "schema_version": schema_version,
        "source_scope": "private-local",
        "projects": merged
    }
    tmp_path = p_reg.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(final_payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp_path.replace(p_reg)

    return len(to_approve), f"Successfully approved {len(to_approve)} project(s) to {p_reg}."


def reject_pending_project(hub_root: Path, target_id: str) -> Tuple[int, str]:
    """Reject and remove a pending project (or 'all') from the inbox."""
    pending = load_pending_projects(hub_root)
    if not pending:
        return 0, "Pending inbox is empty."

    remaining = []
    rejected_count = 0
    for item in pending:
        if target_id.lower() == "all" or item.get("project_id") == target_id or item.get("label") == target_id:
            rejected_count += 1
        else:
            remaining.append(item)

    if rejected_count == 0:
        return 0, f"Project '{target_id}' not found in pending inbox."

    save_pending_projects(hub_root, remaining)
    return rejected_count, f"Successfully rejected {rejected_count} pending project(s)."


# --- Low-Power OS Kernel Event Watcher ---

class LowPowerProjectWatcher:
    """Zero-idle-CPU project watcher using macOS kqueue or debounced event loop."""

    def __init__(
        self,
        watch_dirs: List[Path],
        hub_root: Path,
        debounce_seconds: float = 10.0,
        auto_approve: bool = False,
        min_doc_chars: int = 100
    ):
        self.watch_dirs = [d.resolve() for d in watch_dirs if d.is_dir()]
        self.hub_root = hub_root.resolve()
        self.debounce_seconds = debounce_seconds
        self.auto_approve = auto_approve
        self.min_doc_chars = min_doc_chars
        self._stop_event = threading.Event()
        self._debounce_timer: Optional[threading.Timer] = None
        self._timer_lock = threading.Lock()

    def _trigger_scan(self):
        """Executed after debounced silence window."""
        print(f"\n[{datetime.datetime.now().strftime('%H:%M:%S')}] Change detected! Running debounced maturity scan...", flush=True)
        all_scanned: List[Dict[str, Any]] = []
        for d in self.watch_dirs:
            try:
                res = scan_directory(d, enforce_maturity=True, min_doc_chars=self.min_doc_chars)
                all_scanned.extend(res)
            except Exception as e:
                print(f"Error scanning '{d}': {e}", file=sys.stderr)

        if not all_scanned:
            print("Scan complete: No new mature projects detected.")
            return

        if self.auto_approve:
            p_reg = self.hub_root / "input/projects.json"
            existing = []
            if p_reg.exists():
                try:
                    existing = json.loads(p_reg.read_text(encoding="utf-8")).get("projects", [])
                except Exception:
                    pass
            merged, added, updated = merge_with_existing(existing, all_scanned)
            if added or updated:
                p_reg.write_text(json.dumps({"schema_version": 1, "source_scope": "private-local", "projects": merged}, indent=2, ensure_ascii=False) + "\n")
                print(f"Auto-approved & registered: {added} new, {updated} updated projects.")
        else:
            added, items = add_to_pending_inbox(self.hub_root, all_scanned)
            if added:
                print(f"🔔 [Pending Inbox Alert] {added} new mature project(s) discovered:")
                for itm in items:
                    print(f"   -> [{itm['project_id']}] {itm['label']} ({len(itm['include_document_paths'])} docs) at {itm['canonical_root']}")
                print(f"   Run 'scan_projects.py --approve {items[0]['project_id']}' or '--approve all' to index.")

    def _on_fs_event(self):
        """Debounce filesystem events."""
        with self._timer_lock:
            if self._debounce_timer is not None:
                self._debounce_timer.cancel()
            self._debounce_timer = threading.Timer(self.debounce_seconds, self._trigger_scan)
            self._debounce_timer.daemon = True
            self._debounce_timer.start()

    def run_kqueue(self):
        """macOS low-power kqueue kernel event loop."""
        import select
        kq = select.kqueue()
        dir_fds = {}
        events = []

        for d in self.watch_dirs:
            try:
                fd = os.open(str(d), os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
                dir_fds[fd] = d
                ev = select.kevent(
                    fd,
                    filter=select.KQ_FILTER_VNODE,
                    flags=select.KQ_EV_ADD | select.KQ_EV_CLEAR,
                    fflags=select.NOTE_WRITE | select.NOTE_EXTEND | select.NOTE_ATTRIB
                )
                events.append(ev)
            except OSError as err:
                print(f"Warning: Cannot monitor directory {d}: {err}", file=sys.stderr)

        if not events:
            print("No directories available for kqueue watching.", file=sys.stderr)
            return

        kq.control(events, 0, 0)
        print(f"[Watcher Active] Low-power kqueue kernel event listener started on {len(events)} directory(ies).")
        print(f"Debounce: {self.debounce_seconds}s | Mode: {'Auto-Approve' if self.auto_approve else 'Pending Inbox'}")

        # Initial scan on startup
        self._trigger_scan()

        try:
            while not self._stop_event.is_set():
                revents = kq.control(None, len(events), 1.0)
                if revents:
                    self._on_fs_event()
        finally:
            for fd in dir_fds:
                try:
                    os.close(fd)
                except OSError:
                    pass
            kq.close()

    def start(self):
        """Start watcher loop."""
        if hasattr(os, "uname") and os.uname().sysname == "Darwin":
            self.run_kqueue()
        else:
            # Fallback lightweight loop
            print("[Watcher Active] Fallback event loop started.")
            self._trigger_scan()
            while not self._stop_event.is_set():
                time.sleep(1.0)

    def stop(self):
        self._stop_event.set()
        with self._timer_lock:
            if self._debounce_timer:
                self._debounce_timer.cancel()


def format_summary_table(projects: List[Dict[str, Any]]) -> str:
    """Format scanned project list as a clean readable table."""
    lines = [
        f"{'Project ID':<18} | {'Label':<25} | {'Docs':<5} | {'Canonical Root'}",
        "-" * 85
    ]
    for p in projects:
        pid = p.get("project_id", "")
        lbl = p.get("label", "")[:25]
        docs_cnt = len(p.get("include_document_paths", []))
        root = p.get("canonical_root", "")
        lines.append(f"{pid:<18} | {lbl:<25} | {docs_cnt:<5} | {root}")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(
        description="xGraphify Automated Project & Documentation Scanner & Low-Power Watcher",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # 1. Preview projects in dry-run mode:
  %(prog)s /Users/username/Projects --dry-run

  # 2. Watch repositories with low-power macOS kernel events and pending inbox:
  %(prog)s /Users/username/Projects --watch

  # 3. View pending inbox:
  %(prog)s --list-pending

  # 4. Approve discovered project into projects.json:
  %(prog)s --approve prj-123456789abc
  %(prog)s --approve all
        """
    )
    parser.add_argument("paths", nargs="*", default=["."], help="Directories or project roots to scan/watch (default: current directory)")
    parser.add_argument("--hub-root", type=Path, default=None, help="Root path of xGraphify hub (contains input/)")
    parser.add_argument("-o", "--output", type=Path, default=None, help="Output JSON path")
    parser.add_argument("--merge", action="store_true", help="Merge scanned projects into existing input/projects.json")
    parser.add_argument("--single", action="store_true", help="Treat each specified path as an individual project root")
    parser.add_argument("--max-docs", type=int, default=15, help="Maximum documentation files per project (default: 15)")
    parser.add_argument("--max-depth", type=int, default=3, help="Maximum subdirectory search depth (default: 3)")
    parser.add_argument("--dry-run", action="store_true", help="Preview discovered projects without writing files")

    # Watcher & Inbox options
    parser.add_argument("--watch", action="store_true", help="Run low-power filesystem kernel event watcher")
    parser.add_argument("--debounce", type=float, default=10.0, help="Debounce silence window in seconds (default: 10.0)")
    parser.add_argument("--auto-approve", action="store_true", help="Automatically approve discovered mature projects without inbox")
    parser.add_argument("--list-pending", action="store_true", help="List projects waiting in the pending inbox")
    parser.add_argument("--approve", type=str, metavar="ID_OR_ALL", help="Approve a pending project ID (or 'all') into projects.json")
    parser.add_argument("--reject", type=str, metavar="ID_OR_ALL", help="Reject a pending project ID (or 'all') from the inbox")
    parser.add_argument("--enforce-maturity", action="store_true", help="Filter out immature/test projects (requires 100+ chars doc)")

    args = parser.parse_args()

    # Determine hub root
    hub_root = args.hub_root
    if hub_root is None:
        candidate = Path(__file__).resolve().parents[1]
        if (candidate / "input").exists() or (candidate / "projects").exists():
            hub_root = candidate
        else:
            hub_root = Path(".").resolve()

    # 1. Handle pending inbox management commands
    if args.list_pending:
        pending = load_pending_projects(hub_root)
        if not pending:
            print("[Pending Inbox] No pending projects.")
        else:
            print(f"[Pending Inbox] {len(pending)} project(s) waiting for approval:\n")
            print(format_summary_table(pending))
        return

    if args.approve:
        count, msg = approve_pending_project(hub_root, args.approve)
        print(f"[Approve] {msg}")
        return

    if args.reject:
        count, msg = reject_pending_project(hub_root, args.reject)
        print(f"[Reject] {msg}")
        return

    # 2. Handle Watcher mode
    if args.watch:
        watcher_dirs = [Path(p) for p in args.paths]
        watcher = LowPowerProjectWatcher(
            watch_dirs=watcher_dirs,
            hub_root=hub_root,
            debounce_seconds=args.debounce,
            auto_approve=args.auto_approve
        )
        try:
            watcher.start()
        except KeyboardInterrupt:
            print("\nStopping project watcher...")
            watcher.stop()
        return

    # 3. Standard Scan mode
    all_scanned: List[Dict[str, Any]] = []
    seen_roots: Set[str] = set()

    for p_str in args.paths:
        p = Path(p_str).resolve()
        if not p.exists():
            print(f"Warning: Path '{p_str}' does not exist, skipping.", file=sys.stderr)
            continue
        try:
            results = scan_directory(
                p,
                single_project=args.single,
                max_depth=args.max_depth,
                max_docs=args.max_docs,
                enforce_maturity=args.enforce_maturity
            )
            for res in results:
                if res["canonical_root"] not in seen_roots:
                    all_scanned.append(res)
                    seen_roots.add(res["canonical_root"])
        except Exception as err:
            print(f"Error scanning '{p_str}': {err}", file=sys.stderr)

    if not all_scanned:
        print("No project directories detected.", file=sys.stderr)
        sys.exit(0)

    print(f"\n[xGraphify Scanner] Discovered {len(all_scanned)} project(s):\n")
    print(format_summary_table(all_scanned))
    print()

    # Handle merge mode
    final_output: Dict[str, Any]
    target_file = args.output

    if args.merge:
        projects_json_path = hub_root / "input/projects.json"
        existing_projects = []
        schema_version = 1
        if projects_json_path.exists():
            try:
                with projects_json_path.open("r", encoding="utf-8") as f:
                    raw_data = json.load(f)
                    existing_projects = raw_data.get("projects", [])
                    schema_version = raw_data.get("schema_version", 1)
            except Exception as e:
                print(f"Error reading existing {projects_json_path}: {e}", file=sys.stderr)
                sys.exit(1)

        merged, added, updated = merge_with_existing(existing_projects, all_scanned)
        print(f"Merge summary: {added} new project(s) added, {updated} project(s) updated with new docs, {len(merged)} total.")

        final_output = {
            "schema_version": schema_version,
            "source_scope": "private-local",
            "projects": merged
        }
        if target_file is None:
            target_file = projects_json_path
    else:
        final_output = {
            "schema_version": 1,
            "source_scope": "private-local",
            "projects": all_scanned
        }

    if args.dry_run:
        print("[Dry-run mode] No changes written to disk.")
        if not args.merge and not target_file:
            print("\nPreview JSON:")
            print(json.dumps(final_output, indent=2, ensure_ascii=False))
        return

    if target_file:
        target_file.parent.mkdir(parents=True, exist_ok=True)
        with target_file.open("w", encoding="utf-8") as f:
            json.dump(final_output, f, indent=2, ensure_ascii=False)
            f.write("\n")
        print(f"Successfully saved project registry to: {target_file.resolve()}")
    else:
        print(json.dumps(final_output, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
