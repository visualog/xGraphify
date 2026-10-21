# Runtime provenance and scope

The source is based on the official Graphify **0.9.92** wheel, SHA256
`9722846e627a369150107dd792145c3e3a53e3d3da46f7a7bff9f96b75da857c`.
The corresponding upstream tag resolved to commit
`86c57be8204673c2a1b9849a3292a7dd3ab373d8` during the earlier local review.
The exported wheel source has 232 payload files. File-by-file upstream/export
hashes and changed paths are in `source-provenance.json`; `security.patch`
describes this exported source against the exact base wheel.

This is a local derivative labelled **0.9.92+local.security1**. Security changes
isolate Python launches, stop treating checkout interpreter markers as command
authority, and anchor project skill writes to POSIX directory descriptors.
The source also replaces deployment-specific paths with explicit portable
placeholders. Upstream skills, optional providers, hooks and watch capabilities
remain in the upstream source distribution; the hub demo does not invoke them.
Do not run upstream install/hook/provider commands merely to use this hub.

`tools/package_runtime.py` accepts only the pinned official wheel and a source
tree matching this manifest. It changes the version, replaces the Graphify
payload, rebuilds RECORD, and writes a deterministic local wheel using only the
standard library. It does not invoke setuptools/build hooks, install anything,
read credentials, or contact a network. Download the base with
`requirements-base.txt`; do not install the unpatched base wheel for the hub.

`requirements-macos-arm64-py314.txt` pins the reviewed dependency snapshot and
hashes for **CPython 3.14, macOS arm64, non-free-threaded**. Platform-specific
hashes intentionally fail closed on incompatible wheels. Other Python versions
or architectures require an independently resolved and reviewed lock. It does
not install optional provider/media/database/MCP extras. The hub stdio boundary
uses the pinned `jsonschema` package and does not require the upstream MCP extra.
`requirements-tooling.txt` pins pip 26.2.0 for a dedicated environment.

The earlier deployment review compared source/wheel payloads and queried known
advisories. Those private environment reports are not published here. This
export rechecks hashes and patch reproducibility, not current advisory databases,
native dependency behavior, attestation signatures, certificates or transparency
proofs. Matching a PyPI artifact hash detects corruption relative to that pinned
artifact; it is not independent publisher authentication or a safety certificate.

Primary provenance links: [PyPI release metadata](https://pypi.org/pypi/graphifyy/0.9.92/json),
[pinned upstream source](https://github.com/Graphify-Labs/graphify/tree/86c57be8204673c2a1b9849a3292a7dd3ab373d8),
[upstream repository](https://github.com/Graphify-Labs/graphify).
