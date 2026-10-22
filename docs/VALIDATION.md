# Export validation

## Supported app metadata follow-up, 2026-10-23

The intake and workspace passed **70 tests with no skips**, including metadata
discarding, response scope, actual-agent identity boundaries, observer effects,
out-of-order and repeated polls, expiry and unrelated-file/symlink refusal.
These are synthetic regression tests, distinct from app execution evidence.

Two actual supported app-tool observations supplied 60 chats and the current
chat's one explicit root agent. An actual chat changed from idle to active
between observations. After intake, the already-open in-app dashboard displayed
that difference without a page reload. This establishes real metadata intake
and automatic display refresh. It does not establish an exact transition time,
an actual agent status transition, or a scheduled heartbeat execution. The
heartbeat was registered; its first actual scheduled run must be checked
separately. Existing project sources/rules and global settings were preserved.

## Workspace follow-up, 2026-10-23

The current workspace extension passed **64 tests with no skips**. The same
suite passed in a source-only export using the earlier isolated environment;
this follow-up did not reinstall dependencies. Actual in-app browser checks
covered project filtering, search, current source and canonical reads, relation
evidence, responsive layout and live MCP receipt updates. These checks do not
establish physical-device or assistive-technology behavior.

The app-wide runtime transport remains a separate integration boundary. A
Graphify receipt, an imported app snapshot and a live agent status are different
observations. The earlier snapshot expiry and coverage limitations below still
apply until a supported collector supplies fresh observations.

## Workspace extension, 2026-10-22

The current source export passed **59 tests with no skips** in a separate fresh
CPython 3.14 virtual environment. Hash-pinned dependencies were installed from
an existing offline wheel cache; no prior virtual environment, private project
input, or live runtime was copied. Packaging reproduced the pinned local wheel
below, `pip check` passed, and the repository's two-project synthetic lifecycle
passed with actual stdio MCP transport.

The additional tests exercise receipt ordering, bounded queues, stale leases,
snapshot expiry, parallel session states, safe file metadata, non-Git allowlist
fallback, inert untrusted strings, selection preservation, reduced-motion data
updates and DOM interaction contracts. They do **not** establish actual browser
rendering, keyboard navigation, responsive layout or assistive-technology use.

Read-only loopback HTTP checks cover the workspace and native graph, official
search, source SHA checks, and Host/Origin/private-path restrictions. A current
Codex app connection separately produced actual search/source/new candidate/
canonical/reuse receipts; private evidence stays outside this repository.
Configuration-route checks for existing projects used independent stdio
processes, not task executions in every project chat. App state in the dashboard
is an explicit supported-tool metadata snapshot with a 120-second TTL. A
continuous app-state collector, real agent/role identifiers and external search
observation remain unconnected. See [OBSERVABILITY.md](OBSERVABILITY.md).

The earlier export results below refer to their original revision and scope.

Validated on 2026-10-21 using CPython 3.14.6, macOS arm64 and a separate local
virtual environment. The existing operational hub and Codex configuration were
not used as output destinations. No real project documents or lessons are
required by these checks.

## Regression suite

```sh
.venv/bin/python -I -B -m unittest discover -s tests -v
.venv/bin/python -m pip check
```

**33 tests passed**, and dependency consistency passed:

| Area | Tests | Selected checks |
| --- | ---: | --- |
| Security regressions | 12 | isolated launchers, hostile interpreter markers, cwd/PYTHONPATH shadowing, symlink and parent-swap writes |
| Cross-project relations | 7 | current SHA and excerpts, stale evidence rejection, collisions, malformed entries, candidate states |
| Native HTML extension | 6 | native contract, inert HTML/script data, JS parsing, project filtering and hidden-selection reset |
| MCP/source contracts | 8 | tool schemas, explicit authorization, denied writes create no files, project/state filters, changed source and canonical SHA rejection |

Some UI tests invoke Node.js for JavaScript parsing and DOM stubs. Install a
local Node.js runtime for the full UI assertions; tests report skips when it is
unavailable. This run used Node.js 26.8.1 with no skips.

## Synthetic lifecycle

```sh
.venv/bin/python -I -B integration/demo.py init
.venv/bin/python -I -B integration/demo.py verify
```

The fresh demo built two projects and two synthetic source documents, with
seven nodes, seven edges and one evidence-backed cross-project association.
Verification passed document search, current source SHA, native `save-result`,
native graph rebuild, native `reflect`, canonical readback, candidate retrieval
and applicability review, UUID duplicate suppression, and a stdio MCP search.
The saved candidate is explicitly synthetic and stays in ignored local data.

The same lifecycle also passed with a separate temporary `--root`, so the
example does not require an existing hub. Re-running `init` against an existing
`input/` is refused. `verify` can reuse its stable synthetic UUID.

This export validation did not create a new Codex Desktop chat or revalidate
every existing project. It validates the exported implementation with synthetic
inputs and actual stdio transport. Existing live-environment reports and their
private project data are intentionally outside this repository.

## Artifact and publication checks

- The base wheel SHA matches the pinned `graphifyy 0.9.92` artifact.
- The patch reproduces all 232 exported Graphify payload files from that wheel.
- Two packaging runs produced the same local wheel SHA256:
  `13c8f9340523f1ff9a4c710d1deae5d6f80df56c0d84db870093af5743af948b`.
- All rebuilt wheel RECORD hashes/sizes passed; an incorrect base artifact was
  refused before producing output.
- The bundled vis-network asset SHA and upstream licenses/NOTICE were checked.
- The publication file list contains no runtime environment, wheels, real
  corpora, canonical lessons, project inventory, evidence or local settings.
  Selected personal-path/project-ID and credential-marker scans found no hits.

These checks establish the stated boundaries and reproducibility for this
snapshot. They do not establish a full malware audit, current advisory coverage,
attestation verification, physical-device behavior or platform-independent
dependency compatibility. See [SECURITY.md](../SECURITY.md).
