#!/usr/bin/env python3
"""Stdio-only compatibility server for the official Graphify backend."""
import argparse
import json
from pathlib import Path
import sys
import time
import uuid

# Use this reviewed, absolute sibling directory even under Python -I. Never
# import modules from the caller's project/current directory.
_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))
import backend
import activity

SESSION = None


def spec(name, description, properties, required=(), *, read_only=True, destructive=False):
    return {"name": name, "description": description,
            "inputSchema": {"type": "object", "properties": properties, "required": list(required), "additionalProperties": False},
            "annotations": {"readOnlyHint": read_only, "destructiveHint": destructive,
                            "idempotentHint": read_only, "openWorldHint": False}}


# Stable tool names and input schemas; authorization is installation-specific.
TOOLS = [
    spec('search_documents', 'Search allowlisted project documents and bounded reusable lessons. Omitted project uses the server active context; explicit registered projects remain readable. Returns evidence extracts with project, source SHA and line range; never an inferred answer.', {'query': {'type':'string'}, 'project': {'type':'string'}, 'include_candidates': {'type':'boolean','default':False}, 'lessons_only': {'type':'boolean','default':False}, 'related': {'type':'boolean','default':False}, 'limit': {'type':'integer','minimum':1,'maximum':20}}, ['query']),
    spec('open_source', 'Read only a registered project document at its indexed SHA. Rejects traversal, symlinks and changed sources.', {'project': {'type':'string'}, 'relative_path': {'type':'string'}, 'start': {'type':'integer','minimum':1}, 'end': {'type':'integer','minimum':1}}, ['project','relative_path']),
    spec('hub_status', 'Inspect current immutable document generation, live lesson states and the user-approved read-only-project/central-candidate learning policy. Read that policy before deciding whether to skip learning.', {}),
    spec('record_learning', 'Save a candidate learning with symptom, cause, resolution, evidence and applicability. Ordinary read-only project requests preserve original files while the user-approved central candidate lifecycle continues; explicit central/no-write prohibitions and actual approval/sandbox limits win. In a bound context, source_projects must include its project ID. It is not a project rule or a verified fact. Use the lesson schema returned by lesson_schema.', {'lesson': {'type':'object'}}, ['lesson'], read_only=False),
    spec('lesson_schema', 'Return the normalized lesson JSON schema before recording or reviewing learning.', {}),
    spec('correct_learning', 'Record a counterexample/correction as a new candidate and invalidate the previous lesson while keeping history. Bound contexts can correct their own non-shared lessons; shared or other-project findings require a candidate counterexample and explicit hub review.', {'lesson_id': {'type':'string'}, 'lesson': {'type':'object'}, 'reason': {'type':'string'}}, ['lesson_id','lesson','reason'], read_only=False, destructive=True),
    spec('graph_neighborhood', 'Run the official Graphify query renderer against the native graph and return graph SHA plus context. Native DiGraph relation diagnostics are available in build evidence.', {'query': {'type':'string'}, 'budget': {'type':'integer','minimum':200,'maximum':5000}}, ['query']),
]

TOOLS += [
    spec('review_learning', 'Read a canonical learning at its expected SHA and return applicability/exclusions. This is an integrity check, not semantic review or adoption.', {'lesson_id': {'type':'string'}, 'expected_sha256': {'type':'string','pattern':'^[a-f0-9]{64}$'}}, ['lesson_id','expected_sha256']),
    spec('acknowledge_reuse', 'Explicit actor attestation of adoption, after a canonical receipt and applicability/exclusion review. Requires a local evidence artifact SHA. Does not independently verify semantic adoption and never promotes a candidate.', {
        'lesson_id': {'type':'string'}, 'expected_sha256': {'type':'string','pattern':'^[a-f0-9]{64}$'},
        'review_event_id': {'type':'string','format':'uuid'},
        'applicability_checked': {'const':True}, 'exclusions_checked': {'const':True}, 'adopted': {'const':True},
        'artifact': {'type':'string'}, 'artifact_sha256': {'type':'string','pattern':'^[a-f0-9]{64}$'},
        'action': {'type':'string','minLength':12,'maxLength':240}},
        ['lesson_id','expected_sha256','review_event_id','applicability_checked','exclusions_checked','adopted','artifact','artifact_sha256','action'], read_only=False),
]


def call(root, name, args, context=None):
    import jsonschema
    started = time.perf_counter()
    call_id = str(uuid.uuid4())
    instance_id = SESSION.instance_id if SESSION else None
    scoped = {**(args if isinstance(args, dict) else {}), **({'project': context['project_id']} if context else {})}
    if SESSION:
        SESSION.set_state(name)
    try:
        activity.begin(root, name, scoped, call_id, instance_id)
    except Exception:
        pass
    try:
        if not isinstance(args, dict):
            raise ValueError("arguments must be an object")
        tool = next((item for item in TOOLS if item["name"] == name), None)
        if not tool:
            raise ValueError("unknown tool")
        jsonschema.validate(args, tool["inputSchema"])
        if name == 'review_learning':
            output = activity.canonical(root, args['lesson_id'], args['expected_sha256'])
        elif name == 'acknowledge_reuse':
            if not backend.readonly_learning_policy(context)['standing_authorization_applies']:
                raise ValueError('An authorized bound project is required')
            output = activity.acknowledge(root, args, context=context)
        else:
            output = backend.call(root, name, args, context)
        if name == 'hub_status':
            output['activity_receipts'] = {'revision':'tool-receipts-v2-live','channel':'mcp',
                'metadata_only':True,'max_events':activity.MAX_EVENTS,
                'additional_tools':['review_learning','acknowledge_reuse'],
                'instance_id':instance_id, 'pid':__import__('os').getpid(), 'automatic':True}
            output['compatibility_layer'] = 'seven legacy schemas plus explicit canonical/reuse receipts'
    except Exception as exc:
        # Receipt failure never masks the original tool rejection.
        try:
            activity.observe(root, name, scoped, error=exc, call_id=call_id,
                elapsed_ms=(time.perf_counter()-started)*1000, instance_id=instance_id)
        except Exception:
            pass
        if SESSION:
            SESSION.set_state()
        raise
    try:
        event = activity.observe(root, name, scoped, output, call_id=call_id,
            elapsed_ms=(time.perf_counter()-started)*1000, instance_id=instance_id)
        if event:
            output['_activity'] = {k:event[k] for k in ('event_id','seq','stage','result','channel')}
    except Exception:
        # A saved candidate must not appear as a failed write because telemetry
        # failed afterwards. Report the missing receipt separately.
        output['_activity_error'] = 'LOCAL_RECEIPT_UNAVAILABLE'
    if SESSION:
        SESSION.set_state()
    return output


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=backend.ROOT)
    parser.add_argument("--project")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    # Every runtime load stays in the new official root. A stale shim that sends
    # the old pilot root fails clearly instead of writing into the pilot.
    if not (root / "input/source-registry.json").is_file() or not (_HERE / "native_builder.py").is_file():
        parser.error("Expected the isolated official Graphify root")
    context = backend.resolve_context(root, args.project)
    global SESSION
    with activity.Session(root, context) as SESSION:
        run(root, context)
    SESSION = None


def run(root, context):
    for line in sys.stdin:
        request = None
        try:
            request = json.loads(line)
            if "id" not in request:
                continue
            method, params = request.get("method"), request.get("params", {})
            if method == "initialize":
                requested = params.get("protocolVersion")
                result = {"protocolVersion": requested if requested in {"2024-11-05", "2025-03-26", "2025-06-18"} else "2024-11-05",
                          "capabilities": {"tools": {"listChanged": False}},
                          "serverInfo": {"name": "graphify-official-compatibility", "version": "1.2.0+live"},
                          "instructions": backend.instructions(context)}
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                result = {"tools": TOOLS}
            elif method == "tools/call":
                try:
                    output = call(root, params["name"], params.get("arguments", {}), context)
                    result = {"content": [{"type": "text", "text": json.dumps(output, ensure_ascii=False)}], "isError": False}
                except Exception as exc:
                    result = {"content": [{"type": "text", "text": str(exc)}], "isError": True}
            else:
                print(json.dumps({"jsonrpc": "2.0", "id": request["id"], "error": {"code": -32601, "message": "Method not found"}}), flush=True)
                continue
            print(json.dumps({"jsonrpc": "2.0", "id": request["id"], "result": result}, ensure_ascii=False), flush=True)
        except Exception as exc:
            print(json.dumps({"jsonrpc": "2.0", "id": request.get("id") if isinstance(request, dict) else None,
                              "error": {"code": -32600, "message": str(exc)}}), flush=True)


if __name__ == "__main__":
    main()
