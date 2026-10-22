# Local tool activity receipts

This optional integration extends the seven existing tools with `review_learning`
and `acknowledge_reuse`. It does not replace Graphify's graph, search ranker,
native memory, or candidate states. It adds no provider, background conversation
reader, global setting, hook, or external transfer.

## What is observed

| Stage | Receipt means | Does not establish |
| --- | --- | --- |
| search | Actual returned references, including empty results | Semantic correctness or adoption |
| source | `open_source` returned an allowlisted current SHA and lines | Meaning was reviewed/adopted |
| record | Native save returned a candidate; indexing status is separate | Verification, promotion, or a new node on duplicate retry |
| canonical | Expected SHA matched registered and current canonical; conditions returned | Conditions were semantically evaluated |
| reuse | Actor explicitly attested applicability/exclusions/adoption, after a canonical receipt; evidence file SHA matched | Independent semantic or product efficacy proof |

Failures have separate receipts with fixed codes. No exception text is logged.
An activity points only at a native node with matching identity **and SHA**.
If the node is absent/stale, the panel says it is unmapped; it never invents
a success node/edge. Existing filters and candidate states remain authoritative.
Only returned, SHA-matching nodes are highlighted. Knowledge graph edges are
not animated as execution paths; an arbitrary incident edge does not establish
which action happened. Camera following is off by default and is opt-in.
Reduced motion, stop, and replay labels are explicit.

The current root page is the project workspace described in
[WORKSPACE.md](WORKSPACE.md); the native graph remains at `/graph.html`.
Incoming receipts use a bounded ordered effect queue rather than displaying
only the latest receipt. Overflow is counted, and pausing visual effects does
not pause incoming data. Initial saved history is never presented as live work.

## Local execution

Follow README installation first, then initialize the synthetic example once:

```sh
.venv/bin/python -I -B integration/demo.py init
.venv/bin/python -I -B integration/serve_graph.py --port 8770
```

Run a **separately connected** stdio server against this same isolated root:

```sh
.venv/bin/python -I -B integration/mcp_server.py --root /absolute/isolated/root --project synthetic-alpha
```

The server writes minimal `runtime/activity.json` receipts automatically for the
five stages; the preview polls the loopback-only read endpoint. No UI write API
is exposed. This command alone does not connect or replace an already-running
Codex Desktop MCP server. This implementation never edits MCP settings.

The journal retains at most 500 receipts with increasing cursors and a stream
identity. Query content, document/lesson bodies, actions' prose, exceptions,
conversation, authentication, and environment variables are not stored there.
References retain project/path, SHA, lines, candidate state and receipt IDs.
Artifact/action hashes are integrity evidence, not a server signature or proof
that the action prose is true. Local files are not tamper-proof audit logs.

## Explicit reuse

1. Search with `include_candidates=true` when needed.
2. Call `review_learning(lesson_id, expected_sha256)`; read returned applicability,
   exclusions, verification limits and body. This returns a receipt ID.
3. Perform the actual task. Put its bounded, non-secret evidence artifact under
   `runtime/reuse-evidence/` and compute its SHA256.
4. Call `acknowledge_reuse` with that canonical SHA/receipt ID, three explicit
   true assertions (`applicability_checked`, `exclusions_checked`, `adopted`),
   a specific action description, artifact relative path, and artifact SHA.

The current MCP attestation is limited to the authorized bound project's own
learning. It checks canonical freshness again, the same receipt channel and
artifact path/SHA. It refuses traversal/symlinks and never changes the lesson.
The panel displays **actor attestation**, not an independently verified fact.

## Existing Desktop connection: observed receipts

When preserving an existing server, `activity_cli.py snapshot --source OLD_ROOT
--root NEW_PREVIEW` reads only selected graph display inputs, project labels,
and minimal allowlisted references. It writes to the new preview only.
The preview is a dated graph snapshot, not an automatically refreshed mirror.

`activity_cli.py relay --root NEW_PREVIEW` accepts a JSON object on stdin with
`tool`, `call_id`, `arguments` and selected `output` metadata from an actual
`search_documents`, `open_source` or `record_learning` response. It strips bodies,
checks source receipts against the source allowlist/SHA and recorded candidates
against their canonical. Use an explicit local operator, not an unauthenticated
HTTP producer. Receipts are labeled **observed-app**, operator forwarded and
unsigned. They do not prove automatic ongoing Desktop integration.

The `canonical` and `attest` CLI actions perform explicit local file checks and
actor confirmation in that channel. They are **not** newly connected tools of
the old Desktop server. The panel says this. Saved receipt replay is labeled
as replay, never a fresh execution. A separate `replay` input channel is reserved
for clearly labeled fixtures; no random/decorative events are generated.

Only explicitly authorized new central candidates may use the existing app's
write tool. Never relay a failed record as a success or write canonical lessons
directly as a fallback. New MCP tools require a new authorized connection if
Desktop is to use them; that rollout is separate from this isolated preview.

## Live Desktop rollout (2026-10-22)

`1.2.0+live` adds a start/completion pair with one call ID, measured duration,
and a process lease refreshed every five seconds. A lease expires after twenty
seconds without refresh. The panel separately shows HTTP data availability,
instrumented MCP process availability, idle/running state and saved history.
A connected idle process does not create artificial work or animate indefinitely.

A shared deployment may replace only `integration/mcp_server.py` and add
`integration/activity.py` in the existing hub, after a hash baseline and backup.
The seven prior tool schemas, backend authorization, native engine, original
documents, project configurations/rules and global configuration remain unchanged.
Existing processes still run their old imported code until reconnected; a file
update or independent stdio test does not prove an existing Desktop chat switched.
Check that the **actual chat** returns `activity_receipts.revision =
"tool-receipts-v2-live"` and the two additional tools before claiming rollout.

For a live view without editing the operating graph HTML:

```sh
.venv/bin/python -I -B integration/serve_graph.py \
  --root /absolute/separate/html-cache \
  --source-root /absolute/operating/hub --port 8771
```

The source is opened read-only under its existing shared writer lock. Only graph
presentation inputs are copied to the separate cache, whose HTML is regenerated
with the official exporter when graph SHA changes. Activity and leases are read
from the source hub. Project filters survive automatic graph refresh; new
receipts after the previously observed cursor remain labeled as new, while
initial history and explicit replay remain labeled as saved receipts. The source
registry, canonical memories and source HTML are never rewritten by this mirror.
No general write endpoint, conversation watcher, provider or global hook is added.
