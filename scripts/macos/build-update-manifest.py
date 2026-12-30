#!/usr/bin/env python3
"""Build or validate the signed macOS Tauri updater manifest."""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

RELEASES_BASE_URL = "https://github.com/GautamVhavle/Ground-Control/releases/download"
PLATFORM_KEY = "darwin-aarch64"
SEMVER_RE = re.compile(
    r"^(?P<major>0|[1-9]\d*)\.(?P<minor>0|[1-9]\d*)\.(?P<patch>0|[1-9]\d*)"
    r"(?:-[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?$"
)


def asset_name(version: str) -> str:
    """Return the deterministic updater archive name for a release version."""
    if not SEMVER_RE.fullmatch(version):
        raise ValueError(f"Version '{version}' is not semantic versioning")
    return f"GROUNDCONTROL_{version}_aarch64.app.tar.gz"


def download_url(version: str, base_url: str = RELEASES_BASE_URL) -> str:
    """Return the fixed GitHub Release asset URL for the updater archive."""
    return f"{base_url.rstrip('/')}/v{version}/{asset_name(version)}"


def changelog_notes(changelog: str, version: str) -> str:
    """Extract the body of a `## [version]` changelog section."""
    pattern = re.compile(
        rf"(?ms)^## \[{re.escape(version)}\][^\n]*\n(?P<body>.*?)(?=^## \[|^\[[^\]]+\]: |\Z)"
    )
    match = pattern.search(changelog.replace("\r\n", "\n"))
    if match is None:
        raise ValueError(f"CHANGELOG.md has no '## [{version}]' section")
    body = re.sub(r"(?m)^---\s*$", "", match.group("body")).strip()
    if not body:
        raise ValueError(f"CHANGELOG.md section for {version} is empty")
    return body


def build_manifest(
    *,
    version: str,
    signature: str,
    notes: str,
    base_url: str = RELEASES_BASE_URL,
    pub_date: str | None = None,
) -> dict[str, Any]:
    """Build the manifest payload consumed by tauri-plugin-updater."""
    signature = signature.strip()
    notes = notes.strip()
    if not signature:
        raise ValueError("Updater signature is empty")
    if not notes:
        raise ValueError("Release notes are empty")
    if not base_url.startswith("https://"):
        raise ValueError("Releases base URL must use HTTPS")
    timestamp = pub_date or datetime.now(timezone.utc).replace(  # noqa: UP017
        microsecond=0
    ).isoformat().replace("+00:00", "Z")
    return {
        "version": version,
        "notes": notes,
        "pub_date": timestamp,
        "platforms": {
            PLATFORM_KEY: {
                "signature": signature,
                "url": download_url(version, base_url),
            }
        },
    }


def validate_manifest(
    document: dict[str, Any], *, base_url: str = RELEASES_BASE_URL
) -> list[str]:
    """Return every schema problem in a macOS updater manifest."""
    errors: list[str] = []
    if not isinstance(document, dict):
        return ["manifest root must be an object"]
    version = document.get("version")
    if not isinstance(version, str) or not SEMVER_RE.fullmatch(version):
        errors.append("version must be semantic versioning")
        version = None
    for key in ("notes", "pub_date"):
        if not isinstance(document.get(key), str) or not document.get(key, "").strip():
            errors.append(f"{key} must be a non-empty string")
    pub_date = document.get("pub_date")
    if isinstance(pub_date, str):
        try:
            datetime.fromisoformat(pub_date.replace("Z", "+00:00"))  # noqa: FURB162
        except ValueError:
            errors.append("pub_date must be RFC 3339")
    platforms = document.get("platforms")
    if not isinstance(platforms, dict):
        errors.append("platforms must be an object")
        return errors
    unexpected = sorted(set(platforms) - {PLATFORM_KEY})
    if unexpected:
        errors.append(f"unexpected platforms: {', '.join(unexpected)}")
    entry = platforms.get(PLATFORM_KEY)
    if not isinstance(entry, dict):
        errors.append(f"platforms.{PLATFORM_KEY} must be an object")
        return errors
    signature = entry.get("signature")
    if not isinstance(signature, str) or not signature.strip():
        errors.append("platform signature must be a non-empty string")
    if version is not None:
        expected = download_url(version, base_url)
        if entry.get("url") != expected:
            errors.append(f"platform url must be {expected}")
    return errors


def _read_notes(args: argparse.Namespace) -> str:
    if args.notes_file:
        return args.notes_file.read_text(encoding="utf-8")
    changelog = args.changelog or Path("CHANGELOG.md")
    return changelog_notes(changelog.read_text(encoding="utf-8"), args.version)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--validate", type=Path, help="Validate an existing manifest")
    parser.add_argument("--version")
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--signature", type=Path)
    parser.add_argument("--notes-file", type=Path)
    parser.add_argument("--changelog", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--base-url", default=RELEASES_BASE_URL)
    parser.add_argument("--pub-date")
    args = parser.parse_args(argv)

    if args.validate:
        try:
            document = json.loads(args.validate.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            print(f"INVALID: {exc}", file=sys.stderr)
            return 1
        problems = validate_manifest(document, base_url=args.base_url)
        if problems:
            for problem in problems:
                print(f"INVALID: {problem}", file=sys.stderr)
            return 1
        print(f"OK: {args.validate} is a valid macOS updater manifest")
        return 0

    missing = [
        name
        for name in ("version", "archive", "signature", "output")
        if getattr(args, name) in (None, "")
    ]
    if missing:
        parser.error(
            f"missing required arguments: {', '.join('--' + item for item in missing)}"
        )
    try:
        expected_archive = asset_name(args.version)
        if args.archive.name != expected_archive:
            raise ValueError(f"archive must be named {expected_archive}")
        if not args.archive.is_file():
            raise ValueError(f"archive not found: {args.archive}")
        document = build_manifest(
            version=args.version,
            signature=args.signature.read_text(encoding="utf-8"),
            notes=_read_notes(args),
            base_url=args.base_url,
            pub_date=args.pub_date,
        )
        problems = validate_manifest(document, base_url=args.base_url)
        if problems:
            raise ValueError("; ".join(problems))
        args.output.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    except (OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(f"Wrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
