# Third party notices

`src/graphify/` is derived from Graphify 0.9.92, copyright 2026 Safi Shamsi
and the Graphify contributors. The upstream Apache 2.0 `LICENSE`, historical
`LICENSE-MIT`, and `NOTICE` are retained verbatim at the repository root.
The exported source includes local security changes and portable path examples;
it is not a new official upstream release. Modified source files carry notices.
See `supply-chain/source-provenance.json` and `supply-chain/security.patch`.

`vendor/vis-network/vis-network.min.js` is vis-network 9.1.6, copyright
2011–2017 Almende B.V. and 2017–2019 visjs contributors. The original header
is retained. It offers Apache 2.0 or MIT terms; this distribution uses Apache
2.0, reproduced in `vendor/vis-network/LICENSE-APACHE-2.0`. Its artifact URL,
SHA256, SRI and size are recorded beside it in `manifest.json`.

The hash-pinned dependency requirements identify separately installed packages.
Their code and native wheels are not vendored here; installed distributions
retain their own licenses. No license notice here establishes a complete
malware audit or publisher-signature verification.
