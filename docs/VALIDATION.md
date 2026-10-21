# Export validation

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
