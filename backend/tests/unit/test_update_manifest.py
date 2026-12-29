"""Tests for the macOS updater manifest generator and validator."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest


def _load_module():
    script = Path(__file__).resolve().parents[3] / "scripts/macos/build-update-manifest.py"
    spec = importlib.util.spec_from_file_location("build_update_manifest", script)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


manifest = _load_module()


def test_builds_deterministic_macos_manifest() -> None:
    document = manifest.build_manifest(
        version="1.3.0",
        signature="trusted-signature",
        notes="Faster updates and a cleaner Settings page.",
        pub_date="2026-12-30T00:00:00Z",
    )

    assert document["platforms"] == {
        "darwin-aarch64": {
            "signature": "trusted-signature",
            "url": (
                "https://github.com/GautamVhavle/Ground-Control/releases/download/"
                "v1.3.0/GROUNDCONTROL_1.3.0_aarch64.app.tar.gz"
            ),
        }
    }
    assert manifest.validate_manifest(document) == []


@pytest.mark.parametrize("bad_version", ["1.3", "v1.3.0", "1.3.0/../../evil", ""])
def test_rejects_invalid_versions(bad_version: str) -> None:
    with pytest.raises(ValueError):
        manifest.asset_name(bad_version)


def test_rejects_empty_signature_and_wrong_platform() -> None:
    with pytest.raises(ValueError):
        manifest.build_manifest(version="1.3.0", signature=" ", notes="Release")

    document = manifest.build_manifest(
        version="1.3.0", signature="signed", notes="Release", pub_date="2026-12-30T00:00:00Z"
    )
    document["platforms"]["windows-x86_64-msi"] = {"signature": "x", "url": "https://x"}
    assert any(
        "unexpected platforms" in problem for problem in manifest.validate_manifest(document)
    )


def test_extracts_matching_changelog_section() -> None:
    changelog = "# Changelog\n\n## [1.3.0] - 2026-12-30\n\n- Safer updates.\n\n## [1.2.0] - 2026-12-20\n\n- Launch.\n"
    assert manifest.changelog_notes(changelog, "1.3.0") == "- Safer updates."
    with pytest.raises(ValueError):
        manifest.changelog_notes(changelog, "1.4.0")
