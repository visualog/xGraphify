"""Local, bounded activity receipts. No query/body/conversation logging.

Receipts describe observed tool outcomes, never semantic review. Adoption is
an explicit actor attestation backed by a locally hash-checked artifact.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import threading
import time
import uuid

CHANNELS = {"mcp", "observed-app", "replay"}
STAGES = {"search_documents": "search", "open_source": "source",
          "record_learning": "record", "review_learning": "canonical",
          "acknowledge_reuse": "reuse"}
MAX_EVENTS = 500


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def regular(path):
    path = Path(path)
    if any(p.is_symlink() for p in (path, *path.parents)) or not path.is_file():
        raise ValueError("Expected a regular file without symlink components")
    return path.read_bytes()


def revision(graph):
    return digest(json.dumps(graph, sort_keys=True, separators=(",", ":")).encode())


def token(value, maximum=180):
    # Human labels and source paths are data. All browser rendering is textContent.
    return str(value)[:maximum].replace("\x00", "")


def sha(value):
    return value if isinstance(value, str) and re.fullmatch(r"[a-f0-9]{64}", value) else None


def reference(row):
    out = {k: token(row[k]) for k in ("project_id", "relative_path", "lesson_id", "status", "node_id") if row.get(k)}
    if sha(row.get("sha256")):
        out["sha256"] = row["sha256"]
    for key in ("line_start", "line_end"):
        if isinstance(row.get(key), int) and 0 < row[key] < 1000000:
            out[key] = row[key]
    return out


@contextmanager
def locked(root):
    root = Path(root).absolute()
    runtime = root / "runtime"
    if any(p.is_symlink() for p in (runtime, root, *root.parents)):
        raise ValueError("Refuse symlink activity root")
    runtime.mkdir(exist_ok=True, parents=True)
    fd = os.open(runtime / "activity.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "a+") as stream:
        fcntl.flock(stream.fileno(), fcntl.LOCK_EX)
        yield runtime


def read(root):
    path = Path(root) / "runtime/activity.json"
    if not path.exists():
        return {"schema_version": 1, "stream_id": None, "last_seq": 0, "events": []}
    data = json.loads(regular(path))
    if data.get("schema_version") != 1:
        raise ValueError("Unknown activity schema")
    return data


def append(root, event):
    if event["channel"] not in CHANNELS:
        raise ValueError("Unknown activity channel")
    with locked(root) as runtime:
        data = read(root)
        prior = next((e for e in data['events'] if all(e.get(k)==event.get(k) for k in ('channel','call_id','stage','phase'))), None)
        if prior:
            if prior['receipt_sha256'] != event['receipt_sha256']:
                raise ValueError('Receipt identity collision')
            return prior
        seq = data["last_seq"] + 1
        event = {**event, "event_id": str(uuid.uuid4()), "seq": seq,
                 "at": datetime.now(timezone.utc).isoformat()}
        data.update(stream_id=data["stream_id"] or str(uuid.uuid4()), last_seq=seq,
                    events=(data["events"] + [event])[-MAX_EVENTS:])
        fd, temporary = tempfile.mkstemp(prefix=".activity-", dir=runtime)
        try:
            with os.fdopen(fd, "w") as stream:
                json.dump(data, stream, ensure_ascii=True)
            os.replace(temporary, runtime / "activity.json")
        finally:
            Path(temporary).unlink(missing_ok=True)
        return event


def observe(root, name, args, output=None, error=None, *, channel="mcp", call_id=None, elapsed_ms=None, instance_id=None):
    if name not in STAGES:
        return None
    output = output or {}
    event = {"channel": channel, "stage": STAGES[name], "tool": name,
             "call_id": token(call_id or str(uuid.uuid4())), "refs": [],
             "result": "success", "semantic_adoption": False, "phase": "complete"}
    if elapsed_ms is not None:
        event["elapsed_ms"] = max(0, round(elapsed_ms))
    if instance_id:
        event["instance_id"] = token(instance_id)
    if args.get('project'):
        event['project_id'] = token(args['project'])
    if error is not None:
        # Exceptions may contain tool inputs, paths, bodies or environment data.
        message = str(error)
        code = 'SHA_MISMATCH' if 'SHA' in message else ('AUTHORIZATION_REQUIRED' if 'authoriz' in message.lower() else 'TOOL_REJECTED')
        event.update(result="rejected", code=code)
    elif name == "search_documents":
        rows = output.get("results", [])
        event.update(result="success" if rows else "empty", count=len(rows),
                     refs=[reference(row) for row in rows[:20]],
                     candidate_count=sum(row.get("status") == "candidate" for row in rows),
                     query_sha256=digest(str(args.get("query", "")).encode()))
    elif name == "open_source":
        event.update(refs=[reference(output)], sha_checked=True)
    elif name == "record_learning":
        event.update(result="success" if output.get("indexed") else "pending-index",
                     duplicate=bool(output.get("duplicate")),
                     refs=[reference({**output, "project_id": args.get("lesson", {}).get("source_projects", [None])[0]})])
    elif name == "review_learning":
        event.update(refs=[reference(output)], sha_checked=True, conditions_returned=True)
    elif name == "acknowledge_reuse":
        event.update(result="attested", refs=[reference(output)], semantic_adoption=True,
                     adoption_basis="actor-attestation-with-artifact-sha",
                     review_event_id=output["review_event_id"],
                     artifact=output["artifact"], artifact_sha256=output["artifact_sha256"],
                     action_sha256=output["action_sha256"])
    # This digest proves receipt consistency, not server signature or truth.
    event["receipt_sha256"] = digest(json.dumps(event, sort_keys=True).encode())
    return append(root, event)



def begin(root, name, args, call_id, instance_id=None):
    if name not in STAGES:
        return None
    event = {"channel": "mcp", "stage": STAGES[name], "tool": name,
             "call_id": token(call_id), "refs": [], "result": "running",
             "phase": "start", "semantic_adoption": False}
    if args.get("project"):
        event["project_id"] = token(args["project"])
    if instance_id:
        event["instance_id"] = token(instance_id)
    event["receipt_sha256"] = digest(json.dumps(event, sort_keys=True).encode())
    return append(root, event)


class Session:
    """A process lease, not a claim that a model is currently doing work."""
    def __init__(self, root, context):
        self.root, self.context = Path(root), context
        self.instance_id = str(uuid.uuid4())
        self.started_at = datetime.now(timezone.utc).isoformat()
        self.state, self.tool = "idle", None
        self.stop = threading.Event()
        self.mutex = threading.Lock()

    def publish(self):
        with self.mutex:
            row = {"instance_id": self.instance_id, "pid": os.getpid(),
                   "project_id": self.context.get("project_id") if self.context else None,
                   "started_at": self.started_at, "last_seen": datetime.now(timezone.utc).isoformat(),
                   "state": self.state, "tool": self.tool, "revision": "tool-receipts-v2-live"}
            with locked(self.root) as runtime:
                directory = runtime / "activity-producers"
                if directory.is_symlink():
                    raise ValueError("Refuse symlink producer directory")
                directory.mkdir(mode=0o700, exist_ok=True)
                target = directory / (self.instance_id + ".json")
                fd, temporary = tempfile.mkstemp(prefix=".lease-", dir=directory)
                try:
                    with os.fdopen(fd, "w") as stream:
                        json.dump(row, stream)
                    os.replace(temporary, target)
                finally:
                    Path(temporary).unlink(missing_ok=True)

    def set_state(self, name=None):
        with self.mutex:
            self.state, self.tool = ("running", name) if name in STAGES else ("idle", None)
        try:
            self.publish()
        except Exception:
            pass

    def __enter__(self):
        try:
            self.publish()
        except Exception:
            pass
        def heartbeat():
            while not self.stop.wait(5):
                try:
                    self.publish()
                except Exception:
                    pass
        self.thread = threading.Thread(target=heartbeat, daemon=True)
        self.thread.start()
        return self

    def __exit__(self, *_):
        self.stop.set()
        self.thread.join(timeout=1)
        try:
            with locked(self.root) as runtime:
                directory = runtime / "activity-producers"
                if not directory.is_symlink():
                    (directory / (self.instance_id + ".json")).unlink(missing_ok=True)
        except Exception:
            pass


def producers(root):
    directory = Path(root) / "runtime/activity-producers"
    if not directory.exists():
        return []
    if directory.is_symlink():
        raise ValueError("Refuse symlink producer directory")
    now = datetime.now(timezone.utc)
    rows = []
    for path in sorted(directory.glob("*.json"))[:64]:
        if not re.fullmatch(r"[a-f0-9-]{36}\.json", path.name):
            continue
        try:
            row = json.loads(regular(path))
            age = (now - datetime.fromisoformat(row["last_seen"])).total_seconds()
            if 0 <= age < 20 and row.get("revision") == "tool-receipts-v2-live":
                rows.append({k: row[k] for k in ("instance_id", "pid", "project_id", "started_at", "last_seen", "state", "tool", "revision")})
        except (ValueError, KeyError, TypeError):
            continue
    return rows


def canonical(root, lesson_id, expected_sha256):
    # Observed-app preview has a fixed snapshot allowlist. The instrumented
    # server resolves its own authoritative native ledger instead.
    manifest = Path(root) / "runtime/observed-sources.json"
    if manifest.exists():
        row = json.loads(regular(manifest))["lessons"].get(lesson_id)
        if not row:
            raise ValueError("Lesson absent from observed snapshot")
        path, indexed_sha = row["absolute_path"], row["sha256"]
    else:
        import backend
        row = backend.all_lessons(root).get(lesson_id)
        if not row:
            raise ValueError("Unknown lesson")
        path, indexed_sha = row["absolute_path"], row["sha256"]
    if row.get('status') == 'needs-review':
        raise ValueError('Invalidated lesson requires review')
    raw = regular(path)
    if digest(raw) != expected_sha256 or indexed_sha != expected_sha256:
        raise ValueError("Canonical SHA mismatch")
    import native_builder
    lesson = native_builder.parse_lesson(raw.decode("utf-8"))
    if lesson["lesson_id"] != lesson_id or lesson["status"] == "needs-review":
        raise ValueError("Canonical identity or state mismatch")
    return {"lesson_id": lesson_id, "sha256": expected_sha256,
            "status": lesson["status"], "project_id": lesson["source_projects"][0],
            "applies_to": lesson["applies_to"], "does_not_apply_to": lesson["does_not_apply_to"],
            "verification": lesson["verification"], "body": lesson["body"],
            "line_start": 1, "line_end": len(raw.decode().splitlines()),
            "semantic_adoption": False}


def acknowledge(root, args, *, channel="mcp", context=None):
    if not all(args.get(key) is True for key in ("applicability_checked", "exclusions_checked", "adopted")):
        raise ValueError("Explicit applicability, exclusions and adoption attestation required")
    current = canonical(root, args["lesson_id"], args["expected_sha256"])
    if context and current["project_id"] != context["project_id"]:
        raise ValueError("Reuse attestation is scoped to the bound project")
    reviewed = next((e for e in read(root)["events"] if e["event_id"] == args["review_event_id"]), None)
    if not reviewed or reviewed["stage"] != "canonical" or reviewed["result"] != "success" or reviewed["channel"] != channel:
        raise ValueError("A successful canonical receipt in the same channel is required")
    if not any(r.get("lesson_id") == current["lesson_id"] and r.get("sha256") == current["sha256"] for r in reviewed["refs"]):
        raise ValueError("Review receipt belongs to a different canonical")
    relative = Path(args["artifact"])
    if relative.is_absolute() or ".." in relative.parts or relative.parts[:2] != ("runtime", "reuse-evidence"):
        raise ValueError("Evidence artifact must be in runtime/reuse-evidence")
    raw = regular(Path(root) / relative)
    if not raw or digest(raw) != args["artifact_sha256"]:
        raise ValueError("Artifact SHA mismatch")
    if not isinstance(args["action"], str) or not 12 <= len(args["action"]) <= 240:
        raise ValueError("A specific adoption action is required")
    return {**reference(current), "review_event_id": reviewed["event_id"], "artifact": str(relative),
            "artifact_sha256": args["artifact_sha256"], "action_sha256": digest(args["action"].encode()),
            "adoption_basis": "actor-attestation-with-artifact-sha", "promoted": False}


def view(root, after=0):
    data = read(root)
    graph = json.loads(regular(Path(root) / "graphify-out/graph.json"))
    nodes = graph["nodes"]
    events = []
    for event in data["events"]:
        if event["seq"] <= after:
            continue
        mapped = []
        for ref in event["refs"]:
            matches = [str(n["id"]) for n in nodes if (
                (ref.get("lesson_id") and n.get("lesson_id") == ref["lesson_id"]
                 and ref.get('sha256') == n.get('source_sha256')) or
                (not ref.get("lesson_id") and ref.get("project_id") == n.get("project_id")
                 and ref.get("relative_path") == n.get("original_relative_path")
                 and ref.get("sha256") == n.get("source_sha256")))]
            if ref.get("node_id") in matches:
                matches = [ref["node_id"]]
            mapped.extend(matches[:5])
        events.append({**event, "node_ids": sorted(set(mapped)), "mapped": bool(mapped)})
    config_path = Path(root) / "runtime/activity-config.json"
    config = json.loads(regular(config_path)) if config_path.exists() else {"dataset": "local-isolated"}
    return {**data, "events": events, "graph_revision": revision(graph), "config": config,
            "truncated_before": data["events"][0]["seq"] if data["events"] else 0,
            "producers": producers(root), "served_at": datetime.now(timezone.utc).isoformat()}
