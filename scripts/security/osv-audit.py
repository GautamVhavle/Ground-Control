#!/usr/bin/env python3
"""Audit Cargo.lock dependencies against OSV advisories without extra packages."""

from __future__ import annotations

import argparse
import json
import sys
import tomllib
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

_OSV_BATCH_URL = "https://api.osv.dev/v1/querybatch"
_BATCH_SIZE = 200


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ecosystem", choices=("crates.io",), default="crates.io")
    parser.add_argument("--lockfile", type=Path, required=True)
    parser.add_argument(
        "--allow",
        default="",
        help="Comma-separated advisory IDs accepted for documented reasons",
    )
    return parser.parse_args()


def _locked_packages(lockfile: Path) -> list[tuple[str, str]]:
    data = tomllib.loads(lockfile.read_text(encoding="utf-8"))
    packages: list[tuple[str, str]] = []
    for package in data.get("package", []):
        source = str(package.get("source", ""))
        if not source.startswith("registry+"):
            continue
        name = package.get("name")
        version = package.get("version")
        if isinstance(name, str) and isinstance(version, str):
            packages.append((name, version))
    return packages


def _query_osv(packages: list[tuple[str, str]], ecosystem: str) -> dict[int, list[dict[str, Any]]]:
    findings: dict[int, list[dict[str, Any]]] = {}
    for offset in range(0, len(packages), _BATCH_SIZE):
        batch = packages[offset : offset + _BATCH_SIZE]
        payload = {
            "queries": [
                {"package": {"ecosystem": ecosystem, "name": name}, "version": version}
                for name, version in batch
            ]
        }
        request = urllib.request.Request(
            _OSV_BATCH_URL,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=30) as response:
            body: Any = json.load(response)
        for index, result in enumerate(body.get("results", []), start=offset):
            vulns = result.get("vulns", [])
            if vulns:
                findings[index] = vulns
    return findings


def main() -> int:
    args = _parse_args()
    if not args.lockfile.is_file():
        print(f"OSV audit: lockfile not found: {args.lockfile}", file=sys.stderr)
        return 2

    packages = _locked_packages(args.lockfile)
    allowed = {item.strip() for item in args.allow.split(",") if item.strip()}
    try:
        findings = _query_osv(packages, args.ecosystem)
    except (OSError, urllib.error.URLError, json.JSONDecodeError) as exc:
        print(f"OSV audit failed: {exc}", file=sys.stderr)
        return 2

    unexpected: list[tuple[str, str, str]] = []
    acknowledged: list[tuple[str, str, str]] = []
    for index, vulns in sorted(findings.items()):
        name, version = packages[index]
        for vuln in vulns:
            advisory_id = str(vuln.get("id", "unknown"))
            target = acknowledged if advisory_id in allowed else unexpected
            target.append((name, version, advisory_id))

    print(f"OSV audit: checked {len(packages)} {args.ecosystem} packages")
    for name, version, advisory_id in acknowledged:
        print(f"  allowed: {advisory_id} {name} {version}")
    for name, version, advisory_id in unexpected:
        print(f"  unexpected: {advisory_id} {name} {version}", file=sys.stderr)
    if unexpected:
        print(f"OSV audit failed with {len(unexpected)} unexpected advisory match(es)")
        return 1
    print("OSV audit passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
