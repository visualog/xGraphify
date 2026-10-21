# Architecture

xGraphify is a local integration around the vendored Graphify engine, based on
`graphifyy 0.9.92` with explicitly labelled local security changes. It is not an
upstream release or a replacement implementation of Graphify's graph engine.

## Data flow

1. An operator selects specific source documents and records their project,
   original path, SHA256, and reviewed semantic annotations in local `input/`.
2. The builder calls Graphify's `build_from_json`, community analysis, report,
   JSON and HTML exporters for each project's fragment.
3. Graphify's `global_add` combines fragments in an isolated `global/` directory.
   This integration redirects the native global store; it does not use the
   default home-directory store.
4. A separately reviewed cross-project relation manifest is applied after that
   merge. Both endpoints require current source SHA, line range and literal
   excerpts. Invalid or stale evidence is excluded with a reason.
5. A small HTML extension adds project filters, project colors, shared topics
   and evidence panels to Graphify's native HTML output. Community groups remain
   different from project ownership.

The generated graph contains source excerpts and local paths. Treat all local
generated files as private, even though the source repository uses synthetic
examples only.

## MCP boundary

The stdio adapter exposes `hub_status`, `search_documents`, `open_source`,
`lesson_schema`, `record_learning`, `correct_learning`, and `graph_neighborhood`.
Search uses Graphify's query renderer/ranker with project and lesson-state
filters. It returns evidence extracts rather than generated factual answers.
`open_source` accepts indexed document paths and checks current SHA and path
boundaries. Lesson sources are separate canonical memory files.

`record_learning` validates the structured lesson, saves it with native
`save-result`, rebuilds the graph in a fresh subprocess, and calls native
`reflect`. It creates a project candidate; it does not automatically promote
learning to shared knowledge. Corrections are a separate explicit operation.

Project instructions and explicit user restrictions remain authoritative. A
fresh deployment must obtain authorization for central candidate writes;
binding a project is not itself consent. The demo opts in for its synthetic
projects. A lifecycle instruction is executed by the agent during an active
request, not by an app-close hook or background conversation recorder.

## Boundaries

- No automatic project discovery, credential discovery, external provider call,
  hook installation, watch process, or configuration deployment is part of the
  demo flow.
- The vendored upstream CLI still contains optional provider/install features.
  Invoking those separately has a different scope and must be reviewed first.
- Existing projects, their rules, and global Codex settings are read-only inputs
  to the integration. Setup and validation write only local hub outputs.
- Topic association is evidence of related discussion. A reuse candidate is not
  proof that a technique works in another project.
- SHA pinning detects changes; it does not automatically refresh sources or
  establish the truth of a document's claims.

See [SECURITY.md](../SECURITY.md) and the synthetic demo for a reproducible,
bounded example.
