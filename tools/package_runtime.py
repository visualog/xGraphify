#!/usr/bin/env python3
"""Repackage the pinned official wheel with the reviewed source export.

Standard library only. Does not import Graphify, execute package build hooks,
install dependencies, contact a network, or edit global/project settings.
Run from the repository root; install the resulting hash-pinned local wheel
explicitly in a dedicated virtual environment.
"""
from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import io
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]
BASE_SHA = "9722846e627a369150107dd792145c3e3a53e3d3da46f7a7bff9f96b75da857c"
VERSION = "0.9.92+local.security1"


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def regular(path):
    if path.is_symlink() or any(p.is_symlink() for p in path.parents) or not path.is_file():
        raise ValueError("Expected a regular nonsymlinked file: " + str(path))
    return path.read_bytes()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheel", type=Path, required=True,
                        help="Downloaded graphifyy-0.9.92-py3-none-any.whl")
    parser.add_argument("--output", type=Path, default=ROOT / "runtime")
    args = parser.parse_args(argv)
    base = regular(args.wheel.absolute())
    if digest(base) != BASE_SHA:
        raise ValueError("The base wheel does not match the pinned official artifact")
    provenance = json.loads(regular(ROOT / "supply-chain/source-provenance.json"))
    source_rows = provenance["source_files"]
    source_payload = {}
    for row in source_rows:
        relative = Path(row["path"])
        if relative.is_absolute() or ".." in relative.parts or relative.parts[:2] != ("src", "graphify"):
            raise ValueError("Invalid source manifest path")
        raw = regular(ROOT / relative)
        if digest(raw) != row["exported_sha256"]:
            raise ValueError("Source differs from the reviewed export: " + str(relative))
        source_payload[str(relative.relative_to("src"))] = raw
    entries = {}
    old_info = "graphifyy-0.9.92.dist-info/"
    new_info = "graphifyy-" + VERSION + ".dist-info/"
    with zipfile.ZipFile(io.BytesIO(base)) as archive:
        upstream_sources = {n for n in archive.namelist() if n.startswith("graphify/") and not n.endswith("/")}
        if upstream_sources != set(source_payload):
            raise ValueError("Source export does not cover exactly the upstream wheel payload")
        for item in archive.infolist():
            if item.is_dir() or item.filename.endswith("/RECORD"):
                continue
            relative = Path(item.filename)
            if relative.is_absolute() or ".." in relative.parts:
                raise ValueError("Unsafe wheel member")
            raw = source_payload.get(item.filename, archive.read(item))
            name = item.filename.replace(old_info, new_info, 1)
            if name == new_info + "METADATA":
                if raw.count(b"Version: 0.9.92\n") != 1:
                    raise ValueError("Unexpected upstream metadata version")
                raw = raw.replace(b"Version: 0.9.92\n", ("Version: " + VERSION + "\n").encode(), 1)
            entries[name] = raw
    record = io.StringIO(newline="")
    writer = csv.writer(record)
    for name, raw in sorted(entries.items()):
        value = base64.urlsafe_b64encode(hashlib.sha256(raw).digest()).decode().rstrip("=")
        writer.writerow([name, "sha256=" + value, len(raw)])
    writer.writerow([new_info + "RECORD", "", ""])
    entries[new_info + "RECORD"] = record.getvalue().encode()
    output_dir = args.output.absolute()
    if output_dir.is_symlink() or any(p.is_symlink() for p in output_dir.parents):
        raise ValueError("Refuse a symlinked output directory")
    output_dir.mkdir(parents=True, exist_ok=True)
    output = output_dir / ("graphifyy-" + VERSION + "-py3-none-any.whl")
    if output.is_symlink():
        raise ValueError("Refuse a symlinked output wheel")
    # Fixed timestamps and ordering make this packaging operation repeatable.
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, raw in sorted(entries.items()):
            item = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            item.compress_type = zipfile.ZIP_DEFLATED
            item.external_attr = 0o100644 << 16
            archive.writestr(item, raw)
    result_sha = digest(regular(output))
    lock = output_dir / "requirements-local.txt"
    if lock.is_symlink():
        raise ValueError("Refuse a symlinked output lock")
    # Generated absolute paths are local runtime state, never a tracked input.
    lock.write_text(str(output) + " --hash=sha256:" + result_sha + "\n", encoding="utf-8")
    print(json.dumps({"version": VERSION, "wheel": str(output), "sha256": result_sha,
                      "base_sha256": BASE_SHA, "source_files": len(source_payload)}, indent=2))


if __name__ == "__main__":
    main()
