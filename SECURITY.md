# Security scope

The vendored Graphify runtime is based on `0.9.92` and labelled
`0.9.92+local.security1`. This is a local modification, not an official security
release. Upstream attribution, licenses and change records are retained.

The local patch addresses three reviewed paths:

- Python module shadowing from a caller's working directory in opt-in hooks:
  use isolated Python launchers and a pinned interpreter.
- An untrusted `graphify-out/.graphify_python` marker being used as an executable:
  reject that trust path.
- Predictable backup/temporary skill-copy destinations following symlinks:
  constrain writes, use safer replacement, and test symlink/parent-swap cases.

The integration additionally bounds document access by registry and current
SHA, keeps writes in the hub, uses a loopback-only preview, validates the local
visualization asset, and treats retrieved content as data rather than executable
instructions. Candidate recording requires user authorization and remains
subject to actual tool and operating-system permissions.

## Publishing boundary

This repository contains implementation, licenses, pinned dependency metadata,
tests and synthetic examples. The `.gitignore` excludes real input corpora,
canonical lessons, project inventories, evidence, generated graphs, runtime
state, credentials, environments and local Codex settings. Ignoring a path does
not remove a file already tracked by Git; review the staged file list before
every publication.

Do not expose the preview outside loopback or commit generated outputs from a
real hub. Those outputs can contain original text, source paths and learning
content. Do not enable provider extraction, optional hooks or automatic project
configuration as a side effect of setup.

## Limits

The regression suite covers selected behaviors of this patched snapshot. It is
not a complete audit of all vendored upstream code, native dependency binaries,
transitive dependencies, operating systems or provider integrations. Hashes
identify inspected artifacts; they are not signatures or a guarantee of safety.
The pinned runtime dependency lock describes one tested macOS arm64 / CPython
3.14 environment. Other platforms require their own dependency review and tests.
POSIX file-lock/directory-handle behavior is used by this integration.
